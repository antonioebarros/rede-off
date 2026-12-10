"""Livrex: biblioteca de livros pessoal.

Lê uma pasta de livros (somente leitura). Cada subpasta vira uma categoria.
O único estado próprio fica em /data: posição de leitura (SQLite) e cache de capas.
"""
import hashlib
import io
import os
import posixpath
import re
import sqlite3
import subprocess
import tempfile
import threading
import time
import unicodedata
import zipfile
from contextlib import asynccontextmanager, closing
from pathlib import Path
from typing import Annotated
from urllib.parse import unquote
from xml.etree import ElementTree as ET

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pydantic import BaseModel, Field

from .guard import Guard
from . import vault

BOOKS = Path(os.environ.get("LIVREX_BOOKS_DIR", "/livros")).resolve()
DATA = Path(os.environ.get("LIVREX_DATA_DIR", "/data"))
COVERS = DATA / "covers"
DB = DATA / "livrex.db"

KINDS = {".pdf": "pdf", ".epub": "epub"}
MEDIA = {"pdf": "application/pdf", "epub": "application/epub+zip"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
PRIVATE_MARK = ".privado"  # pasta com este arquivo só aparece com o cofre aberto (ver vault.py)
COOKIE = "livrex_vault"
INDEX_TTL = 5  # segundos; livros novos aparecem sozinhos


@asynccontextmanager
async def lifespan(app):
    DATA.mkdir(parents=True, exist_ok=True)
    COVERS.mkdir(parents=True, exist_ok=True)
    with db() as c:
        c.execute(
            "CREATE TABLE IF NOT EXISTS progress ("
            "path TEXT PRIMARY KEY, cfi TEXT NOT NULL, percent REAL, updated INTEGER NOT NULL)"
        )
        c.commit()
    yield


app = FastAPI(title="Livrex", docs_url=None, redoc_url=None, lifespan=lifespan)
app.add_middleware(Guard, names=('legal', 'livrex'), env_prefix="LEGAL")  # anti DNS-rebinding e anti-CSRF


# ---------- cofre ----------

def is_unlocked(request: Request) -> bool:
    return vault.valid_token(request.cookies.get(COOKIE))


Unlocked = Annotated[bool, Depends(is_unlocked)]


# ---------- utilidades ----------

def nkey(text: str):
    """Ordenação natural: 'cap 2' vem antes de 'cap 10'."""
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", text.casefold())]


def fold(text: str) -> str:
    """Minúsculas e sem acento, para a busca."""
    nfkd = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def title_of(filename: str) -> str:
    return Path(filename).stem.replace("_", " ").strip() or filename


def safe_path(rel: str, unlocked: bool) -> Path:
    """Resolve um caminho relativo dentro da pasta de livros ou dá 404."""
    parts = [p for p in rel.split("/") if p not in ("", ".")]
    if any(p == ".." or p.startswith(".") for p in parts):
        raise HTTPException(404)
    full = BOOKS.joinpath(*parts).resolve()
    if full != BOOKS and BOOKS not in full.parents:
        raise HTTPException(404)
    if not unlocked:
        for candidate in (BOOKS.joinpath(*parts), full):
            current = candidate if candidate.is_dir() else candidate.parent
            while current != BOOKS:
                if (current / PRIVATE_MARK).exists():
                    raise HTTPException(404)
                current = current.parent
    return full


def resolve_book(rel: str, unlocked: bool):
    full = safe_path(rel, unlocked)
    kind = KINDS.get(full.suffix.lower())
    if kind is None or not full.is_file():
        raise HTTPException(404)
    return full, kind


# ---------- índice da biblioteca ----------

# Dois índices: o público (sem pastas privadas) e o completo (só com o cofre aberto).
# Cada um é trocado de uma vez (nunca editado no lugar), então quem está lendo vê sempre um
# índice inteiro; e enquanto um pedido relê a pasta, os outros usam o índice anterior em vez de esperar.
_indexes = {False: {"t": 0.0}, True: {"t": 0.0}}
_build_locks = {False: threading.Lock(), True: threading.Lock()}


def build_index(include_private: bool):
    books, by_folder, children, counts = [], {}, {"": set()}, {}
    private_dirs = set()  # pastas com .privado e tudo que está dentro delas
    for root, dirs, files in os.walk(BOOKS):
        rel = Path(root).relative_to(BOOKS).as_posix()
        rel = "" if rel == "." else rel
        here_private = rel in private_dirs
        keep = []
        for d in dirs:
            if d.startswith(".") or (Path(root) / d).is_symlink():
                continue
            child = f"{rel}/{d}" if rel else d
            if here_private or (Path(root) / d / PRIVATE_MARK).exists():
                if not include_private:
                    continue
                private_dirs.add(child)
            keep.append(d)
        dirs[:] = keep
        children.setdefault(rel, set()).update(dirs)
        for d in dirs:
            children.setdefault(f"{rel}/{d}" if rel else d, set())
        for name in files:
            kind = KINDS.get(Path(name).suffix.lower())
            if kind is None or name.startswith(".") or (Path(root) / name).is_symlink():
                continue
            path = f"{rel}/{name}" if rel else name
            book = {"path": path, "title": title_of(name), "type": kind, "folder": rel,
                    "private": here_private}
            books.append(book)
            by_folder.setdefault(rel, []).append(book)
            parts = rel.split("/") if rel else []
            for i in range(1, len(parts) + 1):
                key = "/".join(parts[:i])
                counts[key] = counts.get(key, 0) + 1
    for lst in by_folder.values():
        lst.sort(key=lambda b: nkey(b["title"]))
    books.sort(key=lambda b: nkey(b["title"]))
    # até 3 capas por pasta (de qualquer nível abaixo dela) para o cartão da categoria
    previews = {}
    for b in books:
        parts = b["folder"].split("/") if b["folder"] else []
        for i in range(1, len(parts) + 1):
            lst = previews.setdefault("/".join(parts[:i]), [])
            if len(lst) < 3:
                lst.append(b["path"])
    return {
        "t": time.time(), "books": books, "by_folder": by_folder,
        "children": children, "counts": counts, "previews": previews,
        "by_path": {b["path"]: b for b in books}, "private_dirs": private_dirs,
    }


def get_index(unlocked: bool):
    idx = _indexes[unlocked]
    if time.time() - idx["t"] <= INDEX_TTL:
        return idx
    first = idx["t"] == 0.0  # sem nenhum índice ainda: todos esperam a primeira leitura
    lock = _build_locks[unlocked]
    if not lock.acquire(blocking=first):
        return idx  # alguém já está relendo: usa o índice anterior
    try:
        cur = _indexes[unlocked]
        if cur["t"] != 0.0 and time.time() - cur["t"] <= INDEX_TTL:
            return cur  # outro pedido acabou de reler enquanto esperávamos
        new = build_index(unlocked)
        _indexes[unlocked] = new
        return new
    finally:
        lock.release()


# ---------- banco (posição de leitura) ----------

def db():
    return closing(sqlite3.connect(DB, timeout=10))


def all_progress() -> dict:
    with db() as c:
        return {p: pc for p, pc in c.execute("SELECT path, percent FROM progress")}


def with_progress(books, progress):
    out = []
    for b in books:
        item = dict(b)
        if b["type"] == "epub" and progress.get(b["path"]):
            item["percent"] = progress[b["path"]]
        out.append(item)
    return out


# ---------- API ----------

@app.get("/api/browse")
def browse(unlocked: Unlocked, path: str = ""):
    idx = get_index(unlocked)
    rel = "/".join(p for p in path.split("/") if p)
    if rel not in idx["children"]:
        raise HTTPException(404, "Pasta não encontrada")
    folders = [
        {"name": name, "path": sub,
         "count": idx["counts"].get(sub, 0), "previews": idx["previews"].get(sub, []),
         "private": sub in idx["private_dirs"]}
        for name in sorted(idx["children"][rel], key=nkey)
        for sub in [f"{rel}/{name}" if rel else name]
    ]
    parts = rel.split("/") if rel else []
    crumbs = [{"name": p, "path": "/".join(parts[: i + 1])} for i, p in enumerate(parts)]
    books = with_progress(idx["by_folder"].get(rel, []), all_progress())
    return {"path": rel, "crumbs": crumbs, "folders": folders, "books": books,
            "total": len(idx["books"])}


@app.get("/api/search")
def search(unlocked: Unlocked, q: str = Query("", max_length=100)):
    term = fold(q.strip())
    if not term:
        return {"books": []}
    hits = [
        b for b in get_index(unlocked)["books"]
        if term in fold(b["title"]) or term in fold(b["folder"])
    ][:200]
    return {"books": with_progress(hits, all_progress())}


@app.get("/api/recent")
def recent(unlocked: Unlocked, limit: int = Query(6, ge=1, le=24)):
    """Livros começados e não terminados, do mais recente para o mais antigo."""
    by_path = get_index(unlocked)["by_path"]
    with db() as c:
        rows = c.execute("SELECT path, percent FROM progress ORDER BY updated DESC LIMIT 100").fetchall()
    out = []
    for path, pc in rows:
        book = by_path.get(path)
        if not book or (pc is not None and pc >= 0.97):
            continue
        out.append({**book, "percent": pc})
        if len(out) >= limit:
            break
    return {"books": out}


class Progress(BaseModel):
    path: str
    cfi: str
    percent: float | None = None


@app.get("/api/progress")
def get_progress(unlocked: Unlocked, path: str):
    resolve_book(path, unlocked)
    with db() as c:
        row = c.execute("SELECT cfi, percent FROM progress WHERE path = ?", (path,)).fetchone()
    return {"cfi": row[0], "percent": row[1]} if row else {}


@app.put("/api/progress")
def put_progress(p: Progress, unlocked: Unlocked):
    resolve_book(p.path, unlocked)
    percent = None if p.percent is None else max(0.0, min(1.0, p.percent))
    with db() as c:
        c.execute(
            "INSERT INTO progress (path, cfi, percent, updated) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(path) DO UPDATE SET cfi = excluded.cfi, "
            "percent = excluded.percent, updated = excluded.updated",
            (p.path, p.cfi[:2000], percent, int(time.time())),
        )
        c.commit()
    return {"ok": True}


# ---------- cofre: status, abrir, trancar ----------

class PinBody(BaseModel):
    pin: str = Field(max_length=32)


@app.get("/api/vault")
def vault_status(request: Request):
    return {"configured": vault.configured(), "unlocked": is_unlocked(request)}


@app.post("/api/vault/unlock")
def vault_unlock(body: PinBody, response: Response):
    if not vault.configured():
        raise HTTPException(409, "O cofre ainda não tem PIN.")
    status, wait = vault.attempt(body.pin)
    if status == "wait":
        raise HTTPException(429, f"Muitas tentativas. Aguarde {wait} s.")
    if status == "bad":
        raise HTTPException(401, "PIN incorreto.")
    response.set_cookie(COOKIE, vault.make_token(), httponly=True, samesite="strict", path="/")
    return {"ok": True}


@app.post("/api/vault/lock")
def vault_lock(request: Request, response: Response):
    vault.revoke(request.cookies.get(COOKIE))
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@app.get("/files/{rel:path}")
def files(rel: str, unlocked: Unlocked):
    full, kind = resolve_book(rel, unlocked)
    return FileResponse(full, media_type=MEDIA[kind], filename=full.name,
                        content_disposition_type="inline", headers={"Cache-Control": "no-store"})


# ---------- capas ----------
# Prioridade: imagem com o mesmo nome do livro > capa dentro do EPUB > 1ª página do PDF.

_cover_gate = threading.Semaphore(2)  # no máximo 2 capas sendo geradas ao mesmo tempo

# Resultado "não deu agora, pode dar depois" (disco ocupado, tempo esgotado, processo morto).
# Diferente de "este livro não tem capa", que é definitivo e vira um marcador .none.
TRANSIENT = object()
RETRY_SECONDS = 300
_retry_after = {}  # chave da capa -> instante a partir do qual vale tentar de novo

Image.MAX_IMAGE_PIXELS = 40_000_000  # recusa imagens gigantes (memória) vindas de dentro dos EPUBs
COVER_FORMATS = ["JPEG", "PNG", "WEBP"]  # só decodifica o que uma capa realmente é


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def sibling_cover(book: Path):
    try:
        for f in book.parent.iterdir():
            if f.stem.casefold() == book.stem.casefold() and f.suffix.lower() in IMAGE_EXTS:
                return f.read_bytes()
    except OSError:
        return TRANSIENT
    return None


def epub_cover(book: Path):
    try:
        with zipfile.ZipFile(book) as z:
            container = ET.fromstring(z.read("META-INF/container.xml"))
            opf_path = next(e.get("full-path") for e in container.iter() if _local(e.tag) == "rootfile")
            opf = ET.fromstring(z.read(opf_path))
            base = posixpath.dirname(opf_path)
            manifest = {}
            cover_id = None
            for e in opf.iter():
                tag = _local(e.tag)
                if tag == "item":
                    manifest[e.get("id")] = (e.get("href", ""), e.get("media-type", ""), e.get("properties", ""))
                elif tag == "meta" and e.get("name") == "cover":
                    cover_id = e.get("content")
            href = None
            for _id, (h, media, props) in manifest.items():
                if "cover-image" in props.split():
                    href = h
                    break
            if href is None and cover_id in manifest:
                href = manifest[cover_id][0]
            if href is None:
                for _id, (h, media, _p) in manifest.items():
                    if media.startswith("image/") and "cover" in (h + _id).casefold():
                        href = h
                        break
            if not href:
                return None
            member = posixpath.normpath(posixpath.join(base, unquote(href)))
            if z.getinfo(member).file_size > 25_000_000:
                return None
            return z.read(member)
    except OSError:
        return TRANSIENT  # não conseguiu ler o arquivo agora (disco, permissão)
    except Exception:
        return None  # EPUB sem capa ou malformado: resultado definitivo


def pdf_cover(book: Path):
    try:
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "capa.jpg"
            subprocess.run(
                ["pdftoppm", "-jpeg", "-f", "1", "-l", "1", "-singlefile",
                 "-scale-to-x", "400", "-scale-to-y", "-1", str(book), str(Path(td) / "capa")],
                check=True, timeout=40, capture_output=True,
            )
            return out.read_bytes() if out.exists() else None
    except subprocess.TimeoutExpired:
        return TRANSIENT
    except subprocess.CalledProcessError as e:
        # morto por sinal (falta de memória etc.) pode dar certo depois; erro do próprio pdftoppm
        # (PDF quebrado, protegido) é definitivo
        return TRANSIENT if e.returncode < 0 else None
    except OSError:
        return TRANSIENT
    except Exception:
        return None


def save_thumb(data: bytes, out: Path):
    """True = salvou; False = imagem inválida (definitivo); TRANSIENT = falhou ao gravar."""
    try:
        im = Image.open(io.BytesIO(data), formats=COVER_FORMATS)
        im.load()
        im = im.convert("RGB")
        im.thumbnail((400, 600))
    except Exception:
        return False
    try:
        tmp = out.with_suffix(".tmp")
        im.save(tmp, "JPEG", quality=82)
        tmp.replace(out)
        return True
    except OSError:
        return TRANSIENT
    except Exception:
        return False


@app.get("/covers/{rel:path}")
def cover(rel: str, unlocked: Unlocked):
    book, kind = resolve_book(rel, unlocked)
    st = book.stat()
    key = hashlib.sha1(f"{rel}|{st.st_mtime_ns}|{st.st_size}".encode()).hexdigest()
    try:
        folder_stamp = book.parent.stat().st_mtime_ns
    except OSError:
        folder_stamp = 0
    # O marcador "sem capa" também depende da pasta: se você colocar ali uma imagem com o nome do
    # livro, a data da pasta muda e a capa é procurada de novo.
    jpg = COVERS / f"{key}.jpg"
    none = COVERS / (hashlib.sha1(f"{key}|{folder_stamp}".encode()).hexdigest() + ".none")
    headers = {"Cache-Control": "no-store"}
    if jpg.exists():
        return FileResponse(jpg, media_type="image/jpeg", headers=headers)
    if none.exists() or time.time() < _retry_after.get(key, 0):
        raise HTTPException(404)
    with _cover_gate:
        if jpg.exists():
            return FileResponse(jpg, media_type="image/jpeg", headers=headers)
        data = sibling_cover(book)
        if data is None:
            data = epub_cover(book) if kind == "epub" else pdf_cover(book)
        result = save_thumb(data, jpg) if isinstance(data, bytes) and data else (TRANSIENT if data is TRANSIENT else False)
        if result is True:
            return FileResponse(jpg, media_type="image/jpeg", headers=headers)
        if result is TRANSIENT:
            if len(_retry_after) > 5000:
                _retry_after.clear()
            _retry_after[key] = time.time() + RETRY_SECONDS  # não vira "sem capa": tenta de novo depois
        else:
            none.touch()
    raise HTTPException(404)


# ---------- interface ----------

app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="static")

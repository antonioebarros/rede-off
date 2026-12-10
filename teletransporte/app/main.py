import datetime
import os
import re
import secrets
import sqlite3
import unicodedata
from contextlib import closing
from pathlib import Path
from typing import List

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .guard import Guard
from .sanitizer import IMAGE_EXTENSIONS, sanitizar_imagem

DIR_RECEBIDOS = Path(os.environ.get("TELETRANSPORTE_RECEBIDOS", "/data/recebidos"))
DIR_ESTADO = Path(os.environ.get("TELETRANSPORTE_ESTADO", "/data/estado"))
STATIC_DIR = Path(__file__).resolve().parent / "static"

DIR_RECEBIDOS.mkdir(parents=True, exist_ok=True)
DIR_ESTADO.mkdir(parents=True, exist_ok=True)

DB_PATH = DIR_ESTADO / "teletransporte.db"

# Limite por envio, incluindo os arquivos e a estrutura multipart.
MAX_UPLOAD_MB = int(os.environ.get("TELETRANSPORTE_MAX_MB", "4096") or "4096")
MAX_UPLOAD = max(1, min(4096, MAX_UPLOAD_MB or 4096)) * 1024 * 1024
MAX_UPLOAD_BODY = MAX_UPLOAD + 4 * 1024 * 1024
# Fotos acima disto não passam pela limpeza de EXIF (ela carrega a imagem na memória).
MAX_SANITIZAR = 60 * 1024 * 1024
CHUNK = 1024 * 1024

# Só estes tipos abrem no navegador (preview). Todo o resto é sempre baixado, nunca executado:
# um .html/.svg enviado rodaria script dentro do próprio Teletransporte.
PREVIEW_MIME = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
                ".webp": "image/webp", ".gif": "image/gif"}


def db():
    """Conexão que FECHA de verdade ao sair do 'with' (sqlite3.connect sozinho só faz commit)."""
    return closing(sqlite3.connect(DB_PATH))


def init_db():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS textos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conteudo TEXT NOT NULL,
                criado_em TEXT NOT NULL
            )
        """)
        conn.commit()


init_db()

app = FastAPI(title="Teletransporte", docs_url=None, redoc_url=None)
app.add_middleware(Guard, names=('teletransporte',), env_prefix="TELETRANSPORTE")  # anti DNS-rebinding e anti-CSRF


def sanitizar_nome_arquivo(nome: str) -> str:
    """Evita Directory Traversal e caracteres perigosos no nome do arquivo."""
    nome = os.path.basename(nome.strip())
    nome = unicodedata.normalize("NFKD", nome)
    # Remove barras e caracteres de controle
    nome = re.sub(r'[/\\?%*:|"<>]+', '_', nome)
    if not nome or nome == ".":
        nome = f"arquivo_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}"
    return nome


def nome_unico(pasta: Path, nome: str) -> Path:
    base = pasta / nome
    if not base.exists():
        return base
    stem = base.stem
    suffix = base.suffix
    c = 1
    while (pasta / f"{stem}_{c}{suffix}").exists():
        c += 1
    return pasta / f"{stem}_{c}{suffix}"


def formatar_tamanho(bytes_total: int) -> str:
    if bytes_total < 1024:
        return f"{bytes_total} B"
    elif bytes_total < 1024 * 1024:
        return f"{bytes_total / 1024:.1f} KB"
    elif bytes_total < 1024 * 1024 * 1024:
        return f"{bytes_total / (1024 * 1024):.1f} MB"
    return f"{bytes_total / (1024 * 1024 * 1024):.2f} GB"


class TextoEntrada(BaseModel):
    conteudo: str


@app.get("/api/status")
def status():
    qtd_arquivos = len([f for f in DIR_RECEBIDOS.iterdir() if f.is_file() and not f.name.startswith(".parte-")])
    with db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM textos")
        qtd_textos = cursor.fetchone()[0]
    return {"status": "ok", "arquivos": qtd_arquivos, "textos": qtd_textos}


@app.get("/api/arquivos")
def listar_arquivos():
    itens = []
    for f in sorted(DIR_RECEBIDOS.iterdir(), key=lambda p: p.stat().st_mtime if p.is_file() else 0, reverse=True):
        if not f.is_file() or f.name.startswith(".parte-"):
            continue
        st = f.stat()
        ext = f.suffix.lower()
        itens.append({
            "nome": f.name,
            "tamanho": st.st_size,
            "tamanho_formatado": formatar_tamanho(st.st_size),
            "data_mtime": st.st_mtime,
            "data_formatada": datetime.datetime.fromtimestamp(st.st_mtime).strftime("%d/%m %H:%M"),
            "e_imagem": ext in IMAGE_EXTENSIONS,
            "extensao": ext.replace(".", "")
        })
    return {"arquivos": itens}


@app.middleware("http")
async def privacy_and_upload_limit(request: Request, call_next):
    if request.method == "POST" and request.url.path == "/api/upload":
        size = request.headers.get("content-length", "")
        if request.headers.get("transfer-encoding") or not size.isascii() or not size.isdecimal():
            return JSONResponse({"detail": "Informe o tamanho do envio."}, status_code=411)
        if len(size) > 12 or int(size) > MAX_UPLOAD_BODY:
            return JSONResponse({"detail": "O envio passou do limite de tamanho."}, status_code=413)
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.post("/api/upload")
async def upload_arquivos(
    arquivos: List[UploadFile] = File(...),
    higienizar: bool = Form(True)
):
    salvos, recusados = [], []
    for arq in arquivos:
        nome_seguro = sanitizar_nome_arquivo(arq.filename or "arquivo")
        # grava por partes num arquivo temporário (nada de carregar o arquivo inteiro na memória)
        tmp = DIR_RECEBIDOS / f".parte-{secrets.token_hex(8)}"
        total = 0
        try:
            with open(tmp, "wb") as out:
                while chunk := await arq.read(CHUNK):
                    total += len(chunk)
                    if total > MAX_UPLOAD:
                        raise HTTPException(status_code=413, detail=f"{nome_seguro}: passou do limite de {MAX_UPLOAD // (1024 * 1024)} MB.")
                    out.write(chunk)

            destino = nome_unico(DIR_RECEBIDOS, nome_seguro)
            if higienizar and destino.suffix.lower() in IMAGE_EXTENSIONS:
                try:
                    if total > MAX_SANITIZAR:
                        raise ValueError("imagem grande demais para limpar")
                    tmp.write_bytes(sanitizar_imagem(tmp.read_bytes(), destino.suffix))
                except ValueError:
                    # Não deu para limpar o EXIF: melhor recusar do que guardar o GPS sem avisar.
                    # (Para enviar mesmo assim, desmarque a limpeza de metadados.)
                    recusados.append(destino.name)
                    continue
            tmp.replace(destino)
            salvos.append(destino.name)
        finally:
            tmp.unlink(missing_ok=True)

    return {"status": "ok", "salvos": salvos, "recusados": recusados}


@app.get("/api/download/{nome:path}")
def download_arquivo(nome: str):
    nome_limpo = os.path.basename(nome)
    caminho = DIR_RECEBIDOS / nome_limpo
    if nome_limpo.startswith(".parte-") or caminho.is_symlink() or not caminho.is_file():
        raise HTTPException(status_code=404, detail="Arquivo não encontrado.")
    return FileResponse(
        path=caminho,
        filename=caminho.name,
        media_type="application/octet-stream"
    )


@app.get("/api/preview/{nome:path}")
def preview_arquivo(nome: str):
    nome_limpo = os.path.basename(nome)
    caminho = DIR_RECEBIDOS / nome_limpo
    if nome_limpo.startswith(".parte-") or caminho.is_symlink() or not caminho.is_file():
        raise HTTPException(status_code=404, detail="Arquivo não encontrado.")
    mime = PREVIEW_MIME.get(caminho.suffix.lower())
    if mime is None:
        raise HTTPException(status_code=415, detail="Só imagens abrem aqui; use Baixar.")
    return FileResponse(path=caminho, media_type=mime, headers={
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; sandbox",
        "Cache-Control": "private, max-age=300",
    })


@app.delete("/api/arquivos/{nome:path}")
def excluir_arquivo(nome: str):
    nome_limpo = os.path.basename(nome)
    caminho = DIR_RECEBIDOS / nome_limpo
    if caminho.is_file():
        caminho.unlink()
        return {"status": "ok", "removido": nome_limpo}
    raise HTTPException(status_code=404, detail="Arquivo não encontrado.")


@app.post("/api/arquivos/limpar")
def limpar_arquivos():
    for f in DIR_RECEBIDOS.iterdir():
        if f.is_file():
            try:
                f.unlink()
            except OSError:
                pass
    return {"status": "ok"}


@app.get("/api/textos")
def listar_textos():
    with db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, conteudo, criado_em FROM textos ORDER BY id DESC LIMIT 50")
        linhas = cursor.fetchall()

    textos = []
    for r in linhas:
        conteudo = r[1]
        e_link = bool(re.match(r"^https?://[^\s]+$", conteudo.strip()))
        textos.append({
            "id": r[0],
            "conteudo": conteudo,
            "criado_em": r[2],
            "e_link": e_link
        })
    return {"textos": textos}


@app.post("/api/textos")
def adicionar_texto(item: TextoEntrada):
    texto = item.conteudo.strip()
    if not texto:
        raise HTTPException(status_code=400, detail="Texto vazio.")
    agora = datetime.datetime.now().strftime("%d/%m %H:%M")
    with db() as conn:
        cursor = conn.cursor()
        cursor.execute("INSERT INTO textos (conteudo, criado_em) VALUES (?, ?)", (texto, agora))
        conn.commit()
        novo_id = cursor.lastrowid
    return {"status": "ok", "id": novo_id}


@app.delete("/api/textos/{item_id:int}")
def excluir_texto(item_id: int):
    with db() as conn:
        conn.execute("DELETE FROM textos WHERE id = ?", (item_id,))
        conn.commit()
    return {"status": "ok"}


@app.post("/api/textos/limpar")
def limpar_textos():
    with db() as conn:
        conn.execute("DELETE FROM textos")
        conn.commit()
    return {"status": "ok"}


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")

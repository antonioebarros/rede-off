import base64, hashlib, io, json, os, re, sqlite3, time, uuid
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from .guard import Guard

OLLAMA = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
DATA = Path(os.getenv("DATA_DIR", "./data"))
DATA.mkdir(parents=True, exist_ok=True)
UP = DATA / "uploads"
UP.mkdir(exist_ok=True)
STATIC = Path(__file__).parent / "static"
MAX_IMG, MAX_FILE, MAX_TEXT, MAX_ATT = 12_000_000, 8_000_000, 60_000, 6

db = sqlite3.connect(DATA / "guanaco.db", check_same_thread=False)
db.row_factory = sqlite3.Row
db.executescript("""
CREATE TABLE IF NOT EXISTS conversations(
  id TEXT PRIMARY KEY, title TEXT NOT NULL, model TEXT, updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS messages(
  id INTEGER PRIMARY KEY AUTOINCREMENT, conv TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
  role TEXT NOT NULL, content TEXT NOT NULL, created REAL NOT NULL);
PRAGMA foreign_keys=ON;
""")
try:  # migração: bancos criados antes dos anexos
    db.execute("ALTER TABLE messages ADD COLUMN attachments TEXT")
    db.commit()
except sqlite3.OperationalError:
    pass

app = FastAPI(title="Guanaco")
app.add_middleware(Guard, names=('guanaco',), env_prefix="GUANACO")  # anti DNS-rebinding e anti-CSRF


class NewConv(BaseModel):
    model: str | None = None

class Rename(BaseModel):
    title: str

class Attach(BaseModel):
    name: str
    mime: str = ""
    data: str  # base64

class ChatIn(BaseModel):
    model: str
    content: str = ""
    attachments: list[Attach] = []

class PullModel(BaseModel):
    model: str


_caps: dict[str, bool] = {}

async def has_vision(model: str) -> bool:
    if model in _caps:
        return _caps[model]
    try:
        async with httpx.AsyncClient(timeout=5) as c:
            r = await c.post(f"{OLLAMA}/api/show", json={"model": model})
            r.raise_for_status()
            j = r.json()
    except Exception:
        return False
    caps = j.get("capabilities")
    if caps is not None:
        v = "vision" in caps
    else:  # Ollama mais antigo: heurística
        fam = j.get("details", {}).get("families") or []
        v = "clip" in fam or any("vision" in k for k in j.get("model_info", {}))
    _caps[model] = v
    return v


def process(a: Attach) -> dict:
    try:
        raw = base64.b64decode(a.data)
    except Exception:
        raise HTTPException(400, f"Anexo inválido: {a.name}")
    name = Path(a.name).name[:120] or "arquivo"
    if a.mime.startswith("image/"):
        if len(raw) > MAX_IMG:
            raise HTTPException(400, f"Imagem grande demais: {name}")
        ext = {"image/png": "png", "image/webp": "webp", "image/gif": "gif"}.get(a.mime, "jpg")
        fn = f"{hashlib.sha256(raw).hexdigest()[:24]}.{ext}"
        (UP / fn).write_bytes(raw)
        return {"name": name, "kind": "image", "file": fn}
    if len(raw) > MAX_FILE:
        raise HTTPException(400, f"Arquivo grande demais: {name} (máx. 8 MB)")
    if a.mime == "application/pdf" or name.lower().endswith(".pdf"):
        try:
            from pypdf import PdfReader
            text = "\n\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(raw)).pages)
        except ImportError:
            raise HTTPException(400, "Suporte a PDF não instalado (falta o pypdf).")
        except Exception:
            raise HTTPException(400, f"Não consegui ler o PDF {name}.")
        if not text.strip():
            raise HTTPException(400, f"O PDF {name} não tem texto extraível (talvez seja escaneado).")
    else:
        if b"\x00" in raw[:4096]:
            raise HTTPException(400, f"Formato não suportado: {name}")
        text = raw.decode("utf-8", errors="replace")
    return {"name": name, "kind": "text", "text": text[:MAX_TEXT], "chars": len(text), "truncated": len(text) > MAX_TEXT}


def compose(m: sqlite3.Row, vision: bool) -> dict:
    parts, images = [], []
    for a in json.loads(m["attachments"] or "[]"):
        if a["kind"] == "text":
            fence = "```"
            while fence in a["text"]:
                fence += "`"
            cut = f" (truncado: {len(a['text'])} de {a['chars']} caracteres)" if a["truncated"] else ""
            parts.append(f"[Arquivo anexado: {a['name']}{cut}]\n{fence}\n{a['text']}\n{fence}")
        elif vision and (UP / a["file"]).exists():
            images.append(base64.b64encode((UP / a["file"]).read_bytes()).decode())
        else:
            parts.append(f"[Imagem anexada omitida: {a['name']}]")
    if m["content"]:
        parts.append(m["content"])
    msg = {"role": m["role"], "content": "\n\n".join(parts)}
    if images:
        msg["images"] = images
    return msg


@app.get("/api/status")
async def status():
    try:
        async with httpx.AsyncClient(timeout=3) as c:
            r = await c.get(f"{OLLAMA}/api/tags")
            r.raise_for_status()
            return {"ok": True, "models": [m["name"] for m in r.json().get("models", [])]}
    except Exception as e:
        return {"ok": False, "models": [], "error": str(e)}


@app.get("/api/capabilities")
async def capabilities(model: str):
    return {"vision": await has_vision(model)}


@app.get("/api/models")
async def list_models():
    try:
        async with httpx.AsyncClient(timeout=5) as c:
            r = await c.get(f"{OLLAMA}/api/tags")
            r.raise_for_status()
            items = []
            for m in r.json().get("models", []):
                d = m.get("details") or {}
                items.append({
                    "name": m["name"],
                    "size": m.get("size", 0),
                    "modified_at": m.get("modified_at", ""),
                    "parameter_size": d.get("parameter_size", ""),
                    "quantization_level": d.get("quantization_level", ""),
                    "family": d.get("family", ""),
                })
            return {"ok": True, "models": items}
    except Exception as e:
        return {"ok": False, "models": [], "error": str(e)}


@app.post("/api/models/pull")
async def pull_model(body: PullModel):
    name = body.model.strip()
    if not name or any(ch.isspace() for ch in name):
        raise HTTPException(400, "Nome de modelo inválido")

    async def stream():
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(None, connect=10)) as c:
                async with c.stream("POST", f"{OLLAMA}/api/pull",
                                    json={"model": name, "stream": True}) as r:
                    if r.status_code != 200:
                        detail = (await r.aread()).decode(errors="replace")[:300]
                        yield json.dumps({"error": f"Ollama respondeu {r.status_code}: {detail}"}) + "\n"
                        return
                    async for line in r.aiter_lines():
                        if not line:
                            continue
                        try:
                            data = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        yield json.dumps(data) + "\n"
        except httpx.HTTPError as e:
            yield json.dumps({"error": f"Não consegui falar com o Ollama em {OLLAMA}: {e}"}) + "\n"

    return StreamingResponse(stream(), media_type="application/x-ndjson")


@app.delete("/api/models")
async def delete_model(model: str):
    name = model.strip()
    if not name:
        raise HTTPException(400, "Nome de modelo não informado")
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.request("DELETE", f"{OLLAMA}/api/delete", json={"model": name})
            if r.status_code != 200:
                detail = r.text[:300]
                raise HTTPException(r.status_code, detail or f"Erro ao remover {name}")
    except HTTPException:
        raise
    except httpx.HTTPError as e:
        raise HTTPException(502, f"Não consegui falar com o Ollama em {OLLAMA}: {e}")
    _caps.pop(name, None)
    return {"ok": True, "model": name}


@app.get("/api/uploads/{name}")
def upload(name: str):
    if not re.fullmatch(r"[0-9a-f]{24}\.(jpg|png|webp|gif)", name) or not (UP / name).exists():
        raise HTTPException(404)
    return FileResponse(UP / name, headers={"Cache-Control": "private, max-age=86400"})


@app.get("/api/conversations")
def list_convs():
    rows = db.execute("SELECT id,title,model,updated FROM conversations ORDER BY updated DESC").fetchall()
    return [dict(r) for r in rows]


@app.post("/api/conversations")
def new_conv(body: NewConv):
    cid = uuid.uuid4().hex[:12]
    db.execute("INSERT INTO conversations VALUES(?,?,?,?)", (cid, "Nova conversa", body.model, time.time()))
    db.commit()
    return {"id": cid}


@app.get("/api/conversations/{cid}")
def get_conv(cid: str):
    c = db.execute("SELECT * FROM conversations WHERE id=?", (cid,)).fetchone()
    if not c:
        raise HTTPException(404, "Conversa não encontrada")
    out = []
    for m in db.execute("SELECT role,content,created,attachments FROM messages WHERE conv=? ORDER BY id", (cid,)):
        atts = [{k: v for k, v in a.items() if k != "text"} for a in json.loads(m["attachments"] or "[]")]
        out.append({"role": m["role"], "content": m["content"], "created": m["created"], "attachments": atts})
    return {**dict(c), "messages": out}


@app.patch("/api/conversations/{cid}")
def rename(cid: str, body: Rename):
    db.execute("UPDATE conversations SET title=? WHERE id=?", (body.title.strip()[:80] or "Sem título", cid))
    db.commit()
    return {"ok": True}


@app.delete("/api/conversations/{cid}")
def delete(cid: str):
    db.execute("DELETE FROM messages WHERE conv=?", (cid,))
    db.execute("DELETE FROM conversations WHERE id=?", (cid,))
    db.commit()
    return {"ok": True}


@app.post("/api/conversations/{cid}/chat")
async def chat(cid: str, body: ChatIn):
    if not db.execute("SELECT 1 FROM conversations WHERE id=?", (cid,)).fetchone():
        raise HTTPException(404, "Conversa não encontrada")
    if not body.content.strip() and not body.attachments:
        raise HTTPException(400, "Mensagem vazia")
    if len(body.attachments) > MAX_ATT:
        raise HTTPException(400, f"Máximo de {MAX_ATT} anexos por mensagem")
    vision = await has_vision(body.model)
    if any(a.mime.startswith("image/") for a in body.attachments) and not vision:
        raise HTTPException(400, f"O modelo {body.model} não aceita imagens. Escolha um modelo com visão.")
    atts = [process(a) for a in body.attachments]  # valida tudo antes de gravar

    first = db.execute("SELECT COUNT(*) FROM messages WHERE conv=?", (cid,)).fetchone()[0] == 0
    db.execute("INSERT INTO messages(conv,role,content,created,attachments) VALUES(?,?,?,?,?)",
               (cid, "user", body.content, time.time(), json.dumps(atts) if atts else None))
    if first:
        title = (body.content.strip().split("\n")[0] or atts[0]["name"])[:50]
        db.execute("UPDATE conversations SET title=? WHERE id=?", (title, cid))
    db.execute("UPDATE conversations SET model=?, updated=? WHERE id=?", (body.model, time.time(), cid))
    db.commit()
    history = [compose(m, vision) for m in
               db.execute("SELECT role,content,attachments FROM messages WHERE conv=? ORDER BY id", (cid,))]

    async def stream():
        reply = ""
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(None, connect=5)) as c:
                async with c.stream("POST", f"{OLLAMA}/api/chat",
                                    json={"model": body.model, "messages": history, "stream": True}) as r:
                    if r.status_code != 200:
                        detail = (await r.aread()).decode()[:300]
                        yield json.dumps({"error": f"Ollama respondeu {r.status_code}: {detail}"}) + "\n"
                        return
                    async for line in r.aiter_lines():
                        if not line:
                            continue
                        part = json.loads(line).get("message", {}).get("content", "")
                        if part:
                            reply += part
                            yield json.dumps({"delta": part}) + "\n"
        except httpx.HTTPError as e:
            yield json.dumps({"error": f"Não consegui falar com o Ollama em {OLLAMA}: {e}"}) + "\n"
        finally:
            if reply:  # salva também respostas interrompidas
                db.execute("INSERT INTO messages(conv,role,content,created) VALUES(?,?,?,?)",
                           (cid, "assistant", reply, time.time()))
                db.execute("UPDATE conversations SET updated=? WHERE id=?", (time.time(), cid))
                db.commit()

    return StreamingResponse(stream(), media_type="application/x-ndjson")


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")

app.mount("/static", StaticFiles(directory=STATIC), name="static")

"""Salvos: guarde páginas para ler depois, offline, na sua máquina."""
import ipaddress
import os
import sqlite3
import urllib.parse
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import extract, store

STATIC = Path(__file__).parent / "static"
EXTRA_HOSTS = {h.strip().lower() for h in os.environ.get("SALVOS_HOSTS", "").split(",") if h.strip()}

app = FastAPI(title="Salvos", docs_url=None, redoc_url=None, openapi_url=None)
store.init()

CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
       "base-uri 'none'; form-action 'self'; frame-ancestors 'none'; object-src 'none'")


def _host_ok(host_header):
    """Anti DNS-rebinding: só atende pelo próprio PC, por IP da rede ou por nomes que você liberar."""
    host = (urllib.parse.urlsplit("//" + host_header).hostname or "").lower()
    if not host:
        return False
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        pass
    return (
        host == "localhost"
        or host.endswith(".localhost")
        or host == "salvos"
        or host == "lab"
        or host.endswith(".lab")
        or host in EXTRA_HOSTS
    )


@app.middleware("http")
async def guard(request: Request, call_next):
    if not _host_ok(request.headers.get("host", "")):
        return PlainTextResponse("Endereço não permitido. Veja SALVOS_HOSTS no README.", status_code=421)
    if request.method not in ("GET", "HEAD") and request.headers.get("x-salvos") != "1":
        return PlainTextResponse("Pedido recusado.", status_code=403)
    resp = await call_next(request)
    resp.headers["Content-Security-Policy"] = CSP
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["X-Frame-Options"] = "DENY"
    return resp


class NewItem(BaseModel):
    url: str = Field(min_length=4, max_length=2000)


class ItemPatch(BaseModel):
    read: bool | None = None
    progress: float | None = Field(default=None, ge=0, le=1)


def _public(item):
    item = dict(item)
    item["read"] = bool(item["read"])
    item.pop("final_url", None)
    return item


def _valid_id(item_id):
    if not store.ID_RE.match(item_id):
        raise HTTPException(404, "Não encontrado.")


@app.get("/api/items")
def list_items(q: str = "", filter: str = "todos"):
    if filter not in ("todos", "nao-lidos", "lidos", "lendo"):
        raise HTTPException(400, "Filtro inválido.")
    rows, counts = store.listing(q.strip()[:200], filter)
    return {"items": [_public(r) for r in rows], "counts": counts}


@app.post("/api/items")
def save_item(body: NewItem):
    raw = body.url.strip()
    if "://" not in raw:
        raw = "https://" + raw
    url = store.normalize(raw)
    if (old := store.find_by_url(url)):
        return JSONResponse({"existing": True, "item": _public(old)}, status_code=200)
    item_id = store.new_id()
    try:
        art = extract.fetch_article(url, item_id)
    except extract.SalvarErro as e:
        raise HTTPException(422, str(e))
    if (old := store.find_by_url(store.normalize(art.final_url))):
        return JSONResponse({"existing": True, "item": _public(old)}, status_code=200)
    try:
        item = store.add(item_id, url, art)
    except sqlite3.IntegrityError:
        return JSONResponse({"existing": True, "item": _public(store.find_by_url(url))}, status_code=200)
    return JSONResponse({"existing": False, "item": _public(item)}, status_code=201)


@app.get("/api/items/{item_id}")
def read_item(item_id: str):
    _valid_id(item_id)
    item = store.get(item_id)
    if not item:
        raise HTTPException(404, "Não encontrado.")
    return {**_public(item), "html": store.body(item_id)}


@app.patch("/api/items/{item_id}")
def patch_item(item_id: str, body: ItemPatch):
    _valid_id(item_id)
    if not store.get(item_id):
        raise HTTPException(404, "Não encontrado.")
    return _public(store.update(item_id, body.read, body.progress))


@app.delete("/api/items/{item_id}")
def delete_item(item_id: str):
    _valid_id(item_id)
    if not store.delete(item_id):
        raise HTTPException(404, "Não encontrado.")
    return {"ok": True}


@app.get("/media/{item_id}/{name}")
def media(item_id: str, name: str):
    if not store.ID_RE.match(item_id) or not store.NAME_RE.match(name):
        raise HTTPException(404, "Não encontrado.")
    f = store.ARTIGOS / item_id / name
    if not f.is_file():
        raise HTTPException(404, "Não encontrado.")
    return FileResponse(f, headers={"Cache-Control": "public, max-age=31536000, immutable"})


app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")

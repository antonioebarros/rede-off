"""Banco de dados (SQLite) e arquivos dos artigos salvos.

Tudo fica na pasta de dados (SALVOS_DATA_DIR):
    salvos.db                  lista de itens
    artigos/<id>/artigo.html   o texto limpo
    artigos/<id>/<imagem>      as imagens do artigo
"""
import os
import re
import secrets
import shutil
import sqlite3
import time
import urllib.parse
from pathlib import Path

DATA = Path(os.environ.get("SALVOS_DATA_DIR", "./dados"))
DB = DATA / "salvos.db"
ARTIGOS = DATA / "artigos"

ID_RE = re.compile(r"^[0-9a-f]{10}$")
NAME_RE = re.compile(r"^[0-9a-f]{12}\.(jpg|png|gif|webp)$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
  id TEXT PRIMARY KEY, url TEXT NOT NULL UNIQUE, final_url TEXT NOT NULL,
  title TEXT NOT NULL, site TEXT, byline TEXT, excerpt TEXT, text TEXT,
  minutes INTEGER, image TEXT, saved_at INTEGER NOT NULL,
  read INTEGER NOT NULL DEFAULT 0, progress REAL NOT NULL DEFAULT 0, opened_at INTEGER
);
"""
LIST_COLS = "id, url, final_url, title, site, byline, excerpt, minutes, image, saved_at, read, progress, opened_at"
_TRACKING = re.compile(r"^(utm_.*|fbclid|gclid|mc_cid|mc_eid|igshid|ref|ref_src|s_cid)$", re.I)


def init():
    ARTIGOS.mkdir(parents=True, exist_ok=True)
    with _db() as c:
        c.executescript(SCHEMA)


def _db():
    c = sqlite3.connect(DB, timeout=10)
    c.row_factory = sqlite3.Row
    return c


def new_id():
    return secrets.token_hex(5)


def normalize(url):
    """Mesmo link, mesma chave: tira #fragmento e rastreadores (utm_*, fbclid...)."""
    p = urllib.parse.urlsplit(url.strip())
    q = [(k, v) for k, v in urllib.parse.parse_qsl(p.query, keep_blank_values=True) if not _TRACKING.match(k)]
    path = p.path or "/"
    return urllib.parse.urlunsplit((p.scheme.lower(), p.netloc.lower(), path, urllib.parse.urlencode(q), ""))


def find_by_url(*urls):
    with _db() as c:
        for u in urls:
            row = c.execute(f"SELECT {LIST_COLS} FROM items WHERE url = ?", (u,)).fetchone()
            if row:
                return dict(row)
    return None


def add(item_id, url, art):
    """Grava arquivos e linha do banco. Se algo falhar, não deixa sobra."""
    d = ARTIGOS / item_id
    d.mkdir(parents=True, exist_ok=True)
    try:
        (d / "artigo.html").write_text(art.html, encoding="utf-8")
        for name, data in art.images.items():
            (d / name).write_bytes(data)
        with _db() as c:
            c.execute(
                "INSERT INTO items (id, url, final_url, title, site, byline, excerpt, text, minutes, image, saved_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (item_id, url, art.final_url, art.title, art.site, art.byline, art.excerpt, art.text,
                 art.minutes, art.image, int(time.time())))
    except Exception:
        shutil.rmtree(d, ignore_errors=True)
        raise
    return get(item_id)


def get(item_id):
    with _db() as c:
        row = c.execute(f"SELECT {LIST_COLS} FROM items WHERE id = ?", (item_id,)).fetchone()
    return dict(row) if row else None


def body(item_id):
    f = ARTIGOS / item_id / "artigo.html"
    return f.read_text(encoding="utf-8") if f.is_file() else ""


def _like(term):
    return "%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def listing(q="", flt="todos", limit=200):
    where, args = [], []
    for term in q.split()[:6]:
        where.append("(title LIKE ? ESCAPE '\\' OR site LIKE ? ESCAPE '\\' OR text LIKE ? ESCAPE '\\')")
        args += [_like(term)] * 3
    if flt == "nao-lidos":
        where.append("read = 0")
    elif flt == "lidos":
        where.append("read = 1")
    elif flt == "lendo":
        where.append("read = 0 AND progress >= 0.02 AND progress < 0.97")
    sql = f"SELECT {LIST_COLS} FROM items"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY COALESCE(opened_at, saved_at) DESC" if flt == "lendo" else " ORDER BY saved_at DESC"
    with _db() as c:
        rows = [dict(r) for r in c.execute(sql + " LIMIT ?", (*args, limit))]
        counts = dict(c.execute(
            "SELECT COUNT(*) AS todos, COALESCE(SUM(read = 0), 0) AS nao_lidos, COALESCE(SUM(read = 1), 0) AS lidos"
            " FROM items").fetchone())
    return rows, {"todos": counts["todos"], "nao-lidos": counts["nao_lidos"], "lidos": counts["lidos"]}


def update(item_id, read=None, progress=None):
    sets, args = [], []
    if read is not None:
        sets.append("read = ?")
        args.append(1 if read else 0)
    if progress is not None:
        sets += ["progress = ?", "opened_at = ?"]
        args += [max(0.0, min(1.0, float(progress))), int(time.time())]
    if not sets:
        return get(item_id)
    with _db() as c:
        c.execute(f"UPDATE items SET {', '.join(sets)} WHERE id = ?", (*args, item_id))
    return get(item_id)


def delete(item_id):
    with _db() as c:
        n = c.execute("DELETE FROM items WHERE id = ?", (item_id,)).rowcount
    shutil.rmtree(ARTIGOS / item_id, ignore_errors=True)
    return n > 0

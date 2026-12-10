from pathlib import Path
import os, re, mimetypes, hashlib, secrets, sqlite3, threading, time, unicodedata
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from .guard import Guard
from . import pin

MUSIC = os.environ.get("MUSIC_DIR", "/musica")
MUSIC_EXTRA = os.environ.get("MUSIC_EXTRA_DIR", "/musica-extra")
EXTRA_PREFIX = "@extra/"
EMBEDDED_PREFIX = "/embedded/"
DATA = os.environ.get("DATA_DIR", "/data")
AUDIO = {".mp3", ".flac", ".ogg", ".oga", ".opus", ".m4a", ".m4b", ".aac", ".wav"}
IMG = (".jpg", ".jpeg", ".png", ".webp")
MIME = {".mp3": "audio/mpeg", ".flac": "audio/flac", ".ogg": "audio/ogg", ".oga": "audio/ogg",
        ".opus": "audio/ogg", ".m4a": "audio/mp4", ".m4b": "audio/mp4", ".aac": "audio/aac", ".wav": "audio/wav"}
NUM = re.compile(r"^\s*(?:\d{1,3}\s*[-._)]+\s*|0\d\s+)")
SCHEMA = """CREATE TABLE IF NOT EXISTS artists(id TEXT PRIMARY KEY,name,cover,sort,priv,temp);
CREATE TABLE IF NOT EXISTS albums(id TEXT PRIMARY KEY,artist_id,name,cover,pos,priv,temp);
CREATE TABLE IF NOT EXISTS tracks(id TEXT PRIMARY KEY,album_id,title,path,ext,pos,temp);"""
mimetypes.add_type("application/manifest+json", ".webmanifest")
lock = threading.Lock()
SCANNING = False  # True enquanto a biblioteca está sendo lida (a tela inicial mostra "lendo...")
os.makedirs(DATA, exist_ok=True)


def env_int(name, default):
    """Lê um número do ambiente. Tolera aspas sobrando e texto que o compose não expandiu ('${X:-60}')."""
    v = os.environ.get(name, "").strip().strip("\"'")
    try:
        return int(v)
    except ValueError:
        return default


@asynccontextmanager
async def lifespan(app):
    init_pl()
    sig = signature()
    # A leitura da biblioteca roda em segundo plano: o servidor já atende (com o que estava salvo
    # da última vez) mesmo que a primeira varredura demore, e o container não "trava" ao iniciar.
    threading.Thread(target=boot, args=(sig,), daemon=True).start()
    yield


app = FastAPI(lifespan=lifespan)
app.add_middleware(Guard, names=('pirata', 'radiox'), env_prefix="PIRATA")  # anti DNS-rebinding e anti-CSRF


def fold(s):
    return "".join(c for c in unicodedata.normalize("NFD", (s or "").casefold()) if unicodedata.category(c) != "Mn")

def nat(s):
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", s.casefold())]

def sid(s):
    return hashlib.sha1(s.encode()).hexdigest()[:12]

def rel(p, base=MUSIC, temp=0):
    r = os.path.relpath(p, base)
    return (EXTRA_PREFIX + r) if temp else r

def db():
    c = sqlite3.connect(os.path.join(DATA, "radiox.db"))
    c.row_factory = sqlite3.Row
    c.create_function("fold", 1, fold)
    return c

def ls(p):
    try:
        return sorted((e for e in os.scandir(p) if not e.name.startswith(".") and not e.is_symlink()), key=lambda e: nat(e.name))
    except OSError:
        return []

def image(ents, names):
    f = {os.path.splitext(e.name)[0].casefold(): e.name for e in ents if e.is_file() and e.name.lower().endswith(IMG)}
    return next((f[n] for n in names if n in f), None)

def audio(p):
    out = []
    for root, dirs, files in os.walk(p):
        dirs[:] = sorted((d for d in dirs if not d.startswith(".")), key=nat)
        out += [os.path.join(root, f) for f in sorted(files, key=nat)
                if not f.startswith(".") and os.path.splitext(f)[1].lower() in AUDIO
                and not os.path.islink(os.path.join(root, f))]
    return out

def picture(path):
    try:
        import base64, mutagen
        from mutagen.flac import Picture
        f = mutagen.File(path)
        if f is None:
            return None
        if getattr(f, "pictures", None):
            return f.pictures[0].data
        t = f.tags
        if t is None:
            return None
        if hasattr(t, "getall") and t.getall("APIC"):
            return t.getall("APIC")[0].data
        if "covr" in t:
            return bytes(t["covr"][0])
        if "metadata_block_picture" in t:
            return Picture(base64.b64decode(t["metadata_block_picture"][0])).data
    except Exception:
        pass
    return None

def cover_picture(path):
    data = picture(path)
    if not data:
        return None
    if data.startswith(b"\xff\xd8\xff"):
        return data, "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return data, "png"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return data, "webp"
    return None


def private_cover_source(files, base, temp):
    for path in files[:3]:
        if cover_picture(path):
            return EMBEDDED_PREFIX + rel(path, base, temp)
    return None


def stamp(path, newest):
    """Data do cache = agora, ou a do arquivo mais novo se ela estiver no futuro (relógio errado)."""
    t = max(time.time(), newest)
    os.utime(path, (t, t))


def embedded_cover(bid, files):
    """Capa embutida nos primeiros arquivos do álbum. Guarda o resultado em data/covers:
    <id>.jpg|png|webp quando achou, <id>.none quando não há capa (para não reabrir os
    arquivos a cada varredura). Tudo é refeito se algum arquivo do álbum mudar."""
    d = os.path.join(DATA, "covers")
    os.makedirs(d, exist_ok=True)
    files = files[:3]
    try:
        newest = max(os.path.getmtime(f) for f in files)
    except (OSError, ValueError):
        return None
    for e in ("jpg", "png", "webp"):
        p = os.path.join(d, f"{bid}.{e}")
        if os.path.isfile(p) and os.path.getmtime(p) >= newest:
            return f"@{bid}.{e}"
    none = os.path.join(d, f"{bid}.none")
    if os.path.isfile(none) and os.path.getmtime(none) >= newest:
        return None
    for f in files:
        artwork = cover_picture(f)
        if artwork is None:
            continue
        b, e = artwork
        out = os.path.join(d, f"{bid}.{e}")
        with open(out, "wb") as fh:
            fh.write(b)
        stamp(out, newest)
        if os.path.isfile(none):
            os.remove(none)
        return f"@{bid}.{e}"
    open(none, "w").close()
    stamp(none, newest)
    return None

def rescan():
    global SCANNING
    with lock:
        SCANNING = True
        try:
            return _rescan()
        finally:
            SCANNING = False


def _roots():
    roots = [(MUSIC, 0)]
    if MUSIC_EXTRA and os.path.isdir(MUSIC_EXTRA):
        roots.append((MUSIC_EXTRA, 1))
    return roots


def _rescan():
    A, B, T = [], [], []
    idx = 0
    for base, temp in _roots():
        for a in (e for e in ls(base) if e.is_dir()):
            ents = ls(a.path)
            aimg = image(ents, ("artist", "cover", "folder", "front", "capa"))
            groups = [(e.name, e.path, False, audio(e.path), image(ls(e.path), ("cover", "folder", "front", "capa", "album")))
                      for e in ents if e.is_dir()]
            loose = [e.path for e in ents if e.is_file() and os.path.splitext(e.name)[1].lower() in AUDIO]
            if loose:
                groups.append(("singles", a.path, True, loose, aimg))
            aid, n = sid(rel(a.path, base, temp)), 0
            first_public, first_private = None, None
            ap, allp = temp or os.path.exists(os.path.join(a.path, ".privado")), True
            for j, (name, path, single, files, cov) in enumerate(g for g in groups if g[3]):
                bid = sid(rel(path, base, temp) + ("#s" if single else ""))
                bp = int(ap or (not single and os.path.exists(os.path.join(path, ".privado"))))
                if cov:
                    cp = rel(os.path.join(path, cov), base, temp)
                elif bp:
                    cp = private_cover_source(files, base, temp)
                else:
                    cp = None if single else embedded_cover(bid, files)
                allp = allp and bp
                if bp:
                    first_private = first_private or cp
                else:
                    first_public = first_public or cp
                B.append((bid, aid, name, cp, j, bp, temp))
                for k, f in enumerate(files):
                    stem, ext = os.path.splitext(os.path.basename(f))
                    rf = rel(f, base, temp)
                    T.append((sid(rf), bid, NUM.sub("", stem) or stem, rf, ext.lower(), k, temp))
                    n += 1
            if n:
                private = int(ap or allp)
                first = first_private if private else first_public
                artist_cover = rel(os.path.join(a.path, aimg), base, temp) if aimg else first
                A.append((aid, a.name, artist_cover, idx, private, temp))
                idx += 1
    c = db()
    with c:
        c.executescript("BEGIN; DROP TABLE IF EXISTS artists; DROP TABLE IF EXISTS albums; DROP TABLE IF EXISTS tracks;" + SCHEMA)
        c.executemany("INSERT OR REPLACE INTO artists VALUES(?,?,?,?,?,?)", A)
        c.executemany("INSERT OR REPLACE INTO albums VALUES(?,?,?,?,?,?,?)", B)
        c.executemany("INSERT OR REPLACE INTO tracks VALUES(?,?,?,?,?,?,?)", T)
    c.close()
    return {"artists": len(A), "albums": len(B), "tracks": len(T)}

AUTO_SCAN = env_int("AUTO_SCAN_SECONDS", 60)


def signature():
    """Impressão digital barata: só pastas (nome + data de modificação).
    Arquivo novo, removido, renomeado ou .privado mudam a data da pasta."""
    h = hashlib.sha1()
    stack = [base for base, _ in _roots()]
    while stack:
        p = stack.pop()
        try:
            h.update(f"{p}|{os.stat(p).st_mtime_ns}".encode())
            stack.extend(e.path for e in os.scandir(p) if e.is_dir(follow_symlinks=False))
        except OSError:
            pass
    return h.hexdigest()


def watcher(last):
    while True:
        time.sleep(AUTO_SCAN)
        try:
            now = signature()
            if now != last:
                last = now
                print("pastas mudaram, atualizando biblioteca...", flush=True)
                rescan()
        except Exception as e:
            print("falha na atualização automática:", e, flush=True)


def boot(sig):
    """Primeira varredura e, depois, a checagem periódica de pastas (tudo fora do caminho das requisições)."""
    try:
        rescan()
    except Exception as e:
        print("falha na primeira leitura da biblioteca:", e, flush=True)
    if AUTO_SCAN > 0:
        watcher(sig)


TRACKS = """SELECT t.id,t.title,t.ext,t.album_id,al.name AS album,al.cover IS NOT NULL AS cov,
ar.id AS artist_id,ar.name AS artist,al.priv AS priv,t.temp AS temp FROM tracks t JOIN albums al ON al.id=t.album_id
JOIN artists ar ON ar.id=al.artist_id """

def rows(sql, *a):
    c = db()
    try:
        return [dict(r) for r in c.execute(sql, a)]
    finally:
        c.close()

class Pin(BaseModel):
    pin: str

PIN_DIR = Path(DATA)
SESS_TTL = 12 * 3600
SESS, FAILS = {}, []  # SESS: token -> (validade, impressão digital do PIN usado)

def unlocked(r: Request):
    """Cofre aberto = cookie conhecido, dentro da validade e emitido para o PIN que vale agora.
    Trocar ou apagar o PIN tranca todo mundo na hora."""
    tok = r.cookies.get("rx_s") or ""
    s = SESS.get(tok)
    if not s:
        return False
    if s[0] < time.time():
        SESS.pop(tok, None)
        return False
    return s[1] == pin.fingerprint(PIN_DIR)

@app.get("/api/state")
def state(request: Request):
    return {"open": unlocked(request), "scanning": SCANNING}

@app.post("/api/unlock")
def unlock(b: Pin, response: Response):
    now = time.time()
    FAILS[:] = [t for t in FAILS if now - t < 60]
    if len(FAILS) >= 5:
        raise HTTPException(429)
    if not pin.fingerprint(PIN_DIR):
        raise HTTPException(404)
    if not pin.verify(PIN_DIR, b.pin.strip()):
        FAILS.append(now)
        raise HTTPException(403)
    for k in [k for k, v in SESS.items() if v[0] < now]:  # limpa sessões vencidas
        del SESS[k]
    tok = secrets.token_urlsafe(24)
    SESS[tok] = (now + SESS_TTL, pin.fingerprint(PIN_DIR))
    response.set_cookie("rx_s", tok, httponly=True, samesite="lax", max_age=SESS_TTL)
    return {}

@app.post("/api/lock")
def relock(request: Request, response: Response):
    SESS.pop(request.cookies.get("rx_s") or "", None)
    response.delete_cookie("rx_s")
    return {}

@app.get("/api/artists")
def artists(request: Request):
    v = unlocked(request)
    return rows("SELECT id,name,priv,temp,cover IS NOT NULL AS cov,(SELECT COUNT(*) FROM albums WHERE artist_id=artists.id"
                + ("" if v else " AND priv=0") + ") AS albums FROM artists " + ("" if v else "WHERE priv=0 ") + "ORDER BY sort")

@app.get("/api/artists/{id}")
def artist(id: str, request: Request):
    v = unlocked(request)
    a = rows("SELECT id,name,priv,temp FROM artists WHERE id=?", id)
    if not a or (a[0]["priv"] and not v):
        raise HTTPException(404)
    a[0]["albums"] = rows("SELECT id,name,priv,temp,cover IS NOT NULL AS cov,(SELECT COUNT(*) FROM tracks WHERE album_id=albums.id) AS tracks FROM albums WHERE artist_id=?"
                          + ("" if v else " AND priv=0") + " ORDER BY pos", id)
    return a[0]

@app.get("/api/albums/{id}")
def album(id: str, request: Request):
    a = rows("SELECT al.id,al.name,al.priv,al.temp,al.cover IS NOT NULL AS cov,ar.id AS artist_id,ar.name AS artist FROM albums al JOIN artists ar ON ar.id=al.artist_id WHERE al.id=?", id)
    if not a or (a[0]["priv"] and not unlocked(request)):
        raise HTTPException(404)
    a[0]["tracks"] = rows(TRACKS + "WHERE t.album_id=? ORDER BY t.pos", id)
    return a[0]

@app.get("/api/search")
def search(request: Request, q: str = ""):
    k = "%" + fold(q).replace("%", "").replace("_", "") + "%"
    f = "" if unlocked(request) else " AND {}.priv=0"
    return {"artists": rows("SELECT id,name,temp,cover IS NOT NULL AS cov,0 AS albums FROM artists WHERE fold(name) LIKE ?" + f.format("artists") + " ORDER BY sort LIMIT 30", k),
            "albums": rows("SELECT id,name,temp,cover IS NOT NULL AS cov,0 AS tracks FROM albums WHERE fold(name) LIKE ?" + f.format("albums") + " LIMIT 30", k),
            "tracks": rows(TRACKS + "WHERE fold(t.title) LIKE ?" + f.format("al") + " ORDER BY ar.sort,al.pos,t.pos LIMIT 60", k)}

@app.post("/api/rescan")
def rescan_api():
    return rescan()

def safe(p):
    if p.startswith(EXTRA_PREFIX):
        base, sub = MUSIC_EXTRA, p[len(EXTRA_PREFIX):]
    else:
        base, sub = MUSIC, p
    full = os.path.abspath(os.path.join(base, sub))
    resolved = os.path.realpath(full)
    real_base = os.path.realpath(base)
    if not resolved.startswith(real_base + os.sep) or resolved != full or not os.path.isfile(full):
        raise HTTPException(404)
    return full

@app.get("/api/cover/{kind}/{id}")
def cover(kind: str, id: str, request: Request):
    t = {"album": "albums", "artist": "artists"}.get(kind)
    r = rows(f"SELECT cover,priv FROM {t} WHERE id=?", id) if t else []
    if not r or not r[0]["cover"] or (r[0]["priv"] and not unlocked(request)):
        raise HTTPException(404)
    c = r[0]["cover"]
    if c.startswith(EMBEDDED_PREFIX):
        artwork = cover_picture(safe(c.removeprefix(EMBEDDED_PREFIX)))
        if artwork is None:
            raise HTTPException(404)
        data, ext = artwork
        return Response(data, media_type=f"image/{'jpeg' if ext == 'jpg' else ext}",
                        headers={"Cache-Control": "no-store"})
    if c.startswith("@") and "/" not in c:
        p = os.path.join(DATA, "covers", c[1:])
    else:
        p = safe(c)
    if not os.path.isfile(p):
        raise HTTPException(404)
    cache_control = "no-store" if r[0]["priv"] else "private, max-age=3600"
    return FileResponse(p, headers={"Cache-Control": cache_control})

@app.get("/api/stream/{id}")
def stream(id: str, request: Request):
    r = rows("SELECT t.path,t.ext,al.priv FROM tracks t JOIN albums al ON al.id=t.album_id WHERE t.id=?", id)
    if not r or (r[0]["priv"] and not unlocked(request)):
        raise HTTPException(404)
    return FileResponse(safe(r[0]["path"]), media_type=MIME.get(r[0]["ext"], "application/octet-stream"))

class Name(BaseModel):
    name: str

class Ids(BaseModel):
    ids: list[str]

def init_pl():
    c = db()
    with c:
        c.executescript("""CREATE TABLE IF NOT EXISTS playlists(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS pl_tracks(pid INTEGER,path TEXT,pos INTEGER);""" + SCHEMA)
    c.close()

def run(sql, *a):
    c = db()
    try:
        with c:
            return c.execute(sql, a).lastrowid
    finally:
        c.close()

def hide_pl(v):
    return "" if v else " AND NOT EXISTS (SELECT 1 FROM pl_tracks x JOIN tracks t ON t.path=x.path JOIN albums al ON al.id=t.album_id WHERE x.pid=p.id AND al.priv=1)"

@app.get("/api/playlists")
def pls(request: Request):
    return rows("SELECT p.id,p.name,(SELECT COUNT(*) FROM pl_tracks x JOIN tracks t ON t.path=x.path WHERE x.pid=p.id) AS n FROM playlists p WHERE 1=1"
                + hide_pl(unlocked(request)) + " ORDER BY p.name COLLATE NOCASE")

@app.post("/api/playlists")
def pl_new(b: Name):
    return {"id": run("INSERT INTO playlists(name) VALUES(?)", b.name.strip()[:80] or "sem nome")}

@app.get("/api/playlists/{id}")
def pl_get(id: int, request: Request):
    p = rows("SELECT p.id,p.name FROM playlists p WHERE p.id=?" + hide_pl(unlocked(request)), id)
    if not p:
        raise HTTPException(404)
    p[0]["tracks"] = rows(TRACKS + "JOIN pl_tracks x ON x.path=t.path WHERE x.pid=? ORDER BY x.pos", id)
    return p[0]

@app.put("/api/playlists/{id}")
def pl_ren(id: int, b: Name):
    run("UPDATE playlists SET name=? WHERE id=?", b.name.strip()[:80] or "sem nome", id)
    return {}

@app.delete("/api/playlists/{id}")
def pl_del(id: int):
    run("DELETE FROM pl_tracks WHERE pid=?", id)
    run("DELETE FROM playlists WHERE id=?", id)
    return {}

@app.post("/api/playlists/{id}/tracks")
def pl_add(id: int, b: Ids):
    for tid in b.ids:
        r = rows("SELECT path FROM tracks WHERE id=?", tid)
        if r and not rows("SELECT 1 FROM pl_tracks WHERE pid=? AND path=?", id, r[0]["path"]):
            run("INSERT INTO pl_tracks VALUES(?,?,(SELECT COALESCE(MAX(pos),0)+1 FROM pl_tracks WHERE pid=?))", id, r[0]["path"], id)
    return {}

@app.delete("/api/playlists/{id}/tracks/{tid}")
def pl_rm(id: int, tid: str):
    run("DELETE FROM pl_tracks WHERE pid=? AND path=(SELECT path FROM tracks WHERE id=?)", id, tid)
    return {}

@app.middleware("http")
async def no_cache(request: Request, call_next):
    r = await call_next(request)
    if request.cookies.get("rx_s") or request.url.path in ("/api/unlock", "/api/lock"):
        r.headers["Cache-Control"] = "no-store"
    elif request.url.path in ("/sw.js", "/manifest.webmanifest"):
        r.headers["Cache-Control"] = "no-cache"
    return r

app.mount("/", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "static"), html=True), name="static")

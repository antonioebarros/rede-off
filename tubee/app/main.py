from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import parse_qs, quote

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from .guard import Guard
from . import config, db, media, subtitles, vault
from .links import external_player_links
from .scanner import Library
from .streaming import range_response

BASE_DIR = Path(__file__).parent

# Duas visões da mesma pasta: a pública (sem pastas marcadas com .oculto) e a
# completa, usada só por quem abriu o cofre com o PIN.
public_library = Library(config.VIDEOS_DIR)
full_library = Library(config.VIDEOS_DIR, include_hidden=True, extra_root=config.VIDEOS_EXTRA_DIR)


def _unlocked(request: Request) -> bool:
    return vault.verify_token(request.cookies.get(vault.COOKIE))


def lib(request: Request) -> Library:
    """Biblioteca que esta requisição pode ver."""
    return full_library if _unlocked(request) else public_library


def _vault_context(request: Request) -> dict:
    """Variáveis disponíveis em todos os templates (para o "_" do topo)."""
    return {"vault_open": _unlocked(request)}


def _vault_opened() -> RedirectResponse:
    """Vai para o início já com o cofre aberto (cookie assinado, expira sozinho)."""
    response = RedirectResponse("/", status_code=303)
    response.set_cookie(vault.COOKIE, vault.make_token(), max_age=config.VAULT_TTL,
                        httponly=True, samesite="lax")
    return response


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init()
    config.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    public_library.refresh(force=True)
    full_library.refresh(force=True)
    yield


app = FastAPI(title="Tubee", lifespan=lifespan)
app.add_middleware(Guard, names=('tubee',), env_prefix="TUBEE")  # anti DNS-rebinding e anti-CSRF
@app.middleware("http")
async def private_responses(request: Request, call_next):
    response = await call_next(request)
    if vault.COOKIE in request.cookies or request.url.path.startswith(("/vault", "/api/vault")):
        response.headers["Cache-Control"] = "no-store"
    return response


app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
def _site_context(request: Request) -> dict:
    return {"tz": config.TIMEZONE}


templates = Jinja2Templates(directory=BASE_DIR / "templates", context_processors=[_vault_context, _site_context])


def render(request: Request, name: str, context: dict) -> HTMLResponse:
    # no-store: ao fechar o cofre, o botão "voltar" não mostra páginas antigas do cache
    return templates.TemplateResponse(request, name, context, headers={"Cache-Control": "no-store"})


def _video_or_404(library: Library, video_id: str):
    video = library.get_video(video_id)
    if video is None:
        raise HTTPException(404, "Vídeo não encontrado")
    return video


# --- páginas ---------------------------------------------------------------
def _continue_items(library: Library, limit: int = 8) -> list[dict]:
    """Vídeos em andamento, ignorando os que sumiram ou estão ocultos."""
    items = []
    for row in db.recent(limit * 3):
        video = library.videos.get(row["video_id"])
        if video is None:
            continue
        left = max(1, round((row["duration"] - row["position"]) / 60))
        items.append({
            "video": video,
            "fraction": row["position"] / row["duration"],
            "label": library.path_label(video.category_id),
            "left": f"faltam {left} min",
        })
        if len(items) == limit:
            break
    return items


def _fmt_size(num_bytes: int) -> str:
    if not num_bytes or num_bytes <= 0:
        return ""
    val = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if val < 1024.0 or unit == "TB":
            if unit in ("B", "KB"):
                return f"{int(round(val))} {unit}"
            return f"{val:.2f}".replace(".", ",") + f" {unit}"
        val /= 1024.0
    return ""


def _fmt_dur_short(seconds: float) -> str:
    total = int(round(seconds or 0))
    if total <= 0:
        return ""
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h > 0 else f"{m:02d}:{s:02d}"


def _pick_play_target(videos, progress: dict[str, float]) -> tuple[str | None, str]:
    if not videos:
        return None, "▶ Assistir"
    for idx, v in enumerate(videos, 1):
        p = progress.get(v.id, 0.0)
        if 0.01 < p < 0.90:
            return v.id, f"▶ Continuar #{idx:02d}"
    if any(progress.get(v.id, 0.0) >= 0.90 for v in videos):
        for idx, v in enumerate(videos, 1):
            if progress.get(v.id, 0.0) < 0.90:
                return v.id, f"▶ Próximo #{idx:02d}"
    return videos[0].id, "▶ Assistir"


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    library = lib(request)
    library.refresh()
    progress = db.all_progress()
    all_meta = db.all_category_meta()
    brief = db.all_mediainfo_brief()
    cat_cards = [_cat_json(c, progress, all_meta) for c in library.root_cat.children]
    return render(request, "home.html", {
        "cat": library.root_cat, "crumbs": [], "progress": progress,
        "cat_cards": cat_cards, "brief": brief,
        "fmt_size": _fmt_size, "fmt_dur": _fmt_dur_short,
        "continue_items": _continue_items(library),
        # usados só na tela vazia (primeira vez, sem vídeos)
        "videos_dir": str(config.VIDEOS_DIR), "videos_dir_ok": config.VIDEOS_DIR.is_dir(),
        "video_exts": ", ".join(sorted(e.lstrip(".") for e in config.VIDEO_EXTS)),
        "scan_ttl": config.SCAN_TTL,
    })


@app.get("/c/{cat_id}", response_class=HTMLResponse)
def category(request: Request, cat_id: str):
    library = lib(request)
    cat = library.get_category(cat_id)
    if cat is None:
        raise HTTPException(404, "Categoria não encontrada")
    progress = db.all_progress()
    all_meta = db.all_category_meta()
    brief = db.all_mediainfo_brief()
    cat_data = _cat_json(cat, progress, all_meta)
    child_cards = [_cat_json(c, progress, all_meta) for c in cat.children]
    meta = cat_data["meta"]
    should_hero = bool(
        cat.videos
        or cat_data["has_grid"]
        or cat_data["has_banner"]
        or any(
            meta.get(k) not in (None, "")
            for k in ("display_title", "media_type", "year", "genres", "creator", "synopsis", "rating", "status")
        )
    )
    play_id, play_label = _pick_play_target(cat.videos, progress)
    return render(request, "category.html", {
        "cat": cat, "cat_data": cat_data, "child_cards": child_cards,
        "should_hero": should_hero, "play_id": play_id, "play_label": play_label,
        "crumbs": library.breadcrumb(cat_id), "progress": progress, "brief": brief,
        "fmt_size": _fmt_size, "fmt_dur": _fmt_dur_short,
    })


@app.get("/search", response_class=HTMLResponse)
def search(request: Request, q: str = ""):
    library = lib(request)
    q = q.strip()[:100]
    cats, vids = library.search(q)
    progress = db.all_progress()
    all_meta = db.all_category_meta()
    brief = db.all_mediainfo_brief()
    cat_cards = [_cat_json(c, progress, all_meta) for c in cats]
    return render(request, "search.html", {
        "q": q, "cats": cats, "cat_cards": cat_cards, "vids": vids, "crumbs": [],
        "progress": progress, "brief": brief,
        "fmt_size": _fmt_size, "fmt_dur": _fmt_dur_short,
        "labels": {c.id: library.path_label(c.parent_id) for c in cats}
                  | {v.id: library.path_label(v.category_id) for v in vids},
    })


@app.get("/watch/{video_id}", response_class=HTMLResponse)
def watch(request: Request, video_id: str):
    library = lib(request)
    video = _video_or_404(library, video_id)
    state = media.status(video)
    if state == "idle":
        media.start_prepare(video)
        state = "preparing"
    prev_v, next_v = library.neighbors(video)
    folder = library.get_category(video.category_id)
    app_url, app_intent = external_player_links(
        str(request.base_url), video.id, video.path.name, video.title,
        vault.make_file_token(video.id, request.cookies.get(vault.COOKIE))
        if public_library.get_video(video.id) is None else "")
    return render(request, "player.html", {
        "video": video, "state": state, "prev": prev_v, "next": next_v,
        "app_url": app_url, "app_intent": app_intent,
        "crumbs": library.breadcrumb(video.category_id),
        "saved": db.get_progress(video.id),
        "queue": folder.videos if folder else [], "progress": db.all_progress(),
    })


@app.post("/refresh")
def refresh(request: Request):
    public_library.refresh(force=True)
    full_library.refresh(force=True)
    return RedirectResponse(request.headers.get("referer", "/"), status_code=303)


# --- cofre -----------------------------------------------------------------
@app.get("/vault", response_class=HTMLResponse)
def vault_page(request: Request, e: str = ""):
    if not vault.configured():  # ainda sem PIN: o primeiro acesso cria um
        return RedirectResponse("/vault/setup", status_code=303)
    if _unlocked(request):
        return RedirectResponse("/", status_code=303)
    return render(request, "vault.html", {"crumbs": [], "error": e, "mode": "unlock"})


@app.get("/vault/setup", response_class=HTMLResponse)
def vault_setup_page(request: Request, e: str = ""):
    if vault.configured():
        return RedirectResponse("/vault", status_code=303)
    return render(request, "vault.html", {"crumbs": [], "error": e, "mode": "setup"})


@app.post("/vault/setup")
async def vault_setup(request: Request):
    if vault.configured():  # já existe PIN: criar outro por aqui não é permitido
        return RedirectResponse("/vault", status_code=303)
    body = (await request.body())[:1024].decode("utf-8", "replace")
    form = parse_qs(body)
    pin = (form.get("pin") or [""])[0].strip()
    again = (form.get("again") or [""])[0].strip()
    if len(pin) < vault.MIN_PIN:
        return RedirectResponse("/vault/setup?e=short", status_code=303)
    if pin != again:
        return RedirectResponse("/vault/setup?e=mismatch", status_code=303)
    try:
        if not vault.set_pin(pin):
            return RedirectResponse("/vault", status_code=303)
    except OSError:
        return RedirectResponse("/vault/setup?e=write", status_code=303)
    return _vault_opened()


@app.post("/vault/unlock")
async def vault_unlock(request: Request):
    if not vault.configured():
        raise HTTPException(404)
    body = (await request.body())[:1024].decode("utf-8", "replace")
    pin = (parse_qs(body).get("pin") or [""])[0]
    result = vault.attempt(pin)
    if result != "ok":
        return RedirectResponse(f"/vault?e={result}", status_code=303)
    return _vault_opened()


@app.post("/vault/lock")
def vault_lock(request: Request):
    vault.revoke(request.cookies.get(vault.COOKIE))
    response = RedirectResponse("/", status_code=303)
    response.delete_cookie(vault.COOKIE)
    return response


# --- mídia -----------------------------------------------------------------
@app.get("/media/{video_id}")
def stream(request: Request, video_id: str):
    path = media.playable_path(_video_or_404(lib(request), video_id))
    if path is None:
        raise HTTPException(409, "Vídeo ainda não está pronto para reprodução")
    return range_response(request, path)


@app.get("/file/{video_id}/{filename}")
def original_file(request: Request, video_id: str, filename: str, t: str = ""):
    """Arquivo ORIGINAL, sem conversão, para players externos (mpv, VLC...).
    O 'filename' da URL é ignorado: o arquivo vem sempre do ID.
    Apps externos não enviam o cookie do cofre; o token 't' (assinado, só deste vídeo)
    libera vídeos ocultos para eles."""
    library = full_library if vault.verify_file_token(t, video_id) else lib(request)
    video = _video_or_404(library, video_id)
    response = range_response(request, video.path)
    if public_library.get_video(video_id) is None:
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/sub/{sub_id}")
def subtitle(request: Request, sub_id: str):
    sub = lib(request).get_subtitle(sub_id)
    if sub is None:
        raise HTTPException(404, "Legenda não encontrada")
    return Response(subtitles.to_vtt(sub.path), media_type="text/vtt; charset=utf-8")


@app.get("/thumb/{video_id}")
def thumb(request: Request, video_id: str):
    video = _video_or_404(lib(request), video_id)
    if video.private:
        jpeg = media.private_thumbnail(video)
        if jpeg is None:
            raise HTTPException(404)
        return Response(jpeg, media_type="image/jpeg", headers={"Cache-Control": "no-store"})
    path = media.thumbnail(video)
    if path is None:
        raise HTTPException(404)
    return FileResponse(path, media_type="image/jpeg",
                        headers={"Cache-Control": "private, max-age=86400"})


@app.get("/art/{cat_id}/{kind}")
def category_art(request: Request, cat_id: str, kind: str):
    if kind not in media.ART_KINDS:
        raise HTTPException(404)
    cat = lib(request).get_category(cat_id)
    if cat is None:
        raise HTTPException(404, "Categoria não encontrada")
    path = media.resolve_art_path(cat, kind)
    if path is None or not path.is_file():
        raise HTTPException(404)
    return FileResponse(
        path,
        media_type=media.art_media_type(path),
        headers={"Cache-Control": "no-cache"},
    )


# --- API do player ---------------------------------------------------------
class ProgressIn(BaseModel):
    position: float
    duration: float


class WatchedIn(BaseModel):
    duration: float = 0.0


class CategoryMetaIn(BaseModel):
    display_title: str = ""
    media_type: str = ""
    year: str = ""
    genres: str = ""
    creator: str = ""
    synopsis: str = ""
    rating: float | None = None
    status: str = ""


@app.get("/api/status/{video_id}")
def api_status(request: Request, video_id: str):
    video = _video_or_404(lib(request), video_id)
    state = media.status(video)
    if state == "idle":  # o estado fica em memória: após reiniciar o container, recomeça o preparo
        media.start_prepare(video)
        state = "preparing"
    return {"state": state}


@app.post("/api/progress/{video_id}", status_code=204)
def api_save_progress(request: Request, video_id: str, body: ProgressIn):
    _video_or_404(lib(request), video_id)
    db.save_progress(video_id, max(body.position, 0.0), max(body.duration, 0.0))


@app.post("/api/progress/{video_id}/watched", status_code=204)
def api_mark_watched(request: Request, video_id: str, body: WatchedIn | None = None):
    _video_or_404(lib(request), video_id)
    db.mark_watched(video_id, max(body.duration, 0.0) if body else 0.0)


@app.delete("/api/progress/{video_id}", status_code=204)
def api_clear_progress(request: Request, video_id: str):
    _video_or_404(lib(request), video_id)
    db.clear_progress(video_id)


# --- API JSON (cliente desktop nativo) -------------------------------------
def _video_json(library: Library, video, progress: dict[str, float],
                brief_map: dict[str, dict] | None = None,
                session: str | None = None) -> dict:
    thumb_v = video
    token = (vault.make_file_token(video.id, session)
             if session and public_library.get_video(video.id) is None else "")
    q = f"?t={token}" if token else ""
    prog = progress.get(video.id, 0.0)
    brief = (brief_map or {}).get(video.id) or {}
    return {
        "id": video.id,
        "title": video.title,
        "filename": video.path.name,
        "ext": video.ext,
        "size_bytes": video.size_bytes,
        "duration": brief.get("duration", 0.0),
        "resolution_tag": brief.get("resolution_tag", ""),
        "category_id": video.category_id,
        "label": library.path_label(video.category_id),
        "progress": prog,
        "watched": prog >= 0.90,
        "thumb_id": thumb_v.id,
        "file_path": f"/file/{video.id}/{quote(video.path.name, safe='')}{q}",
        "subtitles": [
            {"id": s.id, "lang": s.lang, "label": s.label, "path": f"/sub/{s.id}"}
            for s in video.subtitles
        ],
    }


def _art_info(cat, kind: str) -> tuple[bool, bool, str | None]:
    override = media.art_override_path(cat.id, kind)
    path = override or (cat.grid_path if kind == "grid" else cat.banner_path)
    if path is None or not path.is_file():
        return False, False, None
    try:
        ver = int(path.stat().st_mtime)
    except OSError:
        ver = 0
    return True, override is not None, f"/art/{cat.id}/{kind}?v={ver}"


def _cat_json(cat, progress: dict[str, float], all_meta: dict[str, dict] | None = None) -> dict:
    first = cat.first_video()
    has_grid, grid_override, grid_url = _art_info(cat, "grid")
    has_banner, banner_override, banner_url = _art_info(cat, "banner")
    meta = (all_meta or {}).get(cat.id) or {
        "display_title": "",
        "media_type": "",
        "year": "",
        "genres": "",
        "creator": "",
        "synopsis": "",
        "rating": None,
        "status": "",
    }
    all_vids = cat.all_videos()
    watched_count = sum(1 for v in all_vids if progress.get(v.id, 0.0) >= 0.90)
    return {
        "id": cat.id,
        "name": cat.name,
        "display_name": meta.get("display_title") or cat.name,
        "total": cat.total(),
        "video_count": len(cat.videos),
        "watched_count": watched_count,
        "total_size_bytes": cat.total_size_bytes,
        "hidden": cat.hidden,
        "temp": cat.temp,
        "thumb_id": first.id if first else None,
        "has_grid": has_grid,
        "has_banner": has_banner,
        "grid_is_override": grid_override,
        "banner_is_override": banner_override,
        "grid_url": grid_url,
        "banner_url": banner_url,
        "meta": meta,
    }


@app.get("/api/home")
def api_home(request: Request):
    library = lib(request)
    library.refresh()
    progress = db.all_progress()
    all_meta = db.all_category_meta()
    brief = db.all_mediainfo_brief()
    cont = [
        {
            **_video_json(library, item["video"], progress, brief),
            "fraction": item["fraction"],
            "left": item["left"],
        }
        for item in _continue_items(library)
    ]
    return {
        "vault_configured": vault.configured(),
        "vault_open": _unlocked(request),
        "continue_items": cont,
        "categories": [_cat_json(c, progress, all_meta) for c in library.root_cat.children],
        "videos": [_video_json(library, v, progress, brief) for v in library.root_cat.videos],
    }


@app.get("/api/c/{cat_id}")
def api_category(request: Request, cat_id: str):
    library = lib(request)
    cat = library.get_category(cat_id)
    if cat is None:
        raise HTTPException(404, "Categoria não encontrada")
    progress = db.all_progress()
    all_meta = db.all_category_meta()
    brief = db.all_mediainfo_brief()
    cat_data = _cat_json(cat, progress, all_meta)
    return {
        **cat_data,
        "vault_open": _unlocked(request),
        "crumbs": [{"id": c.id, "name": c.name} for c in library.breadcrumb(cat_id)],
        "categories": [_cat_json(c, progress, all_meta) for c in cat.children],
        "videos": [_video_json(library, v, progress, brief) for v in cat.videos],
    }


@app.put("/api/c/{cat_id}/meta")
def api_save_category_meta(request: Request, cat_id: str, body: CategoryMetaIn):
    cat = lib(request).get_category(cat_id)
    if cat is None:
        raise HTTPException(404, "Categoria não encontrada")
    saved = db.save_category_meta(cat_id, body.model_dump())
    return {"ok": True, "meta": saved}


@app.put("/api/c/{cat_id}/art/{kind}")
async def api_upload_category_art(request: Request, cat_id: str, kind: str):
    if kind not in media.ART_KINDS:
        raise HTTPException(400, "Tipo de arte inválido")
    cat = lib(request).get_category(cat_id)
    if cat is None:
        raise HTTPException(404, "Categoria não encontrada")
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > media.MAX_ART_BYTES:
            raise HTTPException(413, "Imagem muito grande (máximo 12 MB)")
        chunks.append(chunk)
    try:
        media.save_art_override(cat_id, kind, b"".join(chunks))
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    has_art, is_ov, art_url = _art_info(cat, kind)
    return {"ok": True, "has_art": has_art, "is_override": is_ov, "url": art_url}


@app.delete("/api/c/{cat_id}/art/{kind}")
def api_delete_category_art(request: Request, cat_id: str, kind: str):
    if kind not in media.ART_KINDS:
        raise HTTPException(400, "Tipo de arte inválido")
    cat = lib(request).get_category(cat_id)
    if cat is None:
        raise HTTPException(404, "Categoria não encontrada")
    media.delete_art_override(cat_id, kind)
    has_art, is_ov, art_url = _art_info(cat, kind)
    return {"ok": True, "has_art": has_art, "is_override": is_ov, "url": art_url}


@app.get("/api/c/{cat_id}/mediainfo")
def api_category_mediainfo(request: Request, cat_id: str):
    cat = lib(request).get_category(cat_id)
    if cat is None:
        raise HTTPException(404, "Categoria não encontrada")
    return media.folder_mediainfo_summary(cat)


@app.get("/api/search")
def api_search(request: Request, q: str = ""):
    library = lib(request)
    q = q.strip()[:100]
    cats, vids = library.search(q)
    progress = db.all_progress()
    all_meta = db.all_category_meta()
    brief = db.all_mediainfo_brief()
    return {
        "q": q,
        "categories": [
            {**_cat_json(c, progress, all_meta), "label": library.path_label(c.parent_id)}
            for c in cats
        ],
        "videos": [_video_json(library, v, progress, brief) for v in vids],
    }


@app.get("/api/video/{video_id}")
def api_video(request: Request, video_id: str):
    library = lib(request)
    video = _video_or_404(library, video_id)
    progress = db.all_progress()
    brief = db.all_mediainfo_brief()
    prev_v, next_v = library.neighbors(video)
    folder = library.get_category(video.category_id)
    return {
        "video": _video_json(library, video, progress, brief, session=request.cookies.get(vault.COOKIE)),
        "saved": db.get_progress(video.id),
        "prev": _video_json(library, prev_v, progress, brief) if prev_v else None,
        "next": _video_json(library, next_v, progress, brief) if next_v else None,
        "queue": [_video_json(library, v, progress, brief) for v in (folder.videos if folder else [])],
        "crumbs": [{"id": c.id, "name": c.name} for c in library.breadcrumb(video.category_id)],
    }


@app.post("/api/refresh")
def api_refresh():
    public_library.refresh(force=True)
    full_library.refresh(force=True)
    return {"ok": True}


class VaultUnlockIn(BaseModel):
    pin: str


@app.post("/api/vault/unlock")
def api_vault_unlock(body: VaultUnlockIn):
    if not vault.configured():
        raise HTTPException(404, "Cofre não configurado")
    result = vault.attempt(body.pin)
    if result != "ok":
        status = 429 if result == "wait" else 401
        raise HTTPException(status, "Muitas tentativas" if result == "wait" else "PIN incorreto")
    response = JSONResponse({"ok": True})
    response.set_cookie(vault.COOKIE, vault.make_token(), max_age=config.VAULT_TTL,
                        httponly=True, samesite="lax")
    return response


@app.post("/api/vault/lock")
def api_vault_lock(request: Request):
    vault.revoke(request.cookies.get(vault.COOKIE))
    response = JSONResponse({"ok": True})
    response.delete_cookie(vault.COOKIE)
    return response

"""Motor de download: analisa um link com o yt-dlp e baixa do jeito que você escolheu.

Regras de segurança: o usuário nunca manda opções do yt-dlp; só escolhas fechadas
(qualidade, idioma do áudio, legendas, pasta). Tudo é validado aqui.
"""
import ipaddress
import os
import re
import shutil
import socket
import urllib.parse
from pathlib import Path

import yt_dlp
from yt_dlp.utils import DownloadCancelled, DownloadError, sanitize_filename

VIDEOS = Path(os.environ.get("DL_VIDEOS_DIR", "/videos"))
MUSIC = Path(os.environ.get("DL_MUSIC_DIR", "/music"))
MUSIC_ENABLED = os.environ.get("DL_MUSIC_ENABLED", "1") != "0"
DATA = Path(os.environ.get("DL_DATA_DIR", "/data"))
MIN_FREE = int(os.environ.get("DL_MIN_FREE_GB", "2")) * 1024 ** 3

LANG_RE = re.compile(r"^[A-Za-z0-9_-]{2,12}$")
FOLDER_BAD = re.compile(r'[\x00-\x1f<>:"\\|?*]')
LANG_NAMES = {
    "pt": "Português", "pt-BR": "Português (Brasil)", "pt-PT": "Português (Portugal)", "en": "English",
    "en-US": "English (US)", "en-GB": "English (UK)", "es": "Español", "es-419": "Español (Latinoamérica)",
    "es-ES": "Español (España)", "fr": "Français", "de": "Deutsch", "it": "Italiano", "ja": "日本語",
    "ko": "한국어", "zh": "中文", "ru": "Русский", "ar": "العربية", "hi": "हिन्दी", "tr": "Türkçe",
    "nl": "Nederlands", "pl": "Polski", "id": "Indonesia", "uk": "Українська",
}


class Falha(Exception):
    """Erro com mensagem pronta para o usuário."""


# ---------- segurança do endereço ----------
OUTBOUND_PROXY = os.environ.get("OUTBOUND_PROXY", "")


def check_url(url):
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise Falha("Use um endereço que comece com http:// ou https://")
    if parts.username is not None or parts.password is not None:
        raise Falha("Endereços com credenciais são recusados.")
    if OUTBOUND_PROXY:
        return  # o proxy valida o destino e estabelece a conexão
    try:
        infos = socket.getaddrinfo(parts.hostname, parts.port or (443 if parts.scheme == "https" else 80),
                                   proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise Falha(f"Não consegui encontrar o site “{parts.hostname}”. Confira o endereço e a conexão.")
    for info in infos:
        if not ipaddress.ip_address(info[4][0].split("%")[0]).is_global:
            raise Falha("Esse endereço aponta para dentro da sua rede, então foi bloqueado por segurança.")


def clean_url(raw):
    raw = raw.strip()
    if " " in raw or "\n" in raw:
        raise Falha("Cole só o link, sem espaços.")
    if "://" not in raw:
        raw = "https://" + raw
    check_url(raw)
    return raw


# ---------- mensagens de erro ----------

_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def friendly(exc):
    msg = _ANSI.sub("", str(exc)).replace("ERROR:", "").strip()
    low = msg.lower()
    if "unsupported url" in low:
        return "Não sei baixar desse endereço (o site não é suportado ou o vídeo não está na página)."
    if "sign in to confirm" in low or "not a bot" in low:
        return "O YouTube pediu para confirmar que você não é um robô. Espere um pouco e tente de novo."
    if "private video" in low or "members-only" in low or "members only" in low:
        return "Esse vídeo é privado ou só para membros (exigiria login)."
    if "confirm your age" in low or "age-restricted" in low or "inappropriate for some users" in low:
        return "Vídeo com restrição de idade (exigiria login, que o Tubee Downloads não usa)."
    if "video unavailable" in low or "has been removed" in low or "no longer available" in low:
        return "Esse vídeo não está disponível."
    if "requested format is not available" in low:
        return "Essa combinação de qualidade e áudio não existe nesse vídeo. Escolha outra."
    if "drm" in low:
        return "Esse vídeo tem proteção (DRM) e não pode ser baixado."
    if "unable to extract" in low or "nsig" in low or "player response" in low:
        return ("Não consegui ler esse vídeo. Provavelmente o yt-dlp está desatualizado: "
                "rode ./downloads.sh update e tente de novo.")
    m = re.search(r"http error (\d{3})", low)
    if m:
        code = int(m.group(1))
        if code == 404:
            return "Página não encontrada (erro 404). Confira o link."
        if code == 429:
            return "O site recusou por excesso de pedidos (429). Espere um pouco e tente de novo."
        if code >= 500:
            return f"O site está com problema agora (erro {code}). Tente mais tarde."
        return f"O site recusou o acesso (erro {code}). Pode exigir login."
    first = msg.splitlines()[0] if msg else "falhou"
    return first[:300]


class _Quiet:
    def debug(self, m): pass
    def info(self, m): pass
    def warning(self, m): pass
    def error(self, m): pass


def _base_opts():
    opts = _common_opts()
    rt = os.environ.get("DL_JS_RUNTIME", "").strip().lower()   # padrão: deno (já vem na imagem)
    if rt in ("deno", "node", "bun", "quickjs"):
        opts["js_runtimes"] = {rt: {}}
    return opts


def _common_opts():
    return {
        "quiet": True, "no_warnings": True, "logger": _Quiet(), "noplaylist": True,
        "socket_timeout": 25, "retries": 5, "fragment_retries": 5,
        "cachedir": str(DATA / "cache"), "windowsfilenames": True, "updatetime": False,
        "color": "never", "proxy": OUTBOUND_PROXY,
    }


def lang_label(code):
    return LANG_NAMES.get(code) or LANG_NAMES.get(code.split("-")[0], code) if code else ""


# ---------- analisar ----------

def _pick_thumb(d):
    t = d.get("thumbnail")
    if isinstance(t, str) and t.startswith("https://"):
        return t
    thumbs = d.get("thumbnails") or []
    for item in reversed(thumbs):
        u = item.get("url") if isinstance(item, dict) else None
        if isinstance(u, str) and u.startswith("https://"):
            return u
    return ""


def _entry_url(e):
    for k in ("webpage_url", "url"):
        u = e.get(k)
        if isinstance(u, str) and u.startswith(("http://", "https://")):
            return u
    vid = e.get("id")
    if isinstance(vid, str) and vid and (e.get("ie_key") == "Youtube" or len(vid) == 11):
        return f"https://www.youtube.com/watch?v={vid}"
    return ""


def analyze(url, playlist=False):
    url = clean_url(url)
    if playlist:
        parts = urllib.parse.urlsplit(url)
        host = (parts.hostname or "").lower()
        if host == "youtu.be" or host == "youtube.com" or host.endswith(".youtube.com"):
            list_id = (urllib.parse.parse_qs(parts.query).get("list") or [""])[0].strip()
            if list_id:
                url = f"https://www.youtube.com/playlist?list={urllib.parse.quote(list_id, safe='')}"
    try:
        fmt, sort = format_spec("video", None, None)
        with yt_dlp.YoutubeDL({**_base_opts(), "skip_download": True, "format": fmt, "format_sort": sort,
                               "ignore_no_formats_error": True, "extract_flat": "in_playlist",
                               "noplaylist": not playlist}) as ydl:
            info = ydl.extract_info(url, download=False)
    except DownloadError as e:
        raise Falha(friendly(e))
    except Exception as e:  # noqa: BLE001 - o yt-dlp levanta vários tipos
        raise Falha(friendly(e))
    if not info:
        raise Falha("Não encontrei nenhum vídeo nesse endereço.")
    if info.get("_type") in ("playlist", "multi_video"):
        raw_entries = [e for e in (info.get("entries") or []) if isinstance(e, dict)]
        entries = []
        for e in raw_entries[:200]:
            eu = _entry_url(e)
            title = str(e.get("title") or "").strip()
            if not eu or title in ("[Private video]", "[Deleted video]"):
                continue
            entries.append({
                "url": eu,
                "title": title or "(sem título)",
                "duration": e.get("duration"),
                "thumbnail": _pick_thumb(e),
            })
        if not entries:
            raise Falha("Essa playlist não tem vídeos disponíveis para baixar.")
        total_dur = sum(e["duration"] for e in entries if isinstance(e["duration"], (int, float)))
        return {
            "is_playlist": True,
            "url": url,
            "id": str(info.get("id", "")),
            "title": info.get("title") or "Playlist",
            "uploader": info.get("uploader") or info.get("channel") or "",
            "duration": total_dur or None,
            "thumbnail": _pick_thumb(info) or entries[0]["thumbnail"],
            "site": info.get("extractor_key") or "",
            "qualities": [
                {"height": 2160, "h264": False},
                {"height": 1080, "h264": True},
                {"height": 720, "h264": True},
                {"height": 480, "h264": True},
                {"height": 360, "h264": True},
            ],
            "audio": [],
            "subs": [],
            "has_video": True,
            "has_audio": True,
            "entries": entries,
        }
    if info.get("is_live"):
        raise Falha("Transmissões ao vivo não são suportadas.")

    formats = info.get("formats") or []
    # codec desconhecido (None) conta como "pode ter": streams HLS e links diretos não dizem o codec
    has_v = lambda f: f.get("vcodec") != "none"  # noqa: E731
    has_a = lambda f: f.get("acodec") != "none"  # noqa: E731
    audio_only = lambda f: f.get("vcodec") == "none" and has_a(f)  # noqa: E731

    heights = {}
    for f in formats:
        h = f.get("height")
        if has_v(f) and h:
            heights[h] = heights.get(h, False) or str(f.get("vcodec", "")).startswith(("avc1", "h264"))
    qualities = [{"height": h, "h264": heights[h]} for h in sorted(heights, reverse=True)]

    langs = {}
    for f in formats:
        if audio_only(f) and f.get("language"):
            d = langs.setdefault(f["language"], {"default": False, "pref": -999})
            d["pref"] = max(d["pref"], f.get("language_preference") or 0)
            if "default" in str(f.get("format_note", "")).lower() or "original" in str(f.get("format_note", "")).lower():
                d["default"] = True
    audio = []
    if len(langs) >= 2:
        # a faixa "padrão" é a que o yt-dlp escolheria sozinho (sem você mexer); senão a marcada pelo site
        picked = next((f.get("language") for f in (info.get("requested_formats") or []) if audio_only(f)), None)
        flagged = [c for c, d in langs.items() if d["default"]]
        main = picked if picked in langs else (flagged[0] if flagged else max(langs, key=lambda c: langs[c]["pref"]))
        audio = [{"lang": c, "label": lang_label(c) or c, "default": c == main} for c in langs]
        audio.sort(key=lambda a: (not a["default"], a["label"]))

    subs = [{"lang": k, "label": lang_label(k) or k, "auto": False}
            for k in (info.get("subtitles") or {}) if LANG_RE.match(k) and k != "live_chat"]
    subs += [{"lang": k, "label": (lang_label(k.removesuffix("-orig")) or k) + " (automática)", "auto": True}
             for k in (info.get("automatic_captions") or {}) if k.endswith("-orig") and LANG_RE.match(k)]

    return {
        "url": url, "id": str(info.get("id", "")), "title": info.get("title") or "(sem título)",
        "uploader": info.get("uploader") or info.get("channel") or "", "duration": info.get("duration"),
        "thumbnail": info.get("thumbnail") if str(info.get("thumbnail", "")).startswith("https://") else "",
        "site": info.get("extractor_key") or "", "qualities": qualities, "audio": audio, "subs": subs[:30],
        "has_video": bool(qualities) or any(has_v(f) for f in formats), "has_audio": any(has_a(f) for f in formats),
    }


# ---------- pastas ----------

def library(lib):
    if lib == "videos":
        return VIDEOS
    if lib == "music" and MUSIC_ENABLED:
        return MUSIC
    raise Falha("Biblioteca inválida (a pasta de músicas não está configurada).")


def list_folders(lib, depth=2, cap=400):
    root = library(lib)
    out = [""]

    def walk(p, rel, d):
        if d > depth or len(out) >= cap:
            return
        try:
            kids = sorted((c for c in p.iterdir() if c.is_dir() and not c.name.startswith(".")), key=lambda c: c.name.lower())
        except OSError:
            return
        for c in kids:
            r = f"{rel}/{c.name}" if rel else c.name
            out.append(r)
            walk(c, r, d + 1)
    walk(root, "", 1)
    return out


def resolve_dest(lib, rel, create=True):
    """Pasta de destino dentro da biblioteca; nunca sai dela."""
    root = library(lib).resolve()
    parts = [p for p in (rel or "").replace("\\", "/").split("/") if p]
    for p in parts:
        if p in (".", "..") or FOLDER_BAD.search(p) or len(p) > 100 or p.startswith(".") or p != p.strip():
            raise Falha(f"Nome de pasta inválido: “{p}”. Evite / \\ : * ? \" < > | e começar com ponto.")
    dest = root.joinpath(*parts).resolve()
    if dest != root and root not in dest.parents:
        raise Falha("Pasta fora da biblioteca.")
    if create:
        try:
            dest.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            raise Falha(f"Não consegui criar a pasta (sem permissão de gravação?): {e.strerror or e}")
        if not os.access(dest, os.W_OK):
            raise Falha("Sem permissão para gravar nessa pasta.")
    return dest


def resolve_file(lib, rel, filename):
    """Resolve um arquivo já baixado dentro da biblioteca, sem sair dela."""
    if not filename:
        raise Falha("Arquivo não informado.")
    dest = resolve_dest(lib, rel, create=False)
    target = (dest / filename).resolve()
    if dest != target.parent and dest not in target.parents:
        raise Falha("Caminho de arquivo inválido.")
    if not target.is_file():
        raise Falha("Arquivo não encontrado no disco.")
    return target


# ---------- baixar ----------

def format_spec(kind, height, lang):
    """Devolve (format, format_sort). Ordem de preferência: idioma, altura, H.264, AAC."""
    if lang and not LANG_RE.match(lang):
        raise Falha("Idioma de áudio inválido.")
    if kind == "audio":
        fmt = f"ba[language={lang}]" if lang else "ba/b"
        return fmt, ["lang", "acodec:aac", "abr"]
    sort = ["lang"]
    if height:
        sort.append(f"res:{int(height)}")
    else:
        sort.append("res:1080")
    sort += ["vcodec:h264", "acodec:aac", "ext:mp4:m4a"]
    fmt = f"bv*+ba[language={lang}]/b" if lang else "bv*+ba/b"
    return fmt, sort


_PART = re.compile(r"(\.part|\.ytdl|\.temp\.|\.f\d+)")


def _cleanup(dest, base):
    for f in dest.glob(glob_escape(base) + "*"):
        if f.is_file() and _PART.search(f.name):
            try:
                f.unlink()
            except OSError:
                pass


def glob_escape(s):
    return re.sub(r"([\[\]*?])", r"[\1]", s)


def _free_ok(dest, info):
    free = shutil.disk_usage(dest).free
    need = 0
    for f in (info.get("requested_formats") or [info]):
        need += f.get("filesize") or f.get("filesize_approx") or 0
    if free < MIN_FREE or (need and free < need * 1.15):
        raise Falha("Sem espaço suficiente no disco de destino.")


def download(url, *, kind, height, lang, subs, lib, rel, on_progress, on_stage, should_cancel):
    """Baixa e devolve o nome do arquivo final (relativo à pasta de destino)."""
    url = clean_url(url)
    dest = resolve_dest(lib, rel)
    fmt, sort = format_spec(kind, height, lang)
    subs = [s for s in (subs or []) if LANG_RE.match(s)][:10]

    opts = {**_base_opts(), "format": fmt, "format_sort": sort}
    if kind == "video":
        opts["merge_output_format"] = "mp4"
    else:
        opts["postprocessors"] = [
            {"key": "FFmpegExtractAudio", "preferredcodec": "m4a", "preferredquality": "192"},
            {"key": "FFmpegMetadata", "add_metadata": True},
        ]
    if subs and kind == "video":
        opts.update(writesubtitles=True, writeautomaticsub=any(s.endswith("-orig") for s in subs),
                    subtitleslangs=subs, subtitlesformat="srt/vtt/best")
        opts["postprocessors"] = [{"key": "FFmpegSubtitlesConvertor", "format": "srt", "when": "before_dl"}]

    seen = []
    state = {"total": 2 if kind == "video" else 1}

    def hook(d):
        if should_cancel():
            raise DownloadCancelled("cancelado")
        if d["status"] == "downloading":
            fid = (d.get("info_dict") or {}).get("format_id", "")
            if fid not in seen:
                seen.append(fid)
            tot = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            frac = (d.get("downloaded_bytes", 0) / tot) if tot else 0.0
            n = max(state["total"], len(seen))
            on_progress(min(0.99, ((len(seen) - 1) + frac) / n), d.get("speed"), d.get("eta"))
        elif d["status"] == "finished":
            on_stage("processando")

    def pp_hook(d):
        if should_cancel():
            raise DownloadCancelled("cancelado")
        if d["status"] == "started":
            on_stage("processando")

    opts["progress_hooks"] = [hook]
    opts["postprocessor_hooks"] = [pp_hook]

    base = ""
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
            if not info or info.get("_type") in ("playlist", "multi_video"):
                raise Falha("Isso é uma lista de reprodução ou canal. Cole o link de um vídeo específico.")
            if info.get("is_live"):
                raise Falha("Transmissões ao vivo não são suportadas.")
            state["total"] = len(info.get("requested_formats") or [info]) if kind == "video" else 1
            _free_ok(dest, info)
            title = sanitize_filename(info.get("title") or info.get("id") or "video", restricted=False).strip(". ")
            base = (title or str(info.get("id") or "video"))[:150].strip()
            ext = ".mp4" if kind == "video" else ".m4a"
            if (dest / (base + ext)).exists():
                base = f"{base} [{info.get('id')}]"[:180]
                if (dest / (base + ext)).exists():
                    raise Falha("Esse vídeo já está nessa pasta.")
            ydl.params["outtmpl"] = {"default": str(dest / (base + ".%(ext)s"))}
            if should_cancel():
                raise DownloadCancelled("cancelado")
            done = ydl.process_ie_result(info, download=True)
        files = (done or {}).get("requested_downloads") or []
        path = Path(files[0]["filepath"]) if files and files[0].get("filepath") else dest / (base + ext)
        if not path.exists():
            raise Falha("O download terminou, mas o arquivo final não apareceu.")
        return str(path.relative_to(library(lib).resolve())) if library(lib).resolve() in path.resolve().parents else path.name
    except DownloadCancelled:
        if base:
            _cleanup(dest, base)
        raise
    except Falha:
        if base:
            _cleanup(dest, base)
        raise
    except DownloadError as e:
        if base:
            _cleanup(dest, base)
        if isinstance(getattr(e, "exc_info", [None, None])[1], DownloadCancelled):
            raise DownloadCancelled("cancelado")
        raise Falha(friendly(e))

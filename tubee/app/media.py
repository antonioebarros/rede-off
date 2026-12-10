"""ffprobe/ffmpeg: decide como tocar cada vídeo, faz remux de MKV e miniaturas.

Modos:
  - direto:  MP4/M4V/WEBM tocam do arquivo original
  - remux:   MKV com H.264 vira MP4 em cache (-c copy, quase sem CPU)
  - não suportado: outros codecs (transcodificação fica para uma fase futura)
"""
from __future__ import annotations

import json
import math
import subprocess
import threading
from functools import lru_cache
from pathlib import Path

from . import config, db
from .scanner import Category, Video

_lock = threading.Lock()
_preparing: set[str] = set()
_failed: set[str] = set()
# Miniaturas: no máximo 2 ffmpeg ao mesmo tempo, e quem falhou não é tentado de novo
# enquanto o arquivo não mudar (id -> data de modificação do vídeo na falha).
_thumb_slots = threading.Semaphore(2)
_thumb_failed: dict[str, float] = {}
_thumb_locks: dict[str, threading.Lock] = {}  # uma trava por vídeo: pedidos repetidos esperam o primeiro


def _thumb_lock(video_id: str) -> threading.Lock:
    with _lock:
        return _thumb_locks.setdefault(video_id, threading.Lock())


def probe(path: Path) -> dict | None:
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-print_format", "json",
             "-show_streams", "-show_format", str(path)],
            capture_output=True, text=True, timeout=60, check=True,
        ).stdout
        return json.loads(out)
    except (subprocess.SubprocessError, OSError, json.JSONDecodeError):
        return None


def _codec(info: dict, kind: str) -> str | None:
    for stream in info.get("streams", []):
        if stream.get("codec_type") == kind:
            return stream.get("codec_name")
    return None


def cache_path(video: Video) -> Path | None:
    if video.private:
        return None
    return config.CACHE_DIR / f"{video.id}.mp4"


def _cache_fresh(video: Video) -> bool:
    cached = cache_path(video)
    return cached is not None and cached.exists() and cached.stat().st_mtime >= video.path.stat().st_mtime


def playable_path(video: Video) -> Path | None:
    """Arquivo que o navegador consegue tocar agora, ou None."""
    ext = video.path.suffix.lower()
    if ext in config.DIRECT_EXTS:
        return video.path
    if ext in config.REMUX_EXTS and _cache_fresh(video):
        return cache_path(video)
    return None


def status(video: Video) -> str:
    """ready | preparing | unsupported | idle (precisa preparar)."""
    if playable_path(video):
        return "ready"
    if video.private:
        return "unsupported"
    with _lock:
        if video.id in _preparing:
            return "preparing"
        if video.id in _failed:
            return "unsupported"
    return "idle"


def _prepare(video: Video) -> None:
    try:
        info = probe(video.path)
        if not info or _codec(info, "video") != "h264":
            raise RuntimeError("codec de vídeo não suportado para remux")
        config.CACHE_DIR.mkdir(parents=True, exist_ok=True)
        out = cache_path(video)
        if out is None:
            return
        tmp = out.parent / (out.name + ".part")
        cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(video.path),
               "-map", "0:v:0", "-map", "0:a:0?", "-c:v", "copy"]
        # Áudio AAC é copiado; AC3/DTS/etc. viram AAC (barato)
        cmd += ["-c:a", "copy"] if _codec(info, "audio") == "aac" else ["-c:a", "aac", "-b:a", "192k"]
        cmd += ["-sn", "-movflags", "+faststart", "-f", "mp4", str(tmp)]
        subprocess.run(cmd, check=True, timeout=60 * 60)
        tmp.replace(out)
    except Exception:
        with _lock:
            _failed.add(video.id)
    finally:
        with _lock:
            _preparing.discard(video.id)


def start_prepare(video: Video) -> None:
    with _lock:
        if video.id in _preparing or video.id in _failed:
            return
        _preparing.add(video.id)
    threading.Thread(target=_prepare, args=(video,), daemon=True).start()


def _thumbnail_jpeg(path: Path) -> bytes | None:
    for seek in ("10", "1", "0"):
        try:
            result = subprocess.run(
                ["ffmpeg", "-nostdin", "-v", "error", "-ss", seek, "-i", str(path),
                 "-frames:v", "1", "-vf", "scale=480:480:force_original_aspect_ratio=decrease",
                 "-q:v", "4", "-f", "image2pipe", "-c:v", "mjpeg", "pipe:1"],
                capture_output=True, timeout=10, check=True,
            )
        except (subprocess.SubprocessError, OSError):
            continue
        if result.stdout:
            return result.stdout
    return None


@lru_cache(maxsize=64)
def _private_thumbnail(path: Path, mtime_ns: int, size: int) -> bytes | None:
    with _thumb_slots:
        return _thumbnail_jpeg(path)


def private_thumbnail(video: Video) -> bytes | None:
    try:
        source = video.path.stat()
    except OSError:
        return None
    with _thumb_lock(video.id):
        return _private_thumbnail(video.path, source.st_mtime_ns, source.st_size)


def thumbnail(video: Video) -> Path | None:
    if video.private:
        return None
    out = config.CACHE_DIR / "thumbs" / f"{video.id}.jpg"
    try:
        src_mtime = video.path.stat().st_mtime
    except OSError:
        return None

    def fresh() -> bool:
        return out.exists() and out.stat().st_mtime >= src_mtime

    if fresh():
        return out
    if _thumb_failed.get(video.id) == src_mtime:
        return None
    with _thumb_lock(video.id), _thumb_slots:
        if fresh():  # outra requisição acabou de gerar enquanto esperávamos a vez
            return out
        if _thumb_failed.get(video.id) == src_mtime:
            return None
        jpeg = _thumbnail_jpeg(video.path)
        if jpeg is None:
            _thumb_failed[video.id] = src_mtime
            return None
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_name(f"{video.id}.part.jpg")
        try:
            tmp.write_bytes(jpeg)
            tmp.replace(out)
        finally:
            tmp.unlink(missing_ok=True)
        return out


# --- MediaInfo detalhado (ffprobe com cache em SQLite) ---------------------

_VIDEO_CODEC_LABELS = {
    "h264": "AVC",
    "hevc": "HEVC",
    "h265": "HEVC",
    "av1": "AV1",
    "vp9": "VP9",
    "vp8": "VP8",
    "mpeg4": "MPEG-4",
    "mpeg2video": "MPEG-2",
    "msmpeg4v3": "MPEG-4",
    "wmv3": "WMV",
    "vc1": "VC-1",
}

_AUDIO_CODEC_LABELS = {
    "aac": "AAC",
    "flac": "FLAC",
    "opus": "Opus",
    "ac3": "AC3",
    "eac3": "E-AC3",
    "dts": "DTS",
    "truehd": "TrueHD",
    "mp3": "MP3",
    "vorbis": "Vorbis",
    "pcm_s16le": "PCM",
    "pcm_s24le": "PCM 24-bit",
    "alac": "ALAC",
}

_LANG_MAP = {
    "por": ("pt", "Português"),
    "pt": ("pt", "Português"),
    "pt-br": ("pt", "Português"),
    "pt-pt": ("pt", "Português"),
    "pob": ("pt", "Português"),
    "eng": ("en", "Inglês"),
    "en": ("en", "Inglês"),
    "jpn": ("ja", "Japonês"),
    "ja": ("ja", "Japonês"),
    "spa": ("es", "Espanhol"),
    "es": ("es", "Espanhol"),
    "fre": ("fr", "Francês"),
    "fra": ("fr", "Francês"),
    "fr": ("fr", "Francês"),
    "ger": ("de", "Alemão"),
    "deu": ("de", "Alemão"),
    "de": ("de", "Alemão"),
    "ita": ("it", "Italiano"),
    "it": ("it", "Italiano"),
    "kor": ("ko", "Coreano"),
    "ko": ("ko", "Coreano"),
    "chi": ("zh", "Chinês"),
    "zho": ("zh", "Chinês"),
    "zh": ("zh", "Chinês"),
    "rus": ("ru", "Russo"),
    "ru": ("ru", "Russo"),
    "und": ("", "Indefinido"),
}

_probe_locks: dict[str, threading.Lock] = {}


def _probe_lock(video_id: str) -> threading.Lock:
    with _lock:
        return _probe_locks.setdefault(video_id, threading.Lock())


def _lang_info(raw: str | None) -> tuple[str, str]:
    code = (raw or "").strip().lower().replace("_", "-")
    if not code:
        return "", "Indefinido"
    if code in _LANG_MAP:
        return _LANG_MAP[code]
    short = code.split("-")[0]
    if short in _LANG_MAP:
        return _LANG_MAP[short]
    return code, code.upper()


def _resolution_tag(width: int, height: int) -> str:
    if width >= 3800 or height >= 2100:
        return "4K"
    if width >= 2500 or height >= 1400:
        return "1440p"
    if width >= 1800 or height >= 1000:
        return "1080p"
    if width >= 1200 or height >= 700:
        return "720p"
    if height >= 540:
        return "576p"
    if height >= 460:
        return "480p"
    if height > 0:
        return f"{height}p"
    return ""


def _aspect_ratio(width: int, height: int, dar: str | None) -> str:
    if dar and ":" in dar and dar != "0:1":
        return dar
    if width > 0 and height > 0:
        g = math.gcd(width, height)
        rw, rh = width // g, height // g
        if rw <= 32 and rh <= 32:
            return f"{rw}:{rh}"
        ratio = width / height
        for label, target in (("16:9", 16 / 9), ("4:3", 4 / 3), ("21:9", 21 / 9), ("16:10", 16 / 10)):
            if abs(ratio - target) < 0.04:
                return label
        return f"{ratio:.2f}:1"
    return ""


def _parse_fps(stream: dict) -> str:
    for key in ("avg_frame_rate", "r_frame_rate"):
        raw = str(stream.get(key) or "")
        if "/" in raw:
            num, den = raw.split("/", 1)
            try:
                n, d = float(num), float(den)
                if d > 0 and n > 0:
                    val = n / d
                    if 1.0 <= val <= 240.0:
                        if abs(val - round(val)) < 0.01:
                            return str(int(round(val)))
                        return f"{val:.3f}".rstrip("0").rstrip(".")
            except ValueError:
                pass
    return ""


def _bit_depth(stream: dict) -> int | None:
    raw = stream.get("bits_per_raw_sample")
    if raw:
        try:
            b = int(raw)
            if b in (8, 10, 12, 16):
                return b
        except (TypeError, ValueError):
            pass
    pix = str(stream.get("pix_fmt") or "").lower()
    if "12" in pix:
        return 12
    if "10" in pix:
        return 10
    if pix:
        return 8
    return None


def _channels_label(channels: int, layout: str) -> str:
    low = (layout or "").lower()
    if "7.1" in low or channels == 8:
        return "7.1"
    if "5.1" in low or channels == 6:
        return "5.1"
    if "2.1" in low:
        return "2.1"
    if channels == 2 or "stereo" in low:
        return "2.0"
    if channels == 1 or "mono" in low:
        return "1.0"
    return f"{channels}ch" if channels > 0 else ""


def _bitrate_kbps(obj: dict, fallback: dict | None = None) -> int | None:
    for src in (obj, fallback or {}):
        raw = src.get("bit_rate")
        if not raw and isinstance(src.get("tags"), dict):
            raw = src["tags"].get("BPS") or src["tags"].get("BPS-eng")
        if raw:
            try:
                val = int(float(raw) / 1000)
                if val > 0:
                    return val
            except (TypeError, ValueError):
                pass
    return None


def _format_profile(stream: dict) -> str:
    profile = str(stream.get("profile") or "").strip()
    level = stream.get("level")
    if profile and isinstance(level, int) and level > 0:
        lvl = f"L{level / 10:.1f}".rstrip("0").rstrip(".")
        return f"{profile}@{lvl}"
    return profile


def _parse_probe(video: Video, raw: dict) -> dict:
    fmt = raw.get("format") or {}
    streams = raw.get("streams") or []
    try:
        duration = float(fmt.get("duration") or 0.0)
    except (TypeError, ValueError):
        duration = 0.0

    video_info = None
    audio_tracks: list[dict] = []
    sub_tracks: list[dict] = []

    for st in streams:
        ctype = st.get("codec_type")
        codec = str(st.get("codec_name") or "").lower()
        tags = {str(k).lower(): str(v) for k, v in (st.get("tags") or {}).items()}
        disp = st.get("disposition") or {}

        if ctype == "video" and video_info is None and not disp.get("attached_pic"):
            w = int(st.get("width") or 0)
            h = int(st.get("height") or 0)
            video_info = {
                "codec": codec,
                "codec_label": _VIDEO_CODEC_LABELS.get(codec, codec.upper() or "Vídeo"),
                "profile": _format_profile(st),
                "width": w,
                "height": h,
                "resolution_tag": _resolution_tag(w, h),
                "aspect_ratio": _aspect_ratio(w, h, st.get("display_aspect_ratio")),
                "fps": _parse_fps(st),
                "bit_depth": _bit_depth(st),
                "bitrate_kbps": _bitrate_kbps(st, fmt),
            }
        elif ctype == "audio":
            lcode, llabel = _lang_info(tags.get("language"))
            channels = int(st.get("channels") or 0)
            audio_tracks.append({
                "codec": codec,
                "codec_label": _AUDIO_CODEC_LABELS.get(codec, codec.upper() or "Áudio"),
                "profile": str(st.get("profile") or "").strip(),
                "channels": channels,
                "channels_label": _channels_label(channels, str(st.get("channel_layout") or "")),
                "lang": lcode,
                "lang_label": llabel,
                "title": tags.get("title", "").strip(),
                "bitrate_kbps": _bitrate_kbps(st),
                "default": bool(disp.get("default")),
            })
        elif ctype == "subtitle":
            lcode, llabel = _lang_info(tags.get("language"))
            sub_tracks.append({
                "codec": codec,
                "lang": lcode,
                "lang_label": llabel,
                "title": tags.get("title", "").strip(),
                "default": bool(disp.get("default")),
                "forced": bool(disp.get("forced")),
                "external": False,
            })

    return {
        "duration": duration,
        "container": video.ext or video.path.suffix.lstrip(".").upper(),
        "size_bytes": video.size_bytes,
        "video": video_info,
        "audio": audio_tracks,
        "subtitles": sub_tracks,
    }


def extract_mediainfo(video: Video) -> dict | None:
    try:
        mtime = video.path.stat().st_mtime
    except OSError:
        return None

    cached = db.get_mediainfo(video.id, mtime)
    if cached is not None:
        return cached

    with _probe_lock(video.id):
        cached = db.get_mediainfo(video.id, mtime)
        if cached is not None:
            return cached
        raw = probe(video.path)
        if not raw:
            return None
        parsed = _parse_probe(video, raw)
        vinfo = parsed.get("video") or {}
        db.save_mediainfo(
            video.id,
            mtime,
            parsed.get("duration") or 0.0,
            int(vinfo.get("width") or 0),
            int(vinfo.get("height") or 0),
            str(vinfo.get("resolution_tag") or ""),
            parsed,
        )
        return parsed


_bg_probing_cats: set[str] = set()


def _bg_probe_videos(cat_id: str, videos: list[Video]) -> None:
    try:
        for v in videos:
            extract_mediainfo(v)
    finally:
        with _lock:
            _bg_probing_cats.discard(cat_id)


def folder_mediainfo_summary(cat: Category, max_probe: int = 0) -> dict:
    """Retorna MediaInfo técnico da pasta (vídeo de referência + cache dos vídeos; restantes em background)."""
    ref_video = cat.first_video()
    ref_info = extract_mediainfo(ref_video) if ref_video else None

    videos_brief: dict[str, dict] = {}
    missing: list[Video] = []
    probed = 0
    total_duration = 0.0
    durations_count = 0

    for v in cat.videos:
        try:
            mtime = v.path.stat().st_mtime
        except OSError:
            continue
        info = db.get_mediainfo(v.id, mtime)
        if info is None and probed < max_probe:
            info = extract_mediainfo(v)
            probed += 1
        if info:
            dur = float(info.get("duration") or 0.0)
            vinfo = info.get("video") or {}
            videos_brief[v.id] = {
                "duration": dur,
                "resolution_tag": str(vinfo.get("resolution_tag") or ""),
            }
            if dur > 0:
                total_duration += dur
                durations_count += 1
        else:
            missing.append(v)

    if missing:
        with _lock:
            if cat.id not in _bg_probing_cats:
                _bg_probing_cats.add(cat.id)
                threading.Thread(target=_bg_probe_videos, args=(cat.id, missing), daemon=True).start()

    # Combina legendas embutidas do vídeo de referência + externas na pasta
    subtitles_out = list((ref_info or {}).get("subtitles") or [])
    if ref_video and ref_video.subtitles:
        for s in ref_video.subtitles:
            lcode, llabel = _lang_info(s.lang)
            subtitles_out.append({
                "codec": s.path.suffix.lstrip(".").lower(),
                "lang": lcode,
                "lang_label": s.label if s.label and s.label != "Legenda" else llabel,
                "title": "",
                "default": False,
                "forced": "forced" in s.label.lower(),
                "external": True,
            })

    avg_duration = (total_duration / durations_count) if durations_count > 0 else float((ref_info or {}).get("duration") or 0.0)
    return {
        "has_info": ref_info is not None,
        "container": (ref_info or {}).get("container") or (ref_video.ext if ref_video else ""),
        "total_size_bytes": cat.total_size_bytes,
        "video_count": cat.total(),
        "avg_duration": avg_duration,
        "total_duration": total_duration if durations_count == len(cat.videos) and durations_count > 0 else 0.0,
        "video": (ref_info or {}).get("video"),
        "audio": (ref_info or {}).get("audio") or [],
        "subtitles": subtitles_out,
        "videos_brief": videos_brief,
    }


# --- Arte das categorias (capa grid e fundo banner) ------------------------

ART_KINDS = {"grid", "banner"}
MAX_ART_BYTES = 12 * 1024 * 1024  # 12 MB
_ART_MEDIA_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


def detect_image_ext(data: bytes) -> str | None:
    if len(data) < 12 or len(data) > MAX_ART_BYTES:
        return None
    if data[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return None


def art_override_path(cat_id: str, kind: str) -> Path | None:
    if kind not in ART_KINDS:
        return None
    folder = config.ART_DIR / cat_id
    if not folder.is_dir():
        return None
    for ext in (".jpg", ".jpeg", ".png", ".webp"):
        cand = folder / f"{kind}{ext}"
        if cand.is_file():
            return cand
    return None


def resolve_art_path(cat: Category, kind: str) -> Path | None:
    if kind not in ART_KINDS:
        return None
    override = art_override_path(cat.id, kind)
    if override is not None:
        return override
    return cat.grid_path if kind == "grid" else cat.banner_path


def art_media_type(path: Path) -> str:
    return _ART_MEDIA_TYPES.get(path.suffix.lower(), "application/octet-stream")


def save_art_override(cat_id: str, kind: str, data: bytes) -> Path:
    if kind not in ART_KINDS:
        raise ValueError("Tipo de arte inválido")
    ext = detect_image_ext(data)
    if ext is None:
        raise ValueError("Imagem inválida (aceito: JPG, PNG ou WebP até 12 MB)")
    folder = config.ART_DIR / cat_id
    folder.mkdir(parents=True, exist_ok=True)
    for old_ext in (".jpg", ".jpeg", ".png", ".webp"):
        old = folder / f"{kind}{old_ext}"
        if old.is_file():
            old.unlink(missing_ok=True)
    target = folder / f"{kind}{ext}"
    tmp = folder / f"{kind}.part{ext}"
    tmp.write_bytes(data)
    tmp.replace(target)
    return target


def delete_art_override(cat_id: str, kind: str) -> bool:
    if kind not in ART_KINDS:
        return False
    removed = False
    folder = config.ART_DIR / cat_id
    if folder.is_dir():
        for ext in (".jpg", ".jpeg", ".png", ".webp"):
            p = folder / f"{kind}{ext}"
            if p.is_file():
                p.unlink(missing_ok=True)
                removed = True
    return removed

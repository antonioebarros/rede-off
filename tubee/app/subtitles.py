"""Legendas ao lado do vídeo (.srt / .vtt): detecção, rótulo e conversão para WebVTT.

Nomes aceitos (o início tem de ser igual ao nome do vídeo):
    aula 1.mp4  ->  aula 1.srt            (sem idioma)
                    aula 1.pt.srt         (Português)
                    aula 1.pt-BR.srt      (Português do Brasil)
                    aula 1.en.forced.srt  (English forced)
"""
import re
from pathlib import Path

SUB_EXTS = {".srt", ".vtt"}

# "pt", "pt-BR", "en.forced"... (um número como "aula 1.5.srt" NÃO conta como idioma)
_LANG_TAG = re.compile(r"[a-zA-Z]{2,3}(?:[-_][a-zA-Z0-9]{2,8})*(?:\.[a-zA-Z]+)*")

_ALIASES = {"por": "pt", "eng": "en", "spa": "es", "fre": "fr", "fra": "fr",
            "ger": "de", "deu": "de", "ita": "it", "jpn": "ja", "kor": "ko",
            "chi": "zh", "zho": "zh", "rus": "ru"}
_NAMES = {"pt": "Português", "pt-br": "Português (Brasil)", "pt-pt": "Português (Portugal)",
          "en": "English", "es": "Español", "fr": "Français", "de": "Deutsch",
          "it": "Italiano", "ja": "日本語", "ko": "한국어", "zh": "中文", "ru": "Русский"}


def tag_for(video_stem: str, sub_stem: str) -> str | None:
    """Parte do nome que identifica o idioma ('' se não houver), ou None se a
    legenda não pertence a este vídeo."""
    v, s = video_stem.lower(), sub_stem.lower()
    if s == v:
        return ""
    if s.startswith(v + "."):
        tag = sub_stem[len(video_stem) + 1:]
        if _LANG_TAG.fullmatch(tag):
            return tag
    return None


def describe(tag: str) -> tuple[str, str]:
    """(código para o atributo srclang, rótulo para o menu)."""
    if not tag:
        return "", "Legenda"
    base, *extras = tag.split(".")
    code = base.replace("_", "-").lower()
    code = _ALIASES.get(code, code)
    label = _NAMES.get(code, base.upper())
    if extras:
        label += f" ({' '.join(extras)})"
    return code, label


# --- conversão SRT -> WebVTT (os navegadores só entendem VTT) ----------------
_TIMESTAMP = re.compile(r"(\d{1,2}):(\d{2}):(\d{2}),(\d{3})")
_ASS_TAGS = re.compile(r"\{\\[^}]*\}")  # {\an8} e afins, comuns em .srt baixados


def _read_text(path: Path) -> str:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "cp1252"):  # .srt antigos costumam ser cp1252
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace")


def to_vtt(path: Path) -> str:
    text = _read_text(path).replace("\r\n", "\n").replace("\r", "\n")
    if path.suffix.lower() == ".vtt":
        return text if text.lstrip().startswith("WEBVTT") else "WEBVTT\n\n" + text

    lines = []
    for line in text.split("\n"):
        if "-->" in line:
            line = _TIMESTAMP.sub(lambda m: f"{int(m[1]):02d}:{m[2]}:{m[3]}.{m[4]}", line)
        else:
            line = _ASS_TAGS.sub("", line)
        lines.append(line)
    return "WEBVTT\n\n" + "\n".join(lines)

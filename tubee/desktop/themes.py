"""Recursos do Tubee desktop."""
from __future__ import annotations

from PySide6.QtGui import QColor
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[2] / "desktop"))
from fosforo import KEY, Appearance, COLORS, FloatingFrame, GlassPanel, load_appearance, save_appearance, stylesheet


def player_glow(accent, light):
    tint = QColor(accent)
    red, green, blue, _ = tint.getRgb()
    alpha = round(255 * .38 * light / 50 * .26)
    base = QColor("#1c1d20")
    center = QColor(*(round(a + (b - a) * alpha / 255)
                      for a, b in zip(base.getRgb()[:3], (red, green, blue))))
    return f"""QWidget#playerControls {{
        background:qradialgradient(cx:0.18, cy:0, radius:0.68, fx:0.18, fy:0,
            stop:0 {center.name()}, stop:1 #1c1d20);
    }}"""


def fmt_size(num_bytes: int) -> str:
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


def fmt_duration_long(seconds: float) -> str:
    total = int(round(seconds or 0))
    if total <= 0:
        return ""
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h}h {m:02d}min" if m else f"{h}h"
    if m > 0:
        return f"{m} min {s:02d} s" if s and m < 60 else f"{m} min"
    return f"{s} s"


def fmt_duration_short(seconds: float) -> str:
    total = int(round(seconds or 0))
    if total <= 0:
        return ""
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


MEDIA_TYPE_LABELS = {
    "anime": "Anime",
    "serie": "Série",
    "filme": "Filme",
    "curso": "Curso",
    "outro": "Coleção",
}

STATUS_LABELS = {
    "assistindo": "Assistindo",
    "concluido": "Concluído",
    "na_fila": "Na fila",
    "pausado": "Pausado",
}

LANG_FLAGS = {
    "pt": "🇧🇷",
    "en": "🇺🇸",
    "ja": "🇯🇵",
    "es": "🇪🇸",
    "fr": "🇫🇷",
    "de": "🇩🇪",
    "it": "🇮🇹",
    "ko": "🇰🇷",
    "zh": "🇨🇳",
    "ru": "🇷🇺",
}

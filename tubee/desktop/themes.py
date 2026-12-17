"""Recursos do Tubee desktop."""
from __future__ import annotations

from PySide6.QtGui import QColor
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[2] / "desktop"))
from fosforo import KEY, Appearance, COLORS, FloatingFrame, GlassPanel, load_appearance, save_appearance, stylesheet as shared_stylesheet


def stylesheet(accent):
    return shared_stylesheet(accent, """
    QPushButton {
        background: #2b2c30; border: 1px solid transparent;
        border-radius: 17px; padding: 8px 12px; color: #e5e5e7;
    }
    QPushButton:hover { background: #3b3c41; border-color: transparent; color: white; }
    QPushButton:pressed { background: #45464c; padding: 8px 12px; }
    QPushButton#viewToggle[active="true"] {
        color: @accent; background: #393a3e; border-color: transparent;
    }
    QPushButton#btnGold, QPushButton#primario, QPushButton#btnPlay {
        background: @accent; color: #111315; border: 1px solid transparent;
    }
    QPushButton#btnGold:pressed, QPushButton#primario:pressed, QPushButton#btnPlay:pressed {
        background: @accent; padding: 8px 12px;
    }
    QPushButton:disabled { background: #242529; color: #929398; }
    QPushButton:focus, QPushButton#viewToggle:focus { border: 1px solid @accent; }
    QPushButton#btnGold:focus, QPushButton#primario:focus, QPushButton#btnPlay:focus {
        border: 1px solid #111315;
    }
    QPushButton#windowControl:hover { border-color: transparent; }
    """)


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
        border: none;
    }}
    #playerControls QPushButton {{
        background: transparent; border: 1px solid transparent; border-radius: 16px;
        padding: 0; color: #c9cbcd; font-size: 14px; font-weight: 500;
    }}
    #playerControls QPushButton:hover {{ background: #37393e; }}
    #playerControls QPushButton:pressed {{ background: #484b50; padding: 0; }}
    #playerControls QPushButton:focus {{ border-color: {accent}; }}
    #playerControls QPushButton#primaryPlayback {{
        background: {accent}; border-radius: 19px;
    }}
    #playerControls QPushButton#primaryPlayback:hover {{ background: {tint.lighter(115).name()}; }}
    #playerControls QPushButton::menu-indicator {{ image: none; width: 0; }}
    #playerControls QLabel {{ font-size: 14px; color: #c3c4c7; }}
    #playerControls QSlider::groove:horizontal {{
        background: #56585c; height: 6px; border: none; border-radius: 3px;
    }}
    #playerControls QSlider::sub-page:horizontal {{
        background: {accent}; margin: 0; border-radius: 3px;
    }}
    #playerControls QSlider::handle:horizontal {{
        background: {accent}; width: 16px; margin: -5px 0; border: none; border-radius: 8px;
    }}
    #playerControls QSlider::handle:horizontal:hover {{ background: {tint.lighter(115).name()}; }}
    QMenu {{ background: #242529; padding: 6px; border: 1px solid #44464a; }}
    QMenu::item {{ padding: 7px 24px; }}
    QMenu::item:selected {{ background: #414349; }}
    """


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

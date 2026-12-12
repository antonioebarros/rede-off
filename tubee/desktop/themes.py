"""Temas e tokens visuais do Tubee Player."""
from __future__ import annotations

from pathlib import Path

THEME_TOKENS: dict[str, dict[str, str]] = {
    "tubee": {
        "bg": "#0f1218",
        "surface": "#161b24",
        "surface_alt": "#1c222e",
        "border": "#242c3a",
        "text": "#eaedf3",
        "muted": "#8e97a8",
        "accent": "#e0b33a",
        "accent_hover": "#f2ca5b",
        "accent_text": "#171205",
        "hero_bg": "#141923",
        "hero_border": "#2a3345",
        "hero_overlay_top": "rgba(15, 18, 24, 210)",
        "hero_overlay_left": "rgba(15, 18, 24, 242)",
        "hero_overlay_right": "rgba(15, 18, 24, 150)",
        "hero_overlay_bottom": "rgba(15, 18, 24, 250)",
        "pill_bg": "rgba(255, 255, 255, 18)",
        "pill_border": "rgba(255, 255, 255, 34)",
        "success": "#3ecf8e",
        "info": "#5fa8ff",
        "is_light": "0",
    },
    "mpc": {
        "bg": "#1f232b",
        "surface": "#262b35",
        "surface_alt": "#2f3542",
        "border": "#42495a",
        "text": "#dfe3eb",
        "muted": "#98a0b0",
        "accent": "#56d28b",
        "accent_hover": "#74e4a3",
        "accent_text": "#07190e",
        "hero_bg": "#232832",
        "hero_border": "#4a5366",
        "hero_overlay_top": "rgba(26, 30, 38, 215)",
        "hero_overlay_left": "rgba(26, 30, 38, 242)",
        "hero_overlay_right": "rgba(26, 30, 38, 165)",
        "hero_overlay_bottom": "rgba(26, 30, 38, 248)",
        "pill_bg": "rgba(86, 210, 139, 24)",
        "pill_border": "rgba(86, 210, 139, 64)",
        "success": "#56d28b",
        "info": "#7ab8ff",
        "is_light": "0",
    },
    "yt2007": {
        "bg": "#f1f1f1",
        "surface": "#ffffff",
        "surface_alt": "#f7f7f7",
        "border": "#d4d4d4",
        "text": "#1f1f1f",
        "muted": "#606060",
        "accent": "#e62117",
        "accent_hover": "#ff2e24",
        "accent_text": "#ffffff",
        "hero_bg": "#1c2028",
        "hero_border": "#cccccc",
        "hero_overlay_top": "rgba(22, 24, 30, 210)",
        "hero_overlay_left": "rgba(22, 24, 30, 238)",
        "hero_overlay_right": "rgba(22, 24, 30, 155)",
        "hero_overlay_bottom": "rgba(22, 24, 30, 246)",
        "pill_bg": "rgba(255, 255, 255, 24)",
        "pill_border": "rgba(255, 255, 255, 42)",
        "success": "#2ea043",
        "info": "#167ac6",
        "is_light": "1",
    },
    "winamp": {
        "bg": "#202433",
        "surface": "#0b0d14",
        "surface_alt": "#141928",
        "border": "#424864",
        "text": "#dfe3ee",
        "muted": "#9aa3be",
        "accent": "#e8c448",
        "accent_hover": "#f5d86e",
        "accent_text": "#101218",
        "hero_bg": "#0b0d14",
        "hero_border": "#4c5372",
        "hero_overlay_top": "rgba(11, 13, 20, 220)",
        "hero_overlay_left": "rgba(11, 13, 20, 245)",
        "hero_overlay_right": "rgba(11, 13, 20, 170)",
        "hero_overlay_bottom": "rgba(11, 13, 20, 250)",
        "pill_bg": "rgba(0, 232, 0, 22)",
        "pill_border": "rgba(0, 232, 0, 68)",
        "success": "#00e800",
        "info": "#e8c448",
        "is_light": "0",
    },
    "grafite": {
        "bg": "#1a1c1d",
        "surface": "#242627",
        "surface_alt": "#303538",
        "border": "#45484a",
        "text": "#e1e3e3",
        "muted": "#aeb7bd",
        "accent": "#a6b8c5",
        "accent_hover": "#d0dce5",
        "accent_text": "#181c1f",
        "hero_bg": "#242627",
        "hero_border": "#4b5155",
        "hero_overlay_top": "rgba(26, 28, 29, 210)",
        "hero_overlay_left": "rgba(26, 28, 29, 242)",
        "hero_overlay_right": "rgba(26, 28, 29, 150)",
        "hero_overlay_bottom": "rgba(26, 28, 29, 250)",
        "pill_bg": "rgba(166, 184, 197, 18)",
        "pill_border": "rgba(166, 184, 197, 44)",
        "success": "#a3c0a4",
        "info": "#a6b8c5",
        "is_light": "0",
    },
}

TUBEE_QSS = """
QMainWindow, QWidget {
    background-color: #0f1218;
    color: #eaedf3;
    font-family: "Inter", "Noto Sans", "Cantarell", "Ubuntu", sans-serif;
}
QWidget#topbar {
    background-color: #12161e;
    border-bottom: 1px solid #1e2532;
}
QFrame#mainPanel {
    background-color: transparent;
    border: none;
}
QLineEdit, QTextEdit, QPlainTextEdit, QDoubleSpinBox, QComboBox {
    background: #161b24;
    border: 1px solid #252e3d;
    border-radius: 8px;
    padding: 7px 12px;
    color: #eaedf3;
    font-size: 13px;
}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QDoubleSpinBox:focus, QComboBox:focus {
    border-color: #e0b33a;
}
QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView {
    background-color: #161b24;
    border: 1px solid #2a3345;
    color: #eaedf3;
    selection-background-color: #242d3d;
    selection-color: #f2ca5b;
}
QPushButton {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 7px 12px;
    color: #9ba5b7;
    font-size: 13px;
    font-weight: 500;
}
QPushButton:hover {
    background: #1c222e;
    color: #eaedf3;
}
QPushButton#btnGold {
    background: #e0b33a;
    border: none;
    color: #171205;
    font-weight: 700;
    padding: 8px 15px;
}
QPushButton#btnGold:hover {
    background: #f2ca5b;
    color: #171205;
}
QPushButton#btnSecondary {
    background: rgba(255, 255, 255, 12);
    border: 1px solid rgba(255, 255, 255, 28);
    color: #e5e9f0;
    font-weight: 600;
    padding: 7px 13px;
}
QPushButton#btnSecondary:hover {
    background: rgba(255, 255, 255, 24);
    border-color: rgba(255, 255, 255, 48);
    color: #ffffff;
}
QPushButton#viewToggle {
    background: #161b24;
    border: 1px solid #242c3a;
    border-radius: 7px;
    padding: 5px 11px;
    color: #9ba5b7;
    font-size: 12px;
    font-weight: 600;
}
QPushButton#viewToggle:hover {
    color: #eaedf3;
    border-color: #364155;
}
QPushButton#viewToggle[active="true"] {
    background: #222a38;
    border-color: #e0b33a;
    color: #f2ca5b;
}
QPushButton#crumbBtn {
    background: transparent;
    border: none;
    padding: 2px 4px;
    color: #9ba5b7;
    font-size: 12.5px;
    font-weight: 500;
}
QPushButton#crumbBtn:hover {
    color: #f2ca5b;
    background: transparent;
}
QScrollBar:vertical, QScrollBar:horizontal {
    background: transparent;
    width: 8px;
    height: 8px;
}
QScrollBar::handle:vertical, QScrollBar::handle:horizontal {
    background: #273040;
    border-radius: 4px;
}
QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover {
    background: #e0b33a;
}
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QLabel#wordmark { background: transparent; font-size: 18px; font-weight: 700; color: #eef1f7; }
QLabel#sectionHeading { background: transparent; font-size: 14px; font-weight: 600; color: #9aa4b6; }
QFrame#mediaCard, QFrame#posterCard {
    background: #161b24;
    border: 1px solid #212836;
    border-radius: 11px;
}
QFrame#mediaCard:hover, QFrame#posterCard:hover {
    background: #1c2330;
    border-color: #3a465e;
}
QLabel#cardTitle { background: transparent; padding: 0 10px; font-weight: 600; font-size: 12.5px; color: #edf0f6; }
QLabel#cardSub { background: transparent; padding: 0 10px; font-size: 11px; color: #8c96a8; }
QProgressBar#cardBar { background: #232a37; border: none; border-radius: 1px; }
QProgressBar#cardBar::chunk { background: #e0b33a; border-radius: 1px; }
QFrame#episodeRow {
    background: #151a23;
    border: 1px solid #212836;
    border-radius: 10px;
}
QFrame#episodeRow:hover {
    background: #1b2230;
    border-color: #38445c;
}
QFrame#queueCard {
    background: #151a23;
    border: 1px solid #212836;
    border-radius: 9px;
}
QFrame#queueCardActive {
    background: #1d2433;
    border: 1.5px solid #e0b33a;
    border-radius: 9px;
}
QFrame#queueCard:hover, QFrame#queueCardActive:hover {
    border-color: #f2ca5b;
    background: #1b2230;
}
QWidget#queuePanel {
    background: #12161e;
    border-left: 1px solid #1e2532;
}
QLabel#queueHdr { font-weight: 700; font-size: 12px; color: #e0b33a; padding: 0 4px; }
QWidget#playerHeader {
    background: #12161e;
    border-bottom: 1px solid #1e2532;
}
QDialog {
    background-color: #12161e;
    color: #eaedf3;
}
"""

MPC_QSS = """
QMainWindow, QWidget {
    background-color: #1f232b;
    color: #dfe3eb;
    font-family: "JetBrains Mono", "DejaVu Sans Mono", ui-monospace, monospace;
}
QWidget#topbar { background-color: #282d38; border-bottom: 1px solid #454c5c; }
QFrame#mainPanel { background-color: transparent; border: none; }
QLineEdit, QTextEdit, QPlainTextEdit, QDoubleSpinBox, QComboBox {
    background: #101318;
    border: 1px solid #454c5c;
    border-radius: 2px;
    padding: 6px 10px;
    color: #56d28b;
    font-size: 12.5px;
}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus { border-color: #56d28b; }
QPushButton {
    background-color: #343a46;
    border: 1px solid #555d70;
    border-bottom-color: #12151a;
    border-right-color: #12151a;
    border-radius: 2px;
    padding: 6px 10px;
    color: #e4e7ee;
    font-size: 12px;
    font-weight: 600;
}
QPushButton:hover { background-color: #424958; color: #ffffff; }
QPushButton#btnGold {
    background-color: #4eb87a;
    border: 1px solid #7fe0a6;
    border-bottom-color: #1c4e31;
    border-right-color: #1c4e31;
    color: #07190e;
    font-weight: 700;
}
QPushButton#btnGold:hover { background-color: #62cc8e; }
QPushButton#btnSecondary {
    background-color: #2e3440;
    border: 1px solid #555d70;
    color: #e4e7ee;
}
QPushButton#viewToggle[active="true"] {
    border-color: #56d28b;
    color: #56d28b;
}
QPushButton#crumbBtn {
    background: transparent;
    border: none;
    color: #98a0b0;
    font-size: 12px;
}
QPushButton#crumbBtn:hover { color: #56d28b; background: transparent; }
QScrollBar:vertical, QScrollBar:horizontal { background: #171a20; width: 10px; height: 10px; }
QScrollBar::handle:vertical, QScrollBar::handle:horizontal { background: #3b4250; border: 1px solid #555d70; border-radius: 1px; }
QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover { background: #4eb87a; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QLabel#wordmark { background: transparent; font-size: 18px; font-weight: 700; color: #56d28b; }
QLabel#sectionHeading { background: transparent; font-size: 13.5px; font-weight: 600; color: #98a0b0; }
QFrame#mediaCard, QFrame#posterCard, QFrame#episodeRow { background: #262b35; border: 1px solid #3f4656; border-radius: 3px; }
QFrame#mediaCard:hover, QFrame#posterCard:hover, QFrame#episodeRow:hover { background: #2e3440; border-color: #56d28b; }
QLabel#cardTitle { background: transparent; padding: 0 10px; font-weight: 600; font-size: 12px; color: #e4e7ee; }
QLabel#cardSub { background: transparent; padding: 0 10px; font-size: 11px; color: #98a0b0; }
QProgressBar#cardBar { background: #12151a; border: none; }
QProgressBar#cardBar::chunk { background: #56d28b; }
QFrame#queueCard { background: #262b35; border: 1px solid #3f4656; border-radius: 2px; }
QFrame#queueCardActive { background: #22352c; border: 2px solid #56d28b; border-radius: 2px; }
QFrame#queueCard:hover, QFrame#queueCardActive:hover { border-color: #7fe0a6; }
QWidget#queuePanel { background: #1b1f26; border-left: 1px solid #454c5c; }
QLabel#queueHdr { font-weight: 700; font-size: 12px; color: #56d28b; padding: 0 4px; }
QWidget#playerHeader { background: #242830; border-bottom: 1px solid #454c5c; }
QDialog { background-color: #1f232b; color: #dfe3eb; }
"""

YT2007_QSS = """
QMainWindow, QWidget {
    background-color: #f1f1f1;
    color: #222222;
    font-family: "Arial", "Liberation Sans", sans-serif;
}
QWidget#topbar { background-color: #ffffff; border-bottom: 1px solid #cccccc; }
QFrame#mainPanel { background-color: #ffffff; border: 1px solid #dcdcdc; border-radius: 4px; }
QLineEdit, QTextEdit, QPlainTextEdit, QDoubleSpinBox, QComboBox {
    background: #ffffff;
    border: 1px solid #bcbcbc;
    border-radius: 3px;
    padding: 6px 10px;
    color: #222222;
    font-size: 13px;
}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus { border-color: #e62117; }
QPushButton {
    background-color: #f4f4f4;
    border: 1px solid #cccccc;
    border-radius: 3px;
    padding: 6px 11px;
    color: #333333;
    font-size: 12.5px;
    font-weight: 600;
}
QPushButton:hover { background-color: #e9e9e9; border-color: #999999; color: #000000; }
QPushButton#btnGold {
    background-color: #e62117;
    border: 1px solid #b8150d;
    color: #ffffff;
    font-weight: 700;
}
QPushButton#btnGold:hover { background-color: #ff2e24; color: #ffffff; }
QPushButton#btnSecondary {
    background-color: rgba(255, 255, 255, 22);
    border: 1px solid rgba(255, 255, 255, 55);
    color: #ffffff;
}
QPushButton#viewToggle[active="true"] {
    background: #fff2f1;
    border-color: #e62117;
    color: #e62117;
}
QPushButton#crumbBtn {
    background: transparent;
    border: none;
    color: #666666;
    font-size: 12.5px;
}
QPushButton#crumbBtn:hover { color: #e62117; background: transparent; }
QScrollBar:vertical, QScrollBar:horizontal { background: #e8e8e8; width: 9px; height: 9px; }
QScrollBar::handle:vertical, QScrollBar::handle:horizontal { background: #bdbdbd; border-radius: 2px; }
QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover { background: #e62117; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QLabel#wordmark { background: transparent; font-size: 18px; font-weight: 700; color: #222222; }
QLabel#sectionHeading { background: transparent; font-size: 14px; font-weight: 700; color: #444444; }
QFrame#mediaCard, QFrame#posterCard, QFrame#episodeRow { background: #fafafa; border: 1px solid #dcdcdc; border-radius: 4px; }
QFrame#mediaCard:hover, QFrame#posterCard:hover, QFrame#episodeRow:hover { background: #ffffff; border-color: #e62117; }
QLabel#cardTitle { background: transparent; padding: 0 10px; font-weight: 700; font-size: 12.5px; color: #167ac6; }
QLabel#cardSub { background: transparent; padding: 0 10px; font-size: 11px; color: #666666; }
QProgressBar#cardBar { background: #dcdcdc; border: none; }
QProgressBar#cardBar::chunk { background: #e62117; }
QFrame#queueCard { background: #fafafa; border: 1px solid #d4d4d4; border-radius: 3px; }
QFrame#queueCardActive { background: #fff4f3; border: 2px solid #e62117; border-radius: 3px; }
QFrame#queueCard:hover, QFrame#queueCardActive:hover { border-color: #e62117; }
QWidget#queuePanel { background: #f5f5f5; border-left: 1px solid #cccccc; }
QLabel#queueHdr { font-weight: 700; font-size: 12px; color: #e62117; padding: 0 4px; }
QWidget#playerHeader { background: #ffffff; border-bottom: 1px solid #cccccc; }
QDialog { background-color: #f5f5f5; color: #222222; }
"""

WINAMP_QSS = """
QMainWindow, QWidget {
    background-color: #202433;
    color: #dfe3ee;
    font-family: "JetBrains Mono", "DejaVu Sans Mono", ui-monospace, monospace;
}
QWidget#topbar { background-color: #2a2f42; border-bottom: 1px solid #484e68; }
QFrame#mainPanel { background-color: #06070c; border: 1px solid #454b66; border-radius: 3px; }
QLineEdit, QTextEdit, QPlainTextEdit, QDoubleSpinBox, QComboBox {
    background: #000000;
    border: 1px solid #454b66;
    border-radius: 2px;
    padding: 6px 10px;
    color: #00e800;
    font-size: 12.5px;
}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus { border-color: #e8c448; }
QPushButton {
    background-color: #34394e;
    border: 1px solid #555c7a;
    border-bottom-color: #11131b;
    border-right-color: #11131b;
    border-radius: 3px;
    padding: 6px 10px;
    color: #dfe3ee;
    font-size: 12px;
    font-weight: 600;
}
QPushButton:hover { background-color: #414761; color: #ffffff; }
QPushButton#btnGold {
    background-color: #c8ccd6;
    border: 2px solid #eef1f7;
    border-bottom-color: #5e6372;
    border-right-color: #5e6372;
    color: #101218;
    font-weight: 700;
}
QPushButton#btnGold:hover { background-color: #dce0ea; }
QPushButton#btnSecondary {
    background-color: #2a2f42;
    border: 1px solid #555c7a;
    color: #00e800;
}
QPushButton#viewToggle[active="true"] {
    border-color: #00e800;
    color: #00e800;
}
QPushButton#crumbBtn {
    background: transparent;
    border: none;
    color: #e8c448;
    font-size: 12px;
}
QPushButton#crumbBtn:hover { color: #00e800; background: transparent; }
QScrollBar:vertical, QScrollBar:horizontal { background: #141722; width: 10px; height: 10px; }
QScrollBar::handle:vertical, QScrollBar::handle:horizontal { background: #3b425c; border: 1px solid #636c8e; border-radius: 1px; }
QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover { background: #e8c448; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QLabel#wordmark { background: transparent; font-size: 18px; font-weight: 700; color: #00e800; }
QLabel#sectionHeading { background: transparent; font-size: 13.5px; font-weight: 700; color: #e8c448; }
QFrame#mediaCard, QFrame#posterCard, QFrame#episodeRow { background: #0a0c12; border: 1px solid #353b52; border-radius: 2px; }
QFrame#mediaCard:hover, QFrame#posterCard:hover, QFrame#episodeRow:hover { background: #132c52; border-color: #e8c448; }
QLabel#cardTitle { background: transparent; padding: 0 10px; font-weight: 700; font-size: 12px; color: #00e800; }
QLabel#cardSub { background: transparent; padding: 0 10px; font-size: 11px; color: #e8c448; }
QProgressBar#cardBar { background: #101420; border: none; }
QProgressBar#cardBar::chunk { background: #00e800; }
QFrame#queueCard { background: #0a0c12; border: 1px solid #353b52; border-radius: 2px; }
QFrame#queueCardActive { background: #132c52; border: 2px solid #e8c448; border-radius: 2px; }
QFrame#queueCard:hover, QFrame#queueCardActive:hover { border-color: #00e800; }
QWidget#queuePanel { background: #1b1e2b; border-left: 1px solid #454b66; }
QLabel#queueHdr { font-weight: 700; font-size: 12px; color: #e8c448; padding: 0 4px; }
QWidget#playerHeader { background: #1b1e2b; border-bottom: 1px solid #454b66; }
QDialog { background-color: #202433; color: #dfe3ee; }
"""

THEMES = [
    ("tubee", "◐", "Padrão", TUBEE_QSS),
    ("mpc", "▣", "MPC-HC", MPC_QSS),
    ("yt2007", "▶", "YouTube Clássico", YT2007_QSS),
    ("winamp", "◈", "Winamp / CRT", WINAMP_QSS),
]

_grafite_style = Path(__file__).resolve().parents[2] / "desktop" / "calma-grafite.qss"
if _grafite_style.is_file():
    THEMES.append(("grafite", "◧", "Calma Grafite", _grafite_style.read_text(encoding="utf-8")))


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

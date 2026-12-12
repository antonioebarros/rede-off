"""Paleta Calma Grafite e aparência dos controles da central."""
from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase, QIcon

BG = "#1a1c1d"
SUPERFICIE = "#242627"
BORDA = "#424547"
TEXTO = "#e1e3e3"
MUDO = "#b5bec5"
ACENTO = "#a6b7c4"
VERDE = "#a0c9ae"
AMARELO = "#d9b27b"
CINZA = "#8b9399"
VERMELHO = "#ef9c95"

COR_ESTADO = {"ligado": VERDE, "parado": AMARELO, "nunca": CINZA}

QSS = f"""
QWidget {{ background: {BG}; color: {TEXTO}; font-size: 13px; }}
QLabel {{ background: transparent; }}
QLabel#tituloPainel {{ font-size: 18px; font-weight: 700; }}
QLabel#tituloCartao {{ font-size: 14px; font-weight: 700; }}
QLabel#etiquetaEstado {{
    background: #191b1c; border: 1px solid #4a4e51; border-top-color: #111314;
    border-radius: 4px; padding: 5px 9px;
}}
QToolTip {{ background: {SUPERFICIE}; color: {TEXTO}; border: 1px solid {BORDA}; padding: 4px; }}

QFrame#cabecalhoCentral {{ background: {SUPERFICIE}; border-bottom: 1px solid #4a4e51; }}
QFrame#painelCentral {{
    background: #202324; border: 1px solid #4a4e51; border-top-color: #575c60;
    border-bottom: 2px solid #111314; border-radius: 6px;
}}
QFrame#cartao, QFrame#caixa {{ background: {SUPERFICIE}; border: 1px solid {BORDA}; border-radius: 6px; }}
QFrame#aviso {{ background: #302323; border: 1px solid #805657; border-radius: 6px; }}

QPushButton {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #45494d, stop:0.52 #363a3d, stop:1 #2c3032);
    color: {TEXTO}; font-weight: 600; border: 1px solid #5b6063;
    border-right-color: #222526; border-bottom: 2px solid #111314;
    border-radius: 5px; padding: 6px 11px;
}}
QPushButton:hover {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #535a60, stop:1 #383d40);
    border-top-color: #859099;
}}
QPushButton:focus {{ border-color: #9daeb9; }}
QPushButton:checked {{
    background: #303a42; border-color: #7d909f; border-bottom-color: #172027;
    color: #edf3f7;
}}
QPushButton:pressed {{
    background: #202527; border-color: #191b1c; border-bottom-color: #626d75;
    border-right-color: #51595f; padding-top: 7px; padding-bottom: 5px;
}}
QPushButton#primario {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #bec8cf, stop:1 #8997a2);
    color: #15191c; border: 1px solid #d4dce1;
    border-right-color: #65747e; border-bottom: 2px solid #414b53;
    font-weight: 700;
}}
QPushButton#primario:hover {{ background: #cad4dc; }}
QPushButton#primario:focus {{ border-color: #f2f5f7; }}
QPushButton#primario:pressed {{ background: #8d9ba5; border-color: #68737d; border-bottom-color: #bcc7cf; }}
QPushButton:disabled, QPushButton#primario:disabled {{
    background: #282a2b; color: {CINZA}; border: 1px solid #3a3c3e;
}}
QPushButton#link {{ background: transparent; border: none; color: {MUDO}; padding: 4px 2px; text-align: left; }}
QPushButton#link:hover, QPushButton#link:focus {{ color: {TEXTO}; text-decoration: underline; }}
QPushButton#mais {{ padding-left: 10px; padding-right: 10px; font-weight: 700; }}
QPushButton#mais::menu-indicator {{ image: none; width: 0; }}
QMenu {{ background: {SUPERFICIE}; color: {TEXTO}; border: 1px solid {BORDA}; border-radius: 5px; padding: 5px; }}
QMenu::item {{ padding: 7px 20px; border-radius: 4px; }}
QMenu::item:selected {{ background: #343e46; }}
QMenu::item:disabled {{ color: {CINZA}; }}
QMenu::separator {{ height: 1px; background: {BORDA}; margin: 5px 8px; }}
QPushButton#aba {{ padding-left: 9px; padding-right: 9px; }}
QLineEdit {{
    background: #191b1c; color: {TEXTO}; border: 1px solid {BORDA};
    border-radius: 8px; padding: 8px 10px; selection-background-color: {ACENTO}; selection-color: #15191c;
}}
QLineEdit:focus {{ border-color: {ACENTO}; }}
QComboBox {{
    background: #191b1c; color: {TEXTO}; border: 1px solid {BORDA}; border-radius: 8px; padding: 7px 10px;
}}
QComboBox:focus {{ border-color: {ACENTO}; }}
QComboBox QAbstractItemView {{
    background: {SUPERFICIE}; color: {TEXTO}; border: 1px solid {BORDA};
    selection-background-color: {ACENTO}; selection-color: #15191c;
}}
QRadioButton {{ spacing: 8px; padding: 4px 0; }}
QCheckBox {{ spacing: 10px; padding: 4px 0; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border: 1px solid {BORDA}; border-radius: 5px; background: #191b1c; }}
QCheckBox::indicator:hover {{ border-color: {ACENTO}; }}
QCheckBox::indicator:checked {{ background: {ACENTO}; border-color: {ACENTO}; }}
QCheckBox::indicator:disabled {{ background: #242627; }}
QProgressBar {{ background: {BORDA}; border: none; border-radius: 3px; max-height: 6px; min-height: 6px; }}
QProgressBar::chunk {{ background: {ACENTO}; border-radius: 3px; }}
QPlainTextEdit {{
    background: #191b1c; color: #b9bec3; border: 1px solid {BORDA};
    border-radius: 8px; padding: 6px;
}}
QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: {BORDA}; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
"""


def fonte_mono(tamanho: int = 14, negrito: bool = False) -> QFont:
    f = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    f.setPointSize(max(8, int(tamanho * 0.75)))
    f.setBold(negrito)
    return f


def logo_html(px: int = 22) -> str:
    return (
        f'<span style="font-size:{px}px; font-weight:600; color:{TEXTO};">internet'
        f'<span style="color:{ACENTO};">_</span></span>'
    )


def icone_app() -> QIcon:
    return QIcon(str(Path(__file__).with_name("internet-off.svg")))

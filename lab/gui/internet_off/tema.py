"""Fósforo para a central de serviços da Rede Off."""
from pathlib import Path
import sys

from PySide6.QtWidgets import QLabel
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPalette

sys.path.append(str(Path(__file__).resolve().parents[3] / "desktop"))
from fosforo import Appearance, COLORS, FloatingFrame, GlassPanel, load_appearance, save_appearance, stylesheet

BG = "#101113"
SUPERFICIE = "#1c1d20"
BORDA = "#404145"
TEXTO = "#f5f3ed"
MUDO = "#b3b3b6"
VERDE = "#a0dcb7"
ACENTO = VERDE  # Mensagens de sucesso, independentes do destaque escolhido.
AMARELO = "#f1c285"
CINZA = "#a6a6ac"
VERMELHO = "#ffa49d"

COR_ESTADO = {"ligado": VERDE, "parado": AMARELO, "nunca": CINZA}

QSS = """
QScrollArea {border:none; background:transparent}
QScrollArea > QWidget > QWidget {background:#101113}
QScrollArea#pagina {background:#101113}
QLabel#tituloPainel {font-size:24px; font-weight:600}
QLabel#tituloCartao {font-size:16px; font-weight:600}
QLabel#etiquetaEstado {background:#101113; border:1px solid #414246; border-radius:9px; padding:6px 10px}
QLabel#rotulo {font:12px "Liberation Mono"; letter-spacing:1px; color:#b3b3b6; padding:8px 4px}
QFrame#painelCentral, QFrame#cartao, QFrame#caixa {
 background:#1c1d20; border:1px solid #38393c; border-top-color:#47484b; border-radius:12px}
QFrame#servico {background:#1c1d20; border-bottom:1px solid #37383b}
QFrame#servico:hover {background:#252629}
QFrame#aviso {background:#302323; border:1px solid #995f60; border-radius:12px}
QPushButton#aba {background:transparent; text-align:left; padding:9px 12px;
 color:#c5c5c8; border:1px solid transparent}
QPushButton#aba:hover {background:#292a2e; color:#f5f3ed}
QPushButton#aba:checked {background:#343539; border:1px solid #505155;
 border-left:3px solid @accent; padding-left:10px; color:#f5f3ed; font-weight:600}
QPushButton#aba:focus {border:2px solid @accent; outline:none}
QPushButton#link {background:transparent; border:none; color:#b3b3b6; padding:4px 2px; text-align:left}
QPushButton#link:hover, QPushButton#link:focus {color:@accent; text-decoration:underline}
QPushButton#mais {padding:8px 10px; font-weight:700}
QPushButton#mais::menu-indicator {image:none; width:0}
QPushButton#primario:disabled {background:#292a2e; color:#a6a6ac; border:1px solid #414246}
QMenu {border:1px solid #404145; padding:4px}
QMenu::separator {height:1px; background:#404145; margin:4px 8px}
QMenu::item:disabled {color:#a6a6ac}
QCheckBox, QRadioButton {spacing:8px; padding:4px 0}
QCheckBox::indicator, QRadioButton::indicator {width:16px; height:16px;
 border:1px solid #85868a; border-radius:5px; background:#101113}
QRadioButton::indicator {border-radius:9px}
QCheckBox::indicator:checked, QRadioButton::indicator:checked {background:@accent; border:3px double #101113}
QCheckBox:disabled, QRadioButton:disabled {color:#a6a6ac}
QCheckBox::indicator:disabled, QRadioButton::indicator:disabled {border-color:#505155}
QProgressBar {background:#404145; border:none; border-radius:3px; max-height:6px; min-height:6px}
QProgressBar::chunk {background:@accent; border-radius:3px}
QPlainTextEdit {font:15px "Liberation Mono"; color:#f5f3ed}
"""


def aplicar(app, cor):
    destaque = COLORS[cor]
    paleta = app.palette()
    paleta.setColor(QPalette.ColorRole.Highlight, QColor(destaque))
    paleta.setColor(QPalette.ColorRole.HighlightedText, QColor("#111315"))
    app.setPalette(paleta)
    app.setStyleSheet(stylesheet(destaque, QSS))


def titulo(texto):
    rotulo = QLabel(texto)
    rotulo.setObjectName("tituloPainel")
    return rotulo


def fonte_mono(tamanho: int = 14, negrito: bool = False) -> QFont:
    f = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    f.setPointSize(max(8, int(tamanho * 0.75)))
    f.setBold(negrito)
    return f


def logo_html(destaque: str, px: int = 24) -> str:
    return (
        f'<span style="font-size:{px}px; font-weight:600; color:{TEXTO};">internet'
        f'<span style="color:{destaque};">_</span></span>'
    )


def icone_app() -> QIcon:
    return QIcon(str(Path(__file__).with_name("internet-off.svg")))

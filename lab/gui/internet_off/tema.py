"""Aparência: escuro, destaque verde, logo "internet_" em fonte monoespaçada."""
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPixmap, QPen

BG = "#0f1113"
SUPERFICIE = "#171a1d"
BORDA = "#2a2f35"
TEXTO = "#e8e9eb"
MUDO = "#8b9197"
ACENTO = "#56d28b"
AMARELO = "#e8b84a"
CINZA = "#5b6168"
VERMELHO = "#e5645a"

COR_ESTADO = {"ligado": ACENTO, "parado": AMARELO, "nunca": CINZA}

QSS = f"""
QWidget {{ background: {BG}; color: {TEXTO}; font-size: 14px; }}
QLabel {{ background: transparent; }}
QToolTip {{ background: {SUPERFICIE}; color: {TEXTO}; border: 1px solid {BORDA}; padding: 4px; }}

QFrame#cartao {{ background: {SUPERFICIE}; border: 1px solid {BORDA}; border-radius: 12px; }}
QFrame#aviso  {{ background: #2a1816; border: 1px solid {VERMELHO}; border-radius: 12px; }}
QFrame#caixa  {{ background: {SUPERFICIE}; border: 1px solid {BORDA}; border-radius: 12px; }}

QPushButton {{
    background: transparent; color: {TEXTO}; border: 1px solid {BORDA};
    border-radius: 8px; padding: 7px 14px;
}}
QPushButton:hover {{ border-color: {ACENTO}; }}
QPushButton:disabled {{ color: {CINZA}; border-color: {BORDA}; }}
QPushButton#primario {{
    background: {ACENTO}; color: #0b1410; border: none; font-weight: 600;
    font-size: 15px; padding: 12px 26px; border-radius: 10px;
}}
QPushButton#primario:hover {{ background: #6fe0a0; }}
QPushButton#primario:disabled {{ background: #24382d; color: #6c8f7b; }}
QPushButton#link {{ border: none; color: {MUDO}; padding: 4px 2px; text-align: left; }}
QPushButton#link:hover {{ color: {ACENTO}; }}

QPushButton#mais {{ padding: 7px 10px; font-weight: 700; }}
QPushButton#mais::menu-indicator {{ image: none; width: 0; }}
QMenu {{ background: {SUPERFICIE}; color: {TEXTO}; border: 1px solid {BORDA}; border-radius: 8px; padding: 5px; }}
QMenu::item {{ padding: 7px 20px; border-radius: 6px; }}
QMenu::item:selected {{ background: #24382d; }}
QMenu::item:disabled {{ color: {CINZA}; }}
QMenu::separator {{ height: 1px; background: {BORDA}; margin: 5px 8px; }}
QPushButton#aba {{
    border: none; border-bottom: 2px solid transparent; border-radius: 0;
    padding: 6px 12px; color: {MUDO}; font-size: 14px;
}}
QPushButton#aba:hover {{ color: {TEXTO}; }}
QPushButton#aba:checked {{ color: {TEXTO}; border-bottom: 2px solid {ACENTO}; }}
QLineEdit {{
    background: #0a0c0d; color: {TEXTO}; border: 1px solid {BORDA};
    border-radius: 8px; padding: 8px 10px; selection-background-color: {ACENTO}; selection-color: #0b1410;
}}
QLineEdit:focus {{ border-color: {ACENTO}; }}
QComboBox {{
    background: #0a0c0d; color: {TEXTO}; border: 1px solid {BORDA}; border-radius: 8px; padding: 7px 10px;
}}
QComboBox:focus {{ border-color: {ACENTO}; }}
QComboBox QAbstractItemView {{
    background: {SUPERFICIE}; color: {TEXTO}; border: 1px solid {BORDA};
    selection-background-color: {ACENTO}; selection-color: #0b1410;
}}
QRadioButton {{ spacing: 8px; padding: 4px 0; }}
QCheckBox {{ spacing: 10px; padding: 4px 0; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border: 1px solid {BORDA}; border-radius: 5px; background: #0a0c0d; }}
QCheckBox::indicator:hover {{ border-color: {ACENTO}; }}
QCheckBox::indicator:checked {{ background: {ACENTO}; border-color: {ACENTO}; }}
QCheckBox::indicator:disabled {{ background: #15181a; }}
QProgressBar {{ background: {BORDA}; border: none; border-radius: 3px; max-height: 6px; min-height: 6px; }}
QProgressBar::chunk {{ background: {ACENTO}; border-radius: 3px; }}
QPlainTextEdit {{
    background: #0a0c0d; color: #b9bec3; border: 1px solid {BORDA};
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
    """Ícone desenhado em código (quadrado escuro com um '_' verde), para a bandeja e a janela."""
    icone = QIcon()
    for lado in (16, 22, 32, 48, 64, 128):
        pm = QPixmap(lado, lado)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(SUPERFICIE))
        p.drawRoundedRect(QRectF(0, 0, lado, lado), lado * 0.22, lado * 0.22)
        pen = QPen(QColor(ACENTO))
        pen.setWidthF(max(2.0, lado * 0.11))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        y = lado * 0.70
        p.drawLine(int(lado * 0.28), int(y), int(lado * 0.72), int(y))
        p.end()
        icone.addPixmap(pm)
    return icone

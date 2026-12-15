"""Fósforo para a estante e os leitores do Lêgal."""
from pathlib import Path
import sys

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QLabel, QSizePolicy, QStyle, QStyledItemDelegate

# O instalador coloca o módulo ao lado do aplicativo. No projeto ele é compartilhado.
if not Path(__file__).with_name("fosforo.py").is_file():
    sys.path.append(str(Path(__file__).resolve().parents[2] / "desktop"))
from fosforo import Appearance, COLORS, GlassPanel, load_appearance, save_appearance, stylesheet

QSS = """
QWidget#legal {background:#101113}
QLabel#empty {background:#1c1d20; border:1px solid #38393c; border-radius:16px; padding:24px; color:#b3b3b6}
QLabel#mensagem {color:#b3b3b6; padding:0 4px}
QLabel#bookTitle {font-size:20px; font-weight:600}
QTabBar::tab {background:#101113; color:#b3b3b6; border:1px solid #393a3d;
 padding:9px 14px; border-radius:9px; margin-right:4px}
QTabBar::tab:hover {background:#292a2e; color:#f5f3ed}
QTabBar::tab:selected {background:#343539; color:#f5f3ed; border-color:#56575b; border-bottom:2px solid @accent}
QTabBar:focus {outline:none}
QTabBar::tab:selected:focus {border:2px solid @accent}
QSpinBox:focus {border:2px solid @accent}
QPushButton:checked {background:#343539; color:@accent; border-color:@accent}
QListWidget#shelf {background:#101113; border:none; outline:none}
QSpinBox {background:#101113; color:#f5f3ed; border:1px solid #66676a; border-radius:9px; padding:8px}
QLabel#counter {font:12px "Liberation Mono"; color:#b3b3b6}
QScrollArea#pdf {background:#101113; border:none}
QScrollArea#pdf > QWidget > QWidget {background:#101113}
"""


class Heading(QLabel):
    """Evita que um caminho ou título grande aumente a janela."""
    def __init__(self, name):
        super().__init__()
        self.setObjectName(name)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.full = ""

    def setText(self, text):
        self.full = text
        self.setAccessibleName(text)
        self._fit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def _fit(self):
        mode = Qt.TextElideMode.ElideMiddle if "/" in self.full else Qt.TextElideMode.ElideRight
        shown = self.fontMetrics().elidedText(self.full, mode, self.width())
        super().setText(shown)
        self.setToolTip(self.full if shown != self.full else "")


class ShelfDelegate(QStyledItemDelegate):
    """Capas, títulos e progresso com espaço reservado para duas linhas."""
    def sizeHint(self, option, index):
        return QSize(174, 252)

    def paint(self, p, option, index):
        data = index.data(Qt.ItemDataRole.UserRole)
        if not data:
            return
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.translate(option.rect.topLeft())
        w = option.rect.width()
        accent = option.palette.highlight().color()
        state = option.state
        selected = state & QStyle.StateFlag.State_Selected
        focus = state & QStyle.StateFlag.State_HasFocus
        hover = state & QStyle.StateFlag.State_MouseOver
        p.setBrush(QColor("#303135" if selected else "#26272a" if hover else "#1c1d20"))
        p.setPen(QPen(accent if selected or focus else QColor("#414246"), 2 if focus else 1))
        p.drawRoundedRect(QRectF(5, 5, w-10, 242), 14, 14)
        if focus:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(accent, 1, Qt.PenStyle.DashLine))
            p.drawRoundedRect(QRectF(1, 1, w-2, 250), 16, 16)
        icon = index.data(Qt.ItemDataRole.DecorationRole)
        if icon and not icon.isNull():
            icon.paint(p, (w-118)//2, 16, 118, 148, Qt.AlignmentFlag.AlignCenter)
        else:
            self._binding(p, w/2, accent, data["type"])
        font = QFont(option.font)
        font.setPixelSize(15)
        font.setWeight(QFont.Weight.DemiBold)
        p.setFont(font)
        p.setPen(QColor("#f5f3ed"))
        metrics = p.fontMetrics()
        title = " ".join(data["title"].split())
        width = w - 32
        for row in range(2):
            line = title
            if metrics.horizontalAdvance(line) > width:
                if row == 0:
                    n = 1
                    while n < len(line) and metrics.horizontalAdvance(line[:n+1]) <= width:
                        n += 1
                    split = line.rfind(" ", 0, n+1)
                    n = split if split > 0 else n
                    line, title = line[:n], line[n:].lstrip()
                else:
                    line = metrics.elidedText(line, Qt.TextElideMode.ElideRight, width)
            else:
                title = ""
            p.drawText(QRectF(16, 169+row*20, width, 20), Qt.AlignmentFlag.AlignCenter, line)
            if not title:
                break
        font.setFamily("Liberation Mono")
        font.setPixelSize(12)
        font.setBold(False)
        p.setFont(font)
        p.setPen(accent if selected else QColor("#b3b3b6"))
        sub = index.data(Qt.ItemDataRole.DisplayRole).split("\n")[-1]
        p.drawText(QRectF(12, 213, w-24, 18), Qt.AlignmentFlag.AlignCenter,
                   p.fontMetrics().elidedText(sub, Qt.TextElideMode.ElideRight, w-24))
        if data.get("percent") is not None:
            p.fillRect(18, 236, w-36, 3, QColor("#48494c"))
            p.fillRect(18, 236, round((w-36)*max(0, min(1, data["percent"]))), 3, accent)
        p.restore()

    @staticmethod
    def _binding(p, center, accent, kind):
        p.save()
        p.translate(center, 90)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(accent)
        cover = QLinearGradient(-54, -60, 54, 68)
        cover.setColorAt(0, QColor("#515257"))
        cover.setColorAt(1, QColor("#242529"))
        if kind == "folder":
            p.drawRoundedRect(QRectF(-55,-42,44,22), 5, 5)
            p.drawRoundedRect(QRectF(-55,-33,110,75), 6, 6)
            p.setBrush(QColor("#e9e5da"))
            p.drawRoundedRect(QRectF(-49,-28,98,60), 3, 3)
            p.setBrush(cover)
            p.setPen(QColor("#717276"))
            p.drawRoundedRect(QRectF(-55,-21,110,65), 6, 6)
            p.fillRect(-44,-10,28,4,accent)
        else:
            p.setBrush(QColor("#e0dccf"))
            p.drawRoundedRect(QRectF(-47,-68,96,138), 5, 5)
            p.setBrush(cover)
            p.setPen(QColor("#68696c"))
            p.drawRoundedRect(QRectF(-51,-71,98,137), 5, 5)
            p.fillRect(-44,-70,3,135,QColor("#202124"))
            p.fillRect(-40,-70,1,135,QColor("#6c6c70"))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(accent)
            p.drawPolygon(QPolygonF([QPointF(x,y) for x,y in
                                   [(19,-71),(33,-71),(33,-38),(26,-44),(19,-38)]]))
            p.setPen(QPen(accent, 1))
            p.drawLine(-26,-21,33,-21)
            p.drawLine(-26,19,33,19)
            font = QFont("serif")
            font.setPixelSize(16)
            p.setFont(font)
            p.drawText(QRectF(-28,-20,64,38), Qt.AlignmentFlag.AlignCenter, kind.upper())
        p.restore()

"""Acabamento do player e das listas da Rádio Pirata."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QConicalGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QLabel, QSizePolicy, QWidget

RADIO_QSS = """
QLabel#brand {font-size:20px; font-weight:600}
QLabel#lbl_title {font-size:24px; font-weight:600}
QLabel#lbl_artist, QLabel#lbl_album {color:#b3b3b6}
QLabel#lbl_album {font-size:13px}
QLabel#lbl_pos, QLabel#lbl_dur {color:#b3b3b6; font:12px "Liberation Mono"}
QLabel#lbl_lib_title, QLabel#lbl_pl_title {font-size:16px; color:@accent; font-weight:600}
QFrame#playerCard QPushButton {padding:7px 6px; font-size:14px}
QFrame#playerCard QPushButton#btnPlay {font-size:19px; padding:4px}
QFrame#playerCard QPushButton#btnPlay:pressed {padding-top:6px; padding-bottom:2px}
QPushButton:checked {color:@accent; border-color:@accent; background:#333439}
QTabWidget::pane {border:none}
QTabBar::tab {background:#151619; color:#b3b3b6; padding:10px 16px;
 border-radius:9px; margin-right:4px; border:1px solid transparent}
QTabBar::tab:hover {background:#242528; color:#f5f3ed}
QTabBar::tab:selected {background:#323337; color:#f5f3ed; border-color:#48494c; border-bottom:2px solid @accent}
QTabBar:focus {border:2px solid @accent}
QListWidget {background:#1c1d20; border:1px solid #38393c; border-radius:12px; padding:4px; outline:none}
QListWidget:focus {border:2px solid @accent}
QListWidget::item {min-height:32px; padding:8px 12px; border-bottom:1px solid #343538; border-left:3px solid transparent}
QListWidget::item:hover {background:#28292c; color:#f5f3ed}
QListWidget::item:selected {background:#353639; border-left-color:@accent; color:@accent}
QStatusBar {background:#1c1d20; color:#ffc296}
"""


class RecordCover(QWidget):
    """Desenha a capa original ou um vinil quando não há imagem."""
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(112)
        self._cover = None
        self.setAccessibleName("Capa do álbum")

    def setPixmap(self, pixmap):
        self._cover = pixmap
        self.update()

    def clear(self):
        self.setPixmap(None)

    def paintEvent(self, event):
        size = min(self.width(), self.height(), 340)
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.translate(self.width() / 2, self.height() / 2)
            p.scale(size / 300, size / 300)
            if self._cover is not None:
                clip = QPainterPath()
                target = QRectF(-148, -148, 296, 296)
                clip.addRoundedRect(target, 14, 14)
                p.setClipPath(clip)
                w, h = self._cover.width(), self._cover.height()
                side = min(w, h)
                p.drawPixmap(target, self._cover, QRectF((w-side)/2, (h-side)/2, side, side))
                return

            def disc(radius, brush, edge="#08090a"):
                p.setBrush(brush)
                p.setPen(QPen(QColor(edge), 1))
                p.drawEllipse(QRectF(-radius, -radius, radius*2, radius*2))

            reflection = QConicalGradient(0, 0, 24)
            for pos, color in ((0, "#111214"), (.13, "#404145"), (.25, "#101113"),
                               (.49, "#151619"), (.63, "#393a3d"), (.76, "#101113"), (1, "#111214")):
                reflection.setColorAt(pos, QColor(color))
            disc(146, QColor("#101113"), "#58595a")
            disc(141, reflection)
            p.setBrush(Qt.BrushStyle.NoBrush)
            for r in range(59, 140, 3):
                p.setPen(QPen(QColor(0, 0, 0, 165 if r % 21 else 245), 1.2))
                p.drawEllipse(QRectF(-r, -r, 2*r, 2*r))
            disc(55, QColor("#101113"))
            disc(50, QColor(self.window().accent))
            p.setPen(QColor("#111315"))
            font = p.font()
            font.setPixelSize(14)
            font.setBold(True)
            p.setFont(font)
            p.drawText(QRectF(-48, -36, 96, 22), Qt.AlignmentFlag.AlignCenter, "PIRATA")
            font.setPixelSize(10)
            p.setFont(font)
            p.drawText(QRectF(-48, 14, 96, 18), Qt.AlignmentFlag.AlignCenter, "33 ⅓  •  A")
            disc(6, QColor("#151617"), "#505153")

class ListHeading(QLabel):
    """Mantém o nome completo disponível mesmo em painéis estreitos."""

    def __init__(self, title):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setText(title)

    def setText(self, text):
        self._title = " ".join(text.split())
        self.setAccessibleName(self._title)
        self._fit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def _fit(self):
        shown = self.fontMetrics().elidedText(
            self._title, Qt.TextElideMode.ElideRight, self.contentsRect().width()
        )
        super().setText(shown)
        self.setToolTip(self._title if shown != self._title else "")

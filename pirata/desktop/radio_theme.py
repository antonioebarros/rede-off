"""Acabamento do player e das listas da Rádio Pirata."""
from PySide6.QtCore import QRectF, Qt, QVariantAnimation, QEasingCurve, QTimer
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtGui import QImage, QLinearGradient, QIcon, QPixmap, QColor, QConicalGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QLabel, QSizePolicy, QWidget

from fosforo import GlassPanel

RADIO_QSS = """
QMainWindow#radioWindow {background:transparent}
QFrame#playerCard QPushButton#windowButton {
 background:transparent; border:1px solid transparent; border-radius:14px; padding:0}
QFrame#playerCard QPushButton#windowButton:hover {background:#393a3e; border-color:#515256}
QFrame#playerCard QPushButton#windowButton:focus {border:2px solid @accent}
QFrame#playerCard QPushButton#windowButton:pressed {background:#515256}
QLabel#brand {font-size:20px; font-weight:600}
QLabel#lbl_title {font-size:24px; font-weight:600}
QLabel#lbl_artist, QLabel#lbl_album {color:#b3b3b6}
QLabel#lbl_album {font-size:13px}
QLabel#lbl_pos, QLabel#lbl_dur {color:#b3b3b6; font:14px "Liberation Mono"}
QLabel#lbl_lib_title, QLabel#lbl_pl_title {font-size:16px; color:@accent; font-weight:600}
QFrame#playerCard QPushButton {padding:7px 6px; font-size:14px}
QFrame#playerCard QPushButton:focus {outline:none; border:2px solid @accent}
QFrame#playerCard QPushButton#btnPlay {
 background:@accent; border:none; border-radius:24px; padding:0; outline:none}
QFrame#playerCard QPushButton#btnPlay:hover {background:@shine}
QFrame#playerCard QPushButton#btnPlay:focus {border:3px dashed #111315; background:@accent}
QFrame#playerCard QPushButton#btnPlay:pressed {background:#b3b3b6; padding:0}
QPushButton:checked {color:@accent; border-color:@accent; background:#333439}
QFrame#playerCard QPushButton#transport {
 background:transparent; border:1px solid transparent; color:#b3b3b6; padding:4px; font-size:13px}
QFrame#playerCard QPushButton#transport:hover {background:#343539; color:#f5f3ed}
QFrame#playerCard QPushButton#transport:checked {background:#303135}
QFrame#playerCard QPushButton#transport:focus {border:2px solid @accent; outline:none}
QFrame#playerCard QPushButton#transport:pressed {padding-top:6px; padding-bottom:2px}
QFrame#playerCard QPushButton#speed {background:#292a2d; color:#c4c4c6; padding:6px; border:none}
QFrame#playerCard QPushButton#speed:hover {background:#393a3e}
QFrame#volumeDivider {background:#38393c; border:none}
QSlider#volume::groove:horizontal {height:4px; background:#626367}
QSlider#volume::handle:horizontal {width:14px; margin:-5px 0; border-radius:7px; background:@accent}
QSlider#volume::sub-page:horizontal {background:@accent; border-radius:2px}
QLabel#volumePercent {font-size:12px; color:#b3b3b6}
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


class AlbumPanel(GlassPanel):
    """Luz da capa sob o vidro. Mantém apenas um mapa difuso, sem detalhes."""
    def __init__(self):
        super().__init__()
        self.album_light = True
        self._map = self._previous = None
        self._fade = QVariantAnimation(self)
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.setDuration(750)
        self._fade.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._fade.valueChanged.connect(lambda _: self.update())

    def _discard_previous(self):
        if self._map is None:
            self._previous = None

    def set_album(self, cover):
        if cover is None:
            # A capa seguinte pode chegar do cache no mesmo ciclo da interface.
            if self._map is not None:
                self._previous = self._map
                QTimer.singleShot(0, self, self._discard_previous)
            self._map = None
            self._fade.stop()
            self.update()
            return
        side = min(cover.width(), cover.height())
        crop = cover.copy((cover.width()-side)//2, (cover.height()-side)//2, side, side)
        sample = crop.toImage().scaled(4, 4, Qt.AspectRatioMode.IgnoreAspectRatio,
                                       Qt.TransformationMode.SmoothTransformation)
        if sample == self._map:
            return
        if self._map is not None:
            self._previous = self._map
        self._map = sample
        self._fade.stop()
        if self._previous != sample and self.album_light and self.window().light:
            self._fade.start()
        self.update()

    def paint_light(self, p, rect):
        if not self.album_light or self._map is None:
            super().paint_light(p, rect)
            return
        level = self.window().light / 100
        if not level:
            return
        # Interpolar 16 amostras antes de ampliar evita misturar duas capas inteiras.
        image = self._map
        if self._fade.state() == QVariantAnimation.State.Running:
            image = QImage(4, 4, QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(QColor("#1c1d20"))
            with QPainter(image) as mix:
                if self._previous is not None:
                    mix.drawImage(0, 0, self._previous)
                mix.setOpacity(self._fade.currentValue())
                mix.drawImage(0, 0, self._map)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setOpacity(.72 * level)
        p.drawImage(rect, image)
        # O véu acompanha a altura real da capa e protege os textos mesmo em branco.
        area = self.glow_target.geometry()
        center = area.center().y() / rect.height()
        end = (area.bottom() + 42) / rect.height()
        veil = QLinearGradient(0, 0, 0, rect.height())
        for stop, alpha in ((0, 207), (.15, 143), (center, 0),
                            (end, 205), (1, 232)):
            veil.setColorAt(stop, QColor(28, 29, 32, alpha))
        p.setOpacity(1)
        p.fillRect(rect, veil)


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


_SYMBOLS = {
    "close": "M5 5l14 14M19 5 5 19",
    "minimize": "M4 12h16",
    "shuffle": "M3 6h2c5 0 8 12 13 12h3m-3-3 3 3-3 3M3 18h2c2 0 3-2 5-4m4-5c1-2 3-3 4-3h3m-3-3 3 3-3 3",
    "prev": "M5 5v14M19 5 9 12l10 7Z",
    "next": "M19 5v14M5 5l10 7-10 7Z",
    "play": "M6 5Q6 3 8 4L20 11Q22 12 20 13L8 20Q6 21 6 19Z",
    "pause": "M5 5Q5 4 6 4H9Q10 4 10 5V19Q10 20 9 20H6Q5 20 5 19ZM14 5Q14 4 15 4H18Q19 4 19 5V19Q19 20 18 20H15Q14 20 14 19Z",
    "repeat": "M3 11V9a4 4 0 0 1 4-4h13m-3-3 3 3-3 3M21 13v2a4 4 0 0 1-4 4H4m3-3-3 3 3 3",
    "repeat_one": "M3 11V9a4 4 0 0 1 4-4h13m-3-3 3 3-3 3M21 13v2a4 4 0 0 1-4 4H4m3-3-3 3 3 3M10 11l2-2v6",
    "back": "M4 10a8 8 0 1 1 1 7M4 4v6h6",
    "forward": "M20 10a8 8 0 1 0-1 7m1-13v6h-6",
    "sound": "M3 9h4l5-4v14l-5-4H3ZM16 9q3 3 0 6m3-9q5 6 0 12",
    "mute": "M3 9h4l5-4v14l-5-4H3ZM16 9l6 6m0-6-6 6",
}


def control_icon(symbol, color="#c4c4c6"):
    paint = f'fill="{color}"' if symbol in ("play", "pause") else f'fill="none" stroke="{color}"'
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
           f'<path d="{_SYMBOLS[symbol]}" {paint} '
           'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/></svg>')
    image = QPixmap(64, 64)
    image.fill(Qt.GlobalColor.transparent)
    with QPainter(image) as painter:
        QSvgRenderer(svg.encode()).render(painter)
    return QIcon(image)

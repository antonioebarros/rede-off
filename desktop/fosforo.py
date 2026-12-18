"""Fósforo para os aplicativos desktop da Rede Off."""
from __future__ import annotations

import json

from PySide6.QtCore import QEvent, QObject, QRectF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QPushButton, QSlider, QVBoxLayout, QWidget,
)

COLORS = dict(Menta="#96E6BC", Gelo="#99D5FF", Lavanda="#C6B4FF", Rosa="#FFADCA",
              Damasco="#FFBE93", Mel="#F1D581", Prata="#DEDDE0")
KEY = "fosforo.aparencia.v1"


def load_appearance(settings):
    try:
        data = json.loads(settings.value(KEY, "null"))
        color, light = data["cor"], data["brilho"]
        if color in COLORS and type(light) is int and 0 <= light <= 100:
            return color, light
    except (KeyError, ValueError, TypeError, OSError):
        pass
    return "Menta", 50


def save_appearance(settings, color, light):
    try:
        settings.setValue(KEY, json.dumps(dict(cor=color, brilho=light)))
        settings.sync()
    except OSError:
        pass  # A janela mantém os valores durante a sessão.


def glow(painter, rect, color, light, center=None):
    if not light:
        return
    tint = QColor(color)
    x, y = center or (rect.left() + rect.width() * .18, rect.top() + 88)
    gradient = QRadialGradient(x, y,
                               min(720, rect.width() * .68))
    for stop, strength in ((0, 1), (.45, .42), (.8, .06), (1, 0)):
        tint.setAlphaF(.38 * light / 50 * strength)
        gradient.setColorAt(stop, tint)
    painter.fillRect(rect, gradient)


class GlassPanel(QFrame):
    """Vidro sobre luz difusa estática, sem capturar o conteúdo da janela."""
    glow_target = None

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            rect = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
            p.setPen(QPen(QColor("#38393c")))
            p.setBrush(QColor("#1c1d20"))
            p.drawRoundedRect(rect, 20, 20)
            p.save()
            clip = QPainterPath()
            clip.addRoundedRect(rect, 20, 20)
            p.setClipPath(clip)
            self.paint_light(p, rect)
            p.restore()
            p.setPen(QColor(255, 255, 255, 24))
            p.drawLine(20, 1, self.width()-20, 1)

    def paint_light(self, p, rect):
        center = None
        if self.glow_target is not None:
            area = self.glow_target.geometry()
            center = area.center().toTuple()
            p.setOpacity(.85)
        else:
            p.setOpacity(.26)
        glow(p, rect.adjusted(1, 1, -1, -1), self.window().accent, self.window().light, center)


class Appearance(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.setWindowTitle("Aparência")
        self.setModal(True)
        self.setMinimumWidth(308)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)
        self.title = QLabel()
        self.title.setObjectName("sectionHeading")
        layout.addWidget(QLabel("Cor de destaque"))
        layout.addWidget(self.title)
        grid = QGridLayout()
        grid.setSpacing(12)
        self.group = QButtonGroup(self)
        self.buttons = {}
        for i, (name, hex_color) in enumerate(COLORS.items()):
            button = QPushButton()
            button.setAccessibleName(name)
            button.setToolTip(name)
            button.setFixedSize(36, 36)
            button.setAutoDefault(False)
            button.setCheckable(True)
            button.setStyleSheet(f"""
                QPushButton {{background:{hex_color}; color:#111315; padding:0;
                  border:4px solid #1c1d20; border-radius:18px; font-weight:700}}
                QPushButton:checked {{border:3px double #111315}}
                QPushButton:hover {{border:2px solid white}}
                QPushButton:focus {{border:3px dashed #111315; outline:none}}
            """)
            self.group.addButton(button)
            self.buttons[name] = button
            grid.addWidget(button, i // 4, i % 4)
        layout.addLayout(grid)
        row = QHBoxLayout()
        row.addWidget(QLabel("Brilho ambiente"))
        row.addStretch()
        self.percent = QLabel()
        row.addWidget(self.percent)
        layout.addLayout(row)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setAccessibleName("Brilho ambiente")
        self.slider.setRange(0, 100)
        self.slider.setValue(window.light)
        layout.addWidget(self.slider)
        done = QPushButton("Concluir")
        done.setObjectName("btnGold")
        done.clicked.connect(self.accept)
        layout.addWidget(done)
        self.buttons[window.color].setChecked(True)
        self.group.buttonClicked.connect(self.preview)
        self.slider.valueChanged.connect(self.preview)
        self.preview()

    def preview(self):
        name = self.group.checkedButton().accessibleName()
        level = self.slider.value()
        self.title.setText(name)
        self.percent.setText(f"{level}%")
        for button in self.buttons.values():
            button.setText("✓" if button.isChecked() else "")
        self.parent().set_appearance(name, level)


class ButtonFocus(QObject):
    """O clique executa a ação sem deixar o foco no botão ao voltar de um diálogo."""

    def eventFilter(self, widget, event):
        if event.type() == QEvent.Type.MouseButtonPress and isinstance(widget, QPushButton):
            window = widget.window()
            if window.property("floating") or window.objectName() == "radioWindow":
                target = window.centralWidget() if hasattr(window, "centralWidget") else window
                target.setFocus(Qt.FocusReason.MouseFocusReason)
            elif isinstance(window, Appearance):
                window.setFocus(Qt.FocusReason.MouseFocusReason)
        return False


def stylesheet(accent, extra=""):
    return (QSS + extra).replace("@accent", accent).replace("@shine", QColor(accent).lighter(112).name())


QSS = """
QWidget {color:#f5f3ed; placeholder-text-color:#b3b3b6; font-size:15px; selection-background-color:@accent; selection-color:#111315}
QWidget[floating="true"] {background:transparent}
QPushButton#windowControl {background:transparent; border:1px solid transparent;
 border-radius:14px; padding:0; color:#c4c4c6; font-size:18px}
QPushButton#windowControl:hover {background:#393a3e; border-color:#515256; color:#f5f3ed}
QPushButton#windowControl:focus {border:2px solid @accent; outline:none}
QPushButton#windowControl:pressed {background:#515256; padding:0}
QMainWindow, QWidget#browse, QStackedWidget, QScrollArea {background:#101113}
QDialog, QMenu, QToolTip, QAbstractItemView {background:#1c1d20; color:#f5f3ed}
QMenu::item {padding:8px 16px}
QMenu::item:selected, QAbstractItemView::item:selected {background:@accent; color:#111315}
QWidget#topbar, QWidget#playerHeader, QWidget#playerControls, QWidget#queuePanel {
 background:#1c1d20; border:1px solid #37383b; border-top-color:#48494b}
QLabel, QScrollArea#innerScroll, QScrollArea#innerScroll > QWidget > QWidget {background:transparent}
QLabel#warning {color:#ffc296; font-size:24px; font-weight:600}
QLabel#sectionHeading, QLabel#wordmark {font-size:24px; font-weight:600}
QLabel#queueHdr, QLabel#indicator {color:@accent; font:12px "Liberation Mono"; letter-spacing:1px}
QWidget#playerControls QPushButton {padding:8px; font-size:14px}
QWidget#playerControls QLabel {font:12px "Liberation Mono"; color:#b3b3b6}
QLineEdit, QTextEdit, QPlainTextEdit, QDoubleSpinBox, QComboBox {
 background:#101113; border:1px solid #66676a; border-radius:9px; padding:8px 12px}
QPushButton {background:#292a2e; border:1px solid #414246; border-top-color:#515256;
 border-radius:9px; padding:8px 12px; font-weight:500}
QPushButton:hover, QPushButton#viewToggle[active="true"] {background:#393a3e; border-color:@accent}
QPushButton#crumbBtn {background:transparent; border-color:transparent; color:#b3b3b6; padding:4px}
QPushButton#crumbBtn:hover {color:@accent}
QPushButton#btnGold, QPushButton#primario, QPushButton#btnPlay {
 background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 @shine,stop:1 @accent);
 color:#111315; border-color:@shine; border-bottom:3px solid #696a6b; font-weight:600}
QPushButton#btnGold:hover, QPushButton#primario:hover, QPushButton#btnPlay:hover {background:@shine}
QPushButton:pressed, QPushButton#btnGold:pressed, QPushButton#primario:pressed, QPushButton#btnPlay:pressed {
 padding-top:9px; padding-bottom:7px; border-bottom-width:1px}
QPushButton:disabled {color:#aaa; background:#303135}
QFrame#posterCard, QFrame#mediaCard, QFrame#queueCard, QFrame#queueCardActive {
 background:#1c1d20; border:1px solid #404145; border-radius:12px}
QFrame#episodeRow {background:#1c1d20; border-bottom:1px solid #393a3d}
QFrame#posterCard:hover, QFrame#mediaCard:hover, QFrame#queueCard:hover,
QFrame#queueCardActive, QFrame#episodeRow:hover {background:#303135; border-color:@accent}
QLabel#cardTitle {padding:0 8px; font-weight:600; font-size:14px}
QLabel#cardSub {padding:0 8px; font-size:12px; color:#b3b3b6}
QProgressBar#cardBar {background:#48494c; border:none}
QProgressBar#cardBar::chunk, QSlider::sub-page:horizontal {background:@accent}
QSlider:horizontal {min-height:24px}
QSlider::groove:horizontal {height:5px; background:#77787b; border-radius:2px}
QSlider::handle:horizontal {width:17px; margin:-6px 0; border-radius:8px; background:@accent}
QScrollBar:vertical {width:10px; background:transparent}
QScrollBar:horizontal {height:10px; background:transparent}
QScrollBar::handle {background:#757679; border-radius:5px; min-height:24px; min-width:24px}
QScrollBar::handle:hover {background:@accent}
QScrollBar::add-line, QScrollBar::sub-line {width:0; height:0}
QFrame#mediaCard:focus, QFrame#posterCard:focus, QFrame#episodeRow:focus,
QFrame#queueCard:focus, QFrame#queueCardActive:focus,
QPushButton:focus, QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus,
QComboBox:focus, QDoubleSpinBox:focus, QSlider:focus, QCheckBox:focus,
QPushButton#crumbBtn:focus, QPushButton#btnPlay:focus, QPushButton#primario:focus, QPushButton#btnGold:focus {
 border:2px solid @accent; outline:none}
"""


class FloatingFrame(QWidget):
    """Moldura translúcida com margem para a sombra e o redimensionamento."""
    margin = 12

    def __init__(self, host=None):
        super().__init__(host)
        app = QApplication.instance()
        if not hasattr(app, "fosforo_focus"):
            app.fosforo_focus = ButtonFocus(app)
            app.installEventFilter(app.fosforo_focus)
        if host is not None:
            host.setProperty("floating", True)
            host.setWindowFlag(Qt.WindowType.FramelessWindowHint)
            host.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            host.installEventFilter(self)
        self.setMouseTracking(True)

    def controls(self):
        host = self.window()
        box = QWidget(self)
        row = QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        for symbol, name, action in (("−", "Minimizar", host.showMinimized),
                                     ("□", "Maximizar", self.toggle_size),
                                     ("×", "Fechar", host.close)):
            button = QPushButton(symbol)
            button.setObjectName("windowControl")
            button.setFixedSize(28, 28)
            button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            button.setAccessibleName(name)
            button.setToolTip(name)
            button.clicked.connect(action)
            row.addWidget(button)
            if name == "Maximizar":
                self.max_button = button
        box.setFixedSize(row.sizeHint())
        return box

    def toggle_size(self):
        host = self.window()
        if host.isMaximized():
            host.showNormal()
        else:
            host.showMaximized()

    def eventFilter(self, host, event):
        if event.type() == QEvent.Type.WindowStateChange and hasattr(self, "max_button"):
            maximized = host.isMaximized()
            label = "Restaurar" if maximized else "Maximizar"
            self.max_button.setText("❐" if maximized else "□")
            self.max_button.setAccessibleName(label)
            self.max_button.setToolTip(label)
            m = 0 if maximized or host.isFullScreen() else self.margin
            self.layout().setContentsMargins(m, m, m, m)
            self.update()
        return super().eventFilter(host, event)

    def mouseDoubleClickEvent(self, event):
        if (hasattr(self, "max_button") and event.button() == Qt.MouseButton.LeftButton
                and event.position().y() < 84 and not self.window().isFullScreen()):
            self.toggle_size()
            return
        super().mouseDoubleClickEvent(event)

    def paintEvent(self, event):
        if self.window().isFullScreen() or self.window().isMaximized():
            with QPainter(self) as p:
                p.fillRect(self.rect(), QColor("#101113"))
            return
        m = self.margin
        rect = QRectF(self.rect()).adjusted(m, m, -m, -m)
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            for i in range(m - 3, 0, -1):
                p.setBrush(QColor(0, 0, 0, 3 + (m-i)*2))
                p.drawRoundedRect(rect.adjusted(-i, 2-i, i, 2+i), 20+i, 20+i)
            p.setPen(QColor("#38393c"))
            p.setBrush(QColor("#101113"))
            p.drawRoundedRect(rect.adjusted(.5, .5, -.5, -.5), 20, 20)

    def edges(self, point):
        edges = Qt.Edge(0)
        if self.window().isMaximized() or self.window().isFullScreen():
            return edges
        if point.x() < self.margin:
            edges |= Qt.Edge.LeftEdge
        elif point.x() >= self.width() - self.margin:
            edges |= Qt.Edge.RightEdge
        if point.y() < self.margin:
            edges |= Qt.Edge.TopEdge
        elif point.y() >= self.height() - self.margin:
            edges |= Qt.Edge.BottomEdge
        return edges

    def mouseMoveEvent(self, event):
        edges = self.edges(event.position())
        horizontal = edges & (Qt.Edge.LeftEdge | Qt.Edge.RightEdge)
        vertical = edges & (Qt.Edge.TopEdge | Qt.Edge.BottomEdge)
        if horizontal and vertical:
            diagonal = bool(edges & Qt.Edge.LeftEdge) == bool(edges & Qt.Edge.TopEdge)
            self.setCursor(Qt.CursorShape.SizeFDiagCursor if diagonal else Qt.CursorShape.SizeBDiagCursor)
        elif horizontal:
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        elif vertical:
            self.setCursor(Qt.CursorShape.SizeVerCursor)
        else:
            self.unsetCursor()

    def leaveEvent(self, event):
        self.unsetCursor()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and not self.window().isFullScreen():
            handle = self.window().windowHandle()
            edges = self.edges(event.position())
            if edges:
                handle.startSystemResize(edges)
            else:
                handle.startSystemMove()
            return
        super().mousePressEvent(event)

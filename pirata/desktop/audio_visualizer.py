"""Apresentação dos níveis de áudio. Os temas escolhem somente o desenho das barras."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import math

from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget


@dataclass(frozen=True)
class SegmentedDisplay:
    background: str
    border: str
    unlit: str
    low: str
    middle: str
    high: str
    rim: str | None = None


SEGMENTED_DISPLAYS = {
    "winamp": SegmentedDisplay(
        background="#000000", border="#3c4256", unlit="#0c1c0c",
        low="#00e800", middle="#f0d000", high="#f03020",
    ),
    "grafite": SegmentedDisplay(
        background="#101213", border="#090b0c", unlit="#22282a",
        low="#879aa5", middle="#c8ab7e", high="#e09358", rim="#515659",
    ),
}


class WaveformBars(QWidget):
    """Anima o mesmo nível de reprodução em qualquer estilo."""

    def __init__(self, *, read_level: Callable[[], float], count: int = 34, parent: QWidget | None = None):
        super().__init__(parent)
        self._bars = [0.0] * count
        self._weights = [
            0.54 + 0.36 * math.sin(math.pi * (i + 0.5) / count) + 0.10 * math.cos(i * 0.85)
            for i in range(count)
        ]
        self._display: SegmentedDisplay | None = None
        self._read_level = read_level
        self.setFixedHeight(36)

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)

    def set_accent(self, accent: str) -> None:
        self._display = SegmentedDisplay(
            background="#101113", border="#414246", unlit="#292a2e",
            low=accent, middle=accent, high="#f5f3ed", rim="#515256",
        )
        self.update()

    def set_theme(self, theme: str) -> None:
        self._display = SEGMENTED_DISPLAYS.get(theme)
        self.update()

    def set_playing(self, playing: bool) -> None:
        if playing:
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()
            self._bars[:] = [0.0] * len(self._bars)
            self.update()

    def _tick(self) -> None:
        level = self._read_level()
        for i, weight in enumerate(self._weights):
            value = self._bars[i]
            target = level * weight
            self._bars[i] += (target - value) * (0.82 if target > value else 0.42)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        w, h = self.width(), self.height()
        count = len(self._bars)
        gap = 4
        bar_w = max(3, (w - gap * (count - 1)) // count)
        stride = bar_w + gap
        x0 = max(0, (w - (count * stride - gap)) // 2)

        if self._display is not None:
            self._paint_segments(painter, self._display, x0, stride, bar_w)
            return

        color_hi = QColor("#2bb8c6")
        color_dim = QColor("#185a63")
        for i, value in enumerate(self._bars):
            height = max(3, int(value * (h - 4)))
            painter.fillRect(x0 + i * stride, h - height, bar_w, height, color_hi if value > 0.14 else color_dim)

    def _paint_segments(self, painter: QPainter, display: SegmentedDisplay,
                        x0: int, stride: int, bar_w: int) -> None:
        w, h = self.width(), self.height()
        painter.fillRect(self.rect(), QColor(display.background))
        painter.setPen(QColor(display.border))
        painter.drawRect(0, 0, w - 1, h - 1)
        if display.rim:
            painter.setPen(QColor(display.rim))
            painter.drawLine(1, h - 1, w - 2, h - 1)
            painter.drawLine(w - 1, 1, w - 1, h - 2)

        step = 4
        rows = max(1, (h - 6) // step)
        unlit = QColor(display.unlit)
        colors = [
            QColor(display.high if (row + 1) / rows > 0.8
                   else display.middle if (row + 1) / rows > 0.52 else display.low)
            for row in range(rows)
        ]
        for i, value in enumerate(self._bars):
            lit = round(value * rows)
            x = x0 + i * stride
            for row, color in enumerate(colors):
                painter.fillRect(x, h - 2 - (row + 1) * step, bar_w, 3, color if row < lit else unlit)

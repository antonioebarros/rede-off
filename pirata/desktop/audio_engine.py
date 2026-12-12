"""Motor de áudio libmpv e visualizador de barras ciano estilo Amberol."""
from __future__ import annotations

import math
import random
import mpv
from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget


class WaveformBars(QWidget):
    """Visualizador de barras ciano estilo Amberol."""

    def __init__(self, count: int = 34, parent: QWidget | None = None):
        super().__init__(parent)
        self._count = count
        self._bars = [0.08] * count
        self._targets = [0.08] * count
        self._phase = 0.0
        self._playing = False
        self._winamp = False
        self.setFixedHeight(36)

        self._timer = QTimer(self)
        self._timer.setInterval(65)
        self._timer.timeout.connect(self._tick)

    def set_winamp_mode(self, enabled: bool) -> None:
        self._winamp = bool(enabled)
        self.update()

    def set_playing(self, playing: bool) -> None:
        self._playing = playing
        if playing:
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()
            self._bars = [0.08] * self._count
            self.update()

    def _tick(self) -> None:
        self._phase += 0.35
        for i in range(self._count):
            env = 0.35 + 0.65 * math.sin(math.pi * (i + 0.5) / self._count)
            wave = 0.5 + 0.5 * math.sin(self._phase + i * 0.45)
            jitter = random.uniform(0.15, 0.95)
            self._targets[i] = max(0.08, min(1.0, env * (0.45 * wave + 0.55 * jitter)))
            self._bars[i] += (self._targets[i] - self._bars[i]) * 0.45
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        w = self.width()
        h = self.height()
        gap = 4
        bar_w = max(3, (w - gap * (self._count - 1)) // self._count)
        total_w = self._count * bar_w + (self._count - 1) * gap
        x0 = max(0, (w - total_w) // 2)

        if self._winamp:
            painter.fillRect(0, 0, w, h, QColor("#000000"))
            painter.setPen(QColor("#3c4256"))
            painter.drawRect(0, 0, w - 1, h - 1)
            seg_h = 3
            seg_gap = 1
            step = seg_h + seg_gap
            max_segs = max(1, (h - 6) // step)
            for i, val in enumerate(self._bars):
                lit = max(1, int(round(val * max_segs)))
                x = x0 + i * (bar_w + gap)
                for s in range(max_segs):
                    y = h - 3 - (s + 1) * step + seg_gap
                    if s < lit:
                        ratio = (s + 1) / max_segs
                        if ratio > 0.8:
                            col = QColor("#f03020")
                        elif ratio > 0.52:
                            col = QColor("#f0d000")
                        else:
                            col = QColor("#00e800")
                    else:
                        col = QColor("#0c1c0c")
                    painter.fillRect(x, y, bar_w, seg_h, col)
            return

        color_hi = QColor("#2bb8c6")
        color_dim = QColor("#185a63")

        for i, val in enumerate(self._bars):
            bh = max(3, int(val * (h - 4)))
            x = x0 + i * (bar_w + gap)
            y = h - bh
            painter.fillRect(x, y, bar_w, bh, color_hi if val > 0.14 else color_dim)


class MpvAudioEngine(QObject):
    """Wrapper Qt para reprodução de áudio via libmpv."""

    position_changed = Signal(float, float)
    paused_changed = Signal(bool)
    eof_reached = Signal()
    playback_failed = Signal()

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._duration = 0.0
        self._position = 0.0
        self._ignore_eof = False

        self.mpv = mpv.MPV(
            vid="no",
            audio_display="no",
            keep_open="no",
            ytdl=False,
        )

        @self.mpv.property_observer("time-pos")
        def _on_time(_name, val):
            if val is not None:
                self._position = float(val)
                self.position_changed.emit(self._position, self._duration)

        @self.mpv.property_observer("duration")
        def _on_dur(_name, val):
            if val is not None:
                self._duration = float(val)
                self.position_changed.emit(self._position, self._duration)

        @self.mpv.property_observer("pause")
        def _on_pause(_name, val):
            if val is not None:
                self.paused_changed.emit(bool(val))

        @self.mpv.event_callback("end-file")
        def _on_end(event):
            if self._ignore_eof:
                return
            try:
                reason = event.data.reason
            except Exception:
                reason = None
            if reason == 0:  # EOF natural
                self.eof_reached.emit()
            elif reason == 4:
                self.playback_failed.emit()

    def play_url(self, url: str, cookie_header: str = "") -> None:
        self._ignore_eof = True
        self._duration = 0.0
        self._position = 0.0
        try:
            self.mpv["http-header-fields"] = [f"Cookie: {cookie_header}"] if cookie_header else []
        except Exception:
            pass
        self._ignore_eof = False
        self.mpv.pause = False
        self.mpv.play(url)

    def toggle_pause(self) -> None:
        self.mpv.pause = not bool(self.mpv.pause)

    def seek(self, seconds: float) -> None:
        try:
            self.mpv.seek(seconds, reference="relative")
        except Exception:
            pass

    def seek_abs(self, seconds: float) -> None:
        try:
            self.mpv.seek(max(0.0, seconds), reference="absolute")
        except Exception:
            pass

    def set_volume(self, vol: int) -> None:
        self.mpv.volume = max(0, min(100, vol))

    def toggle_mute(self) -> bool:
        self.mpv.mute = not bool(self.mpv.mute)
        return bool(self.mpv.mute)

    def set_speed(self, speed: float) -> None:
        self.mpv.speed = speed

    def stop(self) -> None:
        self._ignore_eof = True
        try:
            self.mpv.command("stop")
        except Exception:
            pass

    def shutdown(self) -> None:
        self._ignore_eof = True
        try:
            self.mpv.terminate()
        except Exception:
            pass

"""Widget de reprodução de vídeo nativo usando libmpv (python-mpv) + PySide6."""
from __future__ import annotations

import locale
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

# Garante LC_NUMERIC=C exigido pelo libmpv em sistemas pt_BR
locale.setlocale(locale.LC_NUMERIC, "C")
import mpv  # noqa: E402


def fmt_time(seconds: float) -> str:
    total = max(0, int(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


class VideoSurface(QWidget):
    clicked = Signal()
    double_clicked = Signal()
    wheel_delta = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_NativeWindow, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DontCreateNativeAncestors, True)
        self.setStyleSheet("background-color: #000000;")
        self._press_position = None
        self._click_timer = QTimer(self)
        self._click_timer.setSingleShot(True)
        self._click_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._click_timer.timeout.connect(self.clicked.emit)

    def cancel_click(self) -> None:
        self._press_position = None
        self._click_timer.stop()

    def schedule_click(self) -> None:
        # Aguarda a janela de um possível clique duplo antes de alterar a pausa.
        self._click_timer.start(QApplication.doubleClickInterval())

    def complete_double_click(self) -> None:
        self.cancel_click()
        self.double_clicked.emit()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_position = event.position()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            position, self._press_position = self._press_position, None
            if (position is not None and self.rect().contains(event.position().toPoint())
                    and (event.position() - position).manhattanLength() < QApplication.startDragDistance()):
                self.schedule_click()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.complete_double_click()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def wheelEvent(self, event):
        dy = event.angleDelta().y()
        if dy:
            self.wheel_delta.emit(1 if dy > 0 else -1)
        super().wheelEvent(event)


class VideoStage(QWidget):
    """Encaixa a superfície vertical no espaço do player, sem alterar a janela."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("videoStage")
        self.setStyleSheet("QWidget#videoStage { background-color: #000; }")
        self.surface = VideoSurface(self)
        self._portrait_aspect: float | None = None

    def set_video_aspect(self, aspect: float | None) -> None:
        self._portrait_aspect = aspect if aspect is not None and 0 < aspect < 1 else None
        self._fit_surface()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_surface()

    def _fit_surface(self) -> None:
        width, height = self.width(), self.height()
        if self._portrait_aspect is not None and width > 0 and height > 0:
            height = min(height, max(1, round(width / self._portrait_aspect)))
            width = min(width, max(1, round(height * self._portrait_aspect)))
        self.surface.setGeometry((self.width() - width) // 2, (self.height() - height) // 2, width, height)


class MpvPlayerWidget(QWidget):
    progress_tick = Signal(float, float)
    fullscreen_requested = Signal()
    toggle_queue_requested = Signal()
    prev_requested = Signal()
    next_requested = Signal()
    eof_reached = Signal()
    playback_failed = Signal()
    _tracks_dirty = Signal()
    _geometry_dirty = Signal()
    _eof_signal = Signal()
    _native_click = Signal()
    _native_double_click = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._player: mpv.MPV | None = None
        self._duration = 0.0
        self._position = 0.0
        self._seeking = False
        self._muted = False
        self._playback_id = 0

        self._tracks_dirty.connect(self._refresh_tracks)
        self._geometry_dirty.connect(self._refresh_video_aspect, Qt.ConnectionType.QueuedConnection)
        self._eof_signal.connect(self.eof_reached.emit)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._stage = VideoStage(self)
        self.surface = self._stage.surface
        self.surface.clicked.connect(self.toggle_pause)
        self.surface.double_clicked.connect(self.fullscreen_requested.emit)
        self.surface.wheel_delta.connect(self._on_wheel_volume)
        self._native_click.connect(self.surface.schedule_click, Qt.ConnectionType.QueuedConnection)
        self._native_double_click.connect(self.surface.complete_double_click, Qt.ConnectionType.QueuedConnection)
        layout.addWidget(self._stage, stretch=1)

        # Barra de controles
        self.controls = QWidget(self)
        self.controls.setObjectName("playerControls")
        ctrl_layout = QVBoxLayout(self.controls)
        ctrl_layout.setContentsMargins(14, 10, 14, 12)
        ctrl_layout.setSpacing(8)

        # Linha 1: Slider de tempo
        seek_row = QHBoxLayout()
        seek_row.setSpacing(10)
        self.lbl_pos = QLabel("00:00")
        self.lbl_pos.setMinimumWidth(60)
        self.slider_pos = QSlider(Qt.Orientation.Horizontal)
        self.slider_pos.setAccessibleName("Posição do vídeo")
        self.slider_pos.setRange(0, 1000)
        self.slider_pos.setCursor(Qt.CursorShape.PointingHandCursor)
        self.slider_pos.sliderPressed.connect(self._on_seek_start)
        self.slider_pos.sliderReleased.connect(self._on_seek_end)
        self.lbl_dur = QLabel("00:00")
        self.lbl_dur.setMinimumWidth(60)
        self.lbl_dur.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        seek_row.addWidget(self.lbl_pos)
        seek_row.addWidget(self.slider_pos, stretch=1)
        seek_row.addWidget(self.lbl_dur)
        ctrl_layout.addLayout(seek_row)

        # Linha 2: Botões + faixas + volume
        transport = QHBoxLayout()
        transport.setSpacing(6)

        self.btn_prev = QPushButton("⏮")
        self.btn_prev.setToolTip("Vídeo anterior")
        self.btn_prev.clicked.connect(self.prev_requested.emit)

        self.btn_back10 = QPushButton("-10s")
        self.btn_back10.clicked.connect(lambda: self.seek(-10))

        self.btn_play = QPushButton("⏸ Pausar")
        self.btn_play.setObjectName("btnPlay")
        self.btn_play.clicked.connect(self.toggle_pause)

        self.btn_fwd10 = QPushButton("+10s")
        self.btn_fwd10.clicked.connect(lambda: self.seek(10))

        self.btn_next = QPushButton("⏭")
        self.btn_next.setToolTip("Próximo vídeo")
        self.btn_next.clicked.connect(self.next_requested.emit)

        transport.addWidget(self.btn_prev)
        transport.addWidget(self.btn_back10)
        transport.addWidget(self.btn_play)
        transport.addWidget(self.btn_fwd10)
        transport.addWidget(self.btn_next)
        transport.addStretch(1)
        btn_row = QHBoxLayout()

        btn_row.addWidget(QLabel("Áudio:"))
        self.combo_audio = QComboBox()
        self.combo_audio.setMinimumWidth(80)
        self.combo_audio.setMaximumWidth(180)
        self.combo_audio.currentIndexChanged.connect(self._on_audio_changed)
        btn_row.addWidget(self.combo_audio)

        btn_row.addWidget(QLabel("Legenda:"))
        self.combo_sub = QComboBox()
        self.combo_sub.setMinimumWidth(80)
        self.combo_sub.setMaximumWidth(180)
        self.combo_sub.currentIndexChanged.connect(self._on_sub_changed)
        btn_row.addWidget(self.combo_sub)

        self.combo_speed = QComboBox()
        for spd in ["1.0x", "1.25x", "1.5x", "2.0x"]:
            self.combo_speed.addItem(spd, float(spd[:-1]))
        self.combo_speed.currentIndexChanged.connect(self._on_speed_changed)
        btn_row.addWidget(self.combo_speed)

        btn_row.addStretch(1)

        self.btn_mute = QPushButton("Som")
        self.btn_mute.setToolTip("Silenciar (M)")
        self.btn_mute.clicked.connect(self.toggle_mute)
        self.slider_vol = QSlider(Qt.Orientation.Horizontal)
        self.slider_vol.setAccessibleName("Volume")
        self.slider_vol.setRange(0, 100)
        self.slider_vol.setValue(100)
        self.slider_vol.setFixedWidth(84)
        self.slider_vol.setCursor(Qt.CursorShape.PointingHandCursor)
        self.slider_vol.valueChanged.connect(self._on_volume_changed)

        self.btn_queue = QPushButton("☰ Fila")
        self.btn_queue.setToolTip("Mostrar ou ocultar fila de vídeos")
        self.btn_queue.clicked.connect(self.toggle_queue_requested.emit)

        self.btn_full = QPushButton("⛶ Tela cheia")
        self.btn_full.setToolTip("Tela cheia (F)")
        self.btn_full.clicked.connect(self.fullscreen_requested.emit)

        ctrl_layout.addLayout(transport)
        transport.addWidget(self.btn_mute)
        transport.addWidget(self.slider_vol)
        transport.addWidget(self.btn_queue)
        transport.addWidget(self.btn_full)
        ctrl_layout.addLayout(btn_row)

        layout.addWidget(self.controls)

        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(500)
        self._poll_timer.timeout.connect(self._poll_state)

    def _ensure_player(self) -> mpv.MPV:
        if self._player is None:
            locale.setlocale(locale.LC_NUMERIC, "C")
            self._player = mpv.MPV(
                wid=str(int(self.surface.winId())),
                hwdec="auto-safe",
                keep_open="yes",
                ytdl=False,
                input_default_bindings=False,
                input_vo_keyboard=False,
                input_doubleclick_time=min(1000, QApplication.doubleClickInterval()),
            )
            self._player.volume = self.slider_vol.value()

            # No X11, a janela nativa de vídeo recebe seus próprios eventos de mouse.
            @self._player.on_key_press("MBTN_LEFT")
            def _on_video_click():
                self._native_click.emit()

            @self._player.on_key_press("MBTN_LEFT_DBL")
            def _on_video_double_click():
                self._native_double_click.emit()

            @self._player.event_callback("file-loaded")
            def _on_loaded(_event):
                self._tracks_dirty.emit()

            @self._player.event_callback("video-reconfig")
            def _on_video_reconfig(_event):
                self._geometry_dirty.emit()

            @self._player.event_callback("end-file")
            def _on_end(event):
                if event.data.reason == 0:
                    self._eof_signal.emit()
                elif event.data.reason == 4:
                    self.playback_failed.emit()

        return self._player

    def play_url(self, url: str, start_pos: float = 0.0, external_subs: list[dict] | None = None,
                 *, advance_at_end: bool = False) -> None:
        self.surface.cancel_click()
        self._stage.set_video_aspect(None)
        self._playback_id += 1
        playback_id = self._playback_id
        player = self._ensure_player()
        self._duration = 0.0
        self._position = 0.0
        self.combo_audio.blockSignals(True)
        self.combo_sub.blockSignals(True)
        self.combo_audio.clear()
        self.combo_sub.clear()
        self.combo_audio.blockSignals(False)
        self.combo_sub.blockSignals(False)

        player.start = f"+{int(start_pos)}" if start_pos >= 5 else "none"
        if advance_at_end:
            player.loadfile(url, keep_open="no")
        else:
            player.play(url)
        player.pause = False
        self.btn_play.setText("⏸ Pausar")

        if external_subs:
            def _add_subs():
                if playback_id != self._playback_id:
                    return
                for s in external_subs:
                    try:
                        player.sub_add(s["url"], "auto", s.get("label") or "Externa", s.get("lang") or "")
                    except Exception:
                        pass
                self._refresh_tracks()
            QTimer.singleShot(600, _add_subs)

        self._poll_timer.start()

    def _refresh_video_aspect(self) -> None:
        if self._player is None:
            return
        try:
            width = self._player.dwidth
            height = self._player.dheight
            rotation = getattr(self._player, "video-out-params/rotate") or 0
        except (AttributeError, RuntimeError):
            return
        if not width or not height:
            self._stage.set_video_aspect(None)
            return
        if rotation % 180:
            width, height = height, width
        self._stage.set_video_aspect(width / height)

    def _refresh_tracks(self) -> None:
        if not self._player:
            return
        try:
            tracks = self._player.track_list or []
        except Exception:
            return

        self.combo_audio.blockSignals(True)
        self.combo_sub.blockSignals(True)
        self.combo_audio.clear()
        self.combo_sub.clear()
        self.combo_sub.addItem("Desativada", "no")

        for tr in tracks:
            ttype = tr.get("type")
            tid = tr.get("id")
            lang = tr.get("lang") or ""
            title = tr.get("title") or ""
            label = " · ".join(p for p in [title, lang.upper() if lang else ""] if p) or f"Faixa {tid}"
            if ttype == "audio":
                self.combo_audio.addItem(label, tid)
                if tr.get("selected"):
                    self.combo_audio.setCurrentIndex(self.combo_audio.count() - 1)
            elif ttype == "sub":
                self.combo_sub.addItem(label, tid)
                if tr.get("selected"):
                    self.combo_sub.setCurrentIndex(self.combo_sub.count() - 1)

        if self.combo_audio.count() == 0:
            self.combo_audio.addItem("Padrão", "auto")

        self.combo_audio.blockSignals(False)
        self.combo_sub.blockSignals(False)

    def _poll_state(self) -> None:
        if not self._player:
            return
        try:
            pos = float(self._player.time_pos or 0.0)
            dur = float(self._player.duration or 0.0)
            paused = bool(self._player.pause)
        except Exception:
            return

        self._position = pos
        self._duration = dur
        self.lbl_pos.setText(fmt_time(pos))
        self.lbl_dur.setText(fmt_time(dur))
        self.btn_play.setText("▶ Tocar" if paused else "⏸ Pausar")

        if not self._seeking and dur > 0:
            self.slider_pos.blockSignals(True)
            self.slider_pos.setValue(int(min(max(pos / dur, 0.0), 1.0) * 1000))
            self.slider_pos.blockSignals(False)

        if dur > 0:
            self.progress_tick.emit(pos, dur)

    def current_progress(self) -> tuple[float, float]:
        return self._position, self._duration

    def _show_osd(self, text: str) -> None:
        if not self._player:
            return
        try:
            self._player.show_text(text, 1400)
        except Exception:
            pass

    def _on_wheel_volume(self, step: int) -> None:
        novo = max(0, min(100, self.slider_vol.value() + step * 5))
        self.slider_vol.setValue(novo)
        self._show_osd(f"Volume: {novo}%")

    def toggle_pause(self) -> None:
        if not self._player:
            return
        paused = not bool(self._player.pause)
        self._player.pause = paused
        self._show_osd("Pausado" if paused else "Reproduzindo")
        self._poll_state()

    def seek(self, seconds: float, relative: bool = True) -> None:
        if not self._player:
            return
        try:
            self._player.seek(seconds, "relative" if relative else "absolute")
            if relative:
                sinal = "+" if seconds >= 0 else ""
                self._show_osd(f"{sinal}{int(seconds)}s")
        except Exception:
            pass

    def toggle_mute(self) -> None:
        if not self._player:
            return
        self._muted = not self._muted
        self._player.mute = self._muted
        self.btn_mute.setText("Mudo" if self._muted else "Som")
        self._show_osd("Mudo" if self._muted else f"Volume: {self.slider_vol.value()}%")

    def _on_volume_changed(self, val: int) -> None:
        if self._player:
            self._player.volume = val

    def _on_speed_changed(self, idx: int) -> None:
        if self._player and idx >= 0:
            self._player.speed = float(self.combo_speed.itemData(idx) or 1.0)

    def _on_audio_changed(self, idx: int) -> None:
        if self._player and idx >= 0:
            self._player.aid = self.combo_audio.itemData(idx)

    def _on_sub_changed(self, idx: int) -> None:
        if self._player and idx >= 0:
            self._player.sid = self.combo_sub.itemData(idx)

    def _on_seek_start(self) -> None:
        self._seeking = True

    def _on_seek_end(self) -> None:
        self._seeking = False
        if self._player and self._duration > 0:
            target = (self.slider_pos.value() / 1000.0) * self._duration
            self.seek(target, relative=False)

    def stop(self) -> None:
        self.surface.cancel_click()
        self._stage.set_video_aspect(None)
        self._playback_id += 1
        self._poll_timer.stop()
        if self._player:
            try:
                self._player.command("stop")
            except Exception:
                pass

    def shutdown(self) -> None:
        self.surface.cancel_click()
        self._playback_id += 1
        self._poll_timer.stop()
        if self._player:
            try:
                self._player.terminate()
            except Exception:
                pass
            self._player = None

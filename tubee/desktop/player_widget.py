"""Widget de reprodução de vídeo nativo usando libmpv (python-mpv) + PySide6."""
from __future__ import annotations

import locale
from PySide6.QtCore import Qt, QTimer, Signal, QSize
from PySide6.QtGui import QActionGroup, QCursor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication,
    QMenu,
    QStyle,
    QStyleOptionSlider,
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


class Timeline(QSlider):
    """Clique e arraste usam a mesma escala da alça do tema ativo."""

    def __init__(self):
        super().__init__(Qt.Orientation.Horizontal)
        self.setFixedHeight(24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def _update_position(self, event):
        opt = QStyleOptionSlider()
        self.initStyleOption(opt)
        handle = self.style().subControlRect(
            QStyle.ComplexControl.CC_Slider, opt, QStyle.SubControl.SC_SliderHandle, self)
        span = max(1, self.width() - handle.width())
        x = round(2 * event.position().x()) - handle.width()
        self.setSliderPosition(QStyle.sliderValueFromPosition(
            self.minimum(), self.maximum(), x, 2 * span, opt.upsideDown))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setSliderDown(True)
            self._update_position(event)
            event.accept()
        else:
            event.ignore()

    def mouseMoveEvent(self, event):
        if self.isSliderDown():
            self._update_position(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.isSliderDown():
            self._update_position(event)
            self.setSliderDown(False)


# Traços em uma grade de 24 px para manter os ícones independentes das fontes.
ICONS = {
    "prev": "M5 5v14 M19 5L8 12l11 7Z",
    "next": "M19 5v14 M5 5l11 7-11 7Z",
    "play": "M6 4l13 8-13 8Z",
    "pause": "M8 5v14 M16 5v14",
    "volume": "M3 9h4l5-4v14l-5-4H3Z M16 9q3 3 0 6 M19 6q6 6 0 12",
    "mute": "M3 9h4l5-4v14l-5-4H3Z M16 9l6 6 M22 9l-6 6",
    "tracks": "M3 10v4 M7 6v12 M12 3v18 M17 7v10 M21 10v4",
    "subs": "M2 5h20v14H2Z M6 12h4 M14 12h4 M6 15h12",
    "queue": "M4 6h16 M4 12h16 M4 18h9 M17 15l4 3-4 3Z",
    "window": "M2 5h20v14H2Z",
    "restore": "M2 5h20v14H2Z M2 9h20",
    "full": "M4 9V4h5 M15 4h5v5 M4 15v5h5 M15 20h5v-5",
    "up": "M5 13l7-7 7 7 M12 6v13",
    "down": "M5 11l7 7 7-7 M12 18V5",
}


def set_symbol(button, symbol, label):
    if button.toolTip() == label:
        return
    color = "#111315" if symbol in ("play", "pause") else "#e1e3e3"
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
           f'<path d="{ICONS[symbol]}" fill="none" stroke="{color}" stroke-width="2" '
           'stroke-linecap="round" stroke-linejoin="round"/></svg>')
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(svg.encode()).render(painter)
    painter.end()
    button.setIcon(QIcon(pixmap))
    button.setAccessibleName(label)
    button.setToolTip(label)


def control(symbol, label, action):
    button = QPushButton()
    button.setFixedSize(36, 36)
    button.setIconSize(QSize(20, 20))
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    set_symbol(button, symbol, label)
    if action:
        button.clicked.connect(action)
    return button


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
            if isinstance(self.parent(), VideoStage) and self.parent().start_drag(event.globalPosition().toPoint()):
                return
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
        self.drag_frame = None
        self.setObjectName("videoStage")
        self.setStyleSheet("QWidget#videoStage { background-color: #000; }")
        self.surface = VideoSurface(self)
        self._portrait_aspect: float | None = None

    fitted = Signal()

    def start_drag(self, global_pos, native=False):
        host = self.window()
        if host.isFullScreen() or not 0 <= host.mapFromGlobal(global_pos).y() < 36:
            return False
        return self.drag_frame is not None and self.drag_frame.begin_drag(global_pos, native)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.start_drag(event.globalPosition().toPoint()):
            return
        event.accept()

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
        self.fitted.emit()


class MpvPlayerWidget(QWidget):
    progress_tick = Signal(float, float)
    portrait_changed = Signal(bool)
    window_requested = Signal()
    fullscreen_requested = Signal()
    toggle_queue_requested = Signal()
    prev_requested = Signal()
    next_requested = Signal()
    eof_reached = Signal()
    playback_failed = Signal()
    _tracks_dirty = Signal()
    _geometry_dirty = Signal()
    _eof_signal = Signal()
    _native_click = Signal(str)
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
        self._tracks_dirty.connect(self._refresh_video_aspect)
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
        self._native_click.connect(self._native_press, Qt.ConnectionType.QueuedConnection)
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
        self.slider_pos = Timeline()
        self.slider_pos.setAccessibleName("Posição do vídeo")
        self.slider_pos.setRange(0, 100000)
        self.slider_pos.setSingleStep(500)
        self.slider_pos.setPageStep(5000)
        self.slider_pos.sliderPressed.connect(self._on_seek_start)
        self.slider_pos.sliderReleased.connect(self._on_seek_end)
        self.slider_pos.valueChanged.connect(self._seek_by_key)
        self.lbl_dur = QLabel("00:00")
        self.lbl_dur.setMinimumWidth(60)
        self.lbl_dur.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        seek_row.addWidget(self.lbl_pos)
        seek_row.addWidget(self.slider_pos, stretch=1)
        seek_row.addWidget(self.lbl_dur)
        ctrl_layout.addLayout(seek_row)

        self.slider_pos.sliderMoved.connect(
            lambda value: self.lbl_pos.setText(fmt_time(value * self._duration / self.slider_pos.maximum())))
        transport = QHBoxLayout()
        transport.setSpacing(6)
        ctrl_layout.addLayout(transport)
        self.btn_prev = control("prev", "Vídeo anterior", self.prev_requested.emit)
        self.btn_next = control("next", "Próximo vídeo", self.next_requested.emit)
        self.btn_play = control("play", "Tocar (Espaço)", self.toggle_pause)
        self.btn_play.setObjectName("primaryPlayback")
        self.btn_play.setFixedSize(64, 40)
        transport.addStretch()
        transport.addWidget(self.btn_prev)
        for seconds in (-10, 10):
            if seconds > 0:
                transport.addWidget(self.btn_play)
            skip = QPushButton("↶ 10 s" if seconds < 0 else "10 s ↷")
            skip.setFixedSize(56, 36)
            skip.setCursor(Qt.CursorShape.PointingHandCursor)
            skip.setToolTip("Voltar 10 segundos" if seconds < 0 else "Avançar 10 segundos")
            skip.clicked.connect(lambda checked=False, delta=seconds: self.seek(delta))
            transport.addWidget(skip)
        transport.addWidget(self.btn_next)
        transport.addStretch()

        tools = QHBoxLayout()
        tools.setSpacing(4)
        ctrl_layout.addLayout(tools)
        self.btn_mute = control("volume", "Silenciar (M)", self.toggle_mute)
        self.slider_vol = Timeline()
        self.slider_vol.setAccessibleName("Volume")
        self.slider_vol.setRange(0, 100)
        self.slider_vol.setValue(100)
        self.slider_vol.setFixedWidth(96)
        self.slider_vol.valueChanged.connect(self._on_volume_changed)
        tools.addWidget(self.btn_mute)
        tools.addWidget(self.slider_vol)
        tools.addStretch()

        self.speed = QPushButton("1×")
        self.speed.setFixedSize(56, 36)
        self.speed.setToolTip("Velocidade de reprodução")
        self.speed.setCursor(Qt.CursorShape.PointingHandCursor)
        speeds = QMenu(self.speed)
        self.speed.setMenu(speeds)
        for rate in (0.5, 0.75, 1, 1.25, 1.5, 2):
            speeds.addAction(f"{rate}×", lambda r=rate: self._set_speed(r))
        tools.addWidget(self.speed)
        self.audio_menu = QMenu(self.controls)
        self.sub_menu = QMenu(self.controls)
        for icon, title, menu in (("tracks", "Faixa de áudio", self.audio_menu),
                                  ("subs", "Legendas", self.sub_menu)):
            button = control(icon, title, None)
            button.setMenu(menu)
            tools.addWidget(button)
        self.btn_queue = control("queue", "Mostrar ou ocultar fila", self.toggle_queue_requested.emit)
        self.btn_window = control("window", "Preencher janela (J)", self.window_requested.emit)
        self.btn_full = control("full", "Tela cheia (F)", self.fullscreen_requested.emit)
        for button in (self.btn_queue, self.btn_window, self.btn_full):
            tools.addWidget(button)

        layout.addWidget(self.controls)
        self.controls.setAttribute(Qt.WidgetAttribute.WA_NativeWindow)
        self._overlay = False
        self._motion = QTimer(self)
        self._motion.setInterval(80)
        self._motion.timeout.connect(self._check_pointer)
        self._idle = QTimer(self)
        self._idle.setSingleShot(True)
        self._idle.timeout.connect(self._hide_controls)

        self._rail = QWidget(self._stage)
        rail = QVBoxLayout(self._rail)
        rail.setContentsMargins(0, 0, 0, 0)
        self._rail.setStyleSheet("""
            QWidget { background: transparent; }
            QPushButton { background: #292b30; border: none; border-radius: 18px; padding: 0; }
            QPushButton:hover { background: #484b51; }
        """)
        self._up = control("up", "Vídeo anterior (↑)", self.btn_prev.click)
        self._down = control("down", "Próximo vídeo (↓)", self.btn_next.click)
        rail.addWidget(self._up)
        rail.addWidget(self._down)
        self._rail.hide()
        self._portrait = False
        self._stage.fitted.connect(self._place_rail)

        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(500)
        self._poll_timer.timeout.connect(self._poll_state)

    def _place_rail(self):
        rect = self.surface.geometry()
        portrait = self._stage._portrait_aspect is not None
        if portrait != self._portrait:
            self._portrait = portrait
            self.portrait_changed.emit(portrait)
        self._up.setEnabled(self.btn_prev.isEnabled())
        self._down.setEnabled(self.btn_next.isEnabled())
        self._rail.adjustSize()
        self._rail.move(rect.right() + 12, rect.center().y() - self._rail.height() // 2)
        available = self._stage.width() - rect.right() > 52 and rect.height() > 100
        self._rail.setVisible(portrait and available and not self.controls.isHidden())
        self.btn_prev.setVisible(self._rail.isHidden())
        self.btn_next.setVisible(self._rail.isHidden())

    def set_overlay(self, enabled):
        self._overlay = enabled
        self.btn_queue.setVisible(not enabled)
        self.btn_window.setVisible(not self.window().isFullScreen())
        set_symbol(self.btn_window, "restore" if enabled else "window",
                   "Restaurar interface (J)" if enabled else "Preencher janela (J)")
        if enabled:
            self.layout().removeWidget(self.controls)
            self._cursor = QCursor.pos()
            self._motion.start()
            self._reveal_controls()
        else:
            self._motion.stop()
            self._idle.stop()
            self.layout().addWidget(self.controls)
            self.controls.show()
            self._place_rail()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._overlay:
            self._position_controls()

    def _position_controls(self):
        height = self.controls.sizeHint().height()
        self.controls.setGeometry(0, self.height() - height, self.width(), height)
        self.controls.raise_()

    def _check_pointer(self):
        # O mpv pode consumir os eventos de movimento na janela nativa.
        point = QCursor.pos()
        if point != self._cursor and self.rect().contains(self.mapFromGlobal(point)):
            self._reveal_controls()
        self._cursor = point

    def _reveal_controls(self):
        self.controls.show()
        self._place_rail()
        self._position_controls()
        self._idle.start(2300)

    def _hide_controls(self):
        if (self._seeking or self.slider_vol.isSliderDown() or QApplication.activePopupWidget()
                or self.controls.underMouse() or self._rail.underMouse()):
            self._idle.start(500)
            return
        self.controls.hide()
        self._rail.hide()

    def _native_press(self, state):
        if state == "u":
            if self._stage.drag_frame is not None:
                self._stage.drag_frame.end_drag()
        elif state == "d" and self._stage.start_drag(QCursor.pos(), native=True):
            self.surface.cancel_click()
        elif state in ("d", "p"):
            self.surface.schedule_click()

    def _ensure_player(self) -> mpv.MPV:
        if self._player is None:
            locale.setlocale(locale.LC_NUMERIC, "C")
            self._player = mpv.MPV(
                wid=str(int(self.surface.winId())),
                hwdec="auto-safe",
                keep_open="yes",
                ytdl=False,
                window_dragging=False,
                input_default_bindings=False,
                input_vo_keyboard=False,
                input_doubleclick_time=min(1000, QApplication.doubleClickInterval()),
            )
            self._player.volume = self.slider_vol.value()

            # No X11, a janela nativa de vídeo recebe seus próprios eventos de mouse.
            @self._player.key_binding("MBTN_LEFT")
            def _on_video_click(state, *_):
                self._native_click.emit(state[0])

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
        self._playback_id += 1
        playback_id = self._playback_id
        player = self._ensure_player()
        self._duration = 0.0
        self._position = 0.0
        self.audio_menu.clear()
        self.sub_menu.clear()
        self.slider_pos.setValue(0)

        player.start = f"+{int(start_pos)}" if start_pos >= 5 else "none"
        if advance_at_end:
            player.loadfile(url, keep_open="no")
        else:
            player.play(url)
        player.pause = False
        set_symbol(self.btn_play, "pause", "Pausar (Espaço)")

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

        for kind, menu, prop in (("audio", self.audio_menu, "aid"), ("sub", self.sub_menu, "sid")):
            menu.clear()
            options = [tr for tr in tracks if tr.get("type") == kind]
            if kind == "sub":
                options.insert(0, {"title": "Desativada", "id": "no",
                                   "selected": not any(t.get("selected") for t in options)})
            if not options:
                menu.addAction("Sem áudio").setEnabled(False)
                continue
            group = None
            for tr in options:
                tid = tr["id"]
                label = " · ".join(filter(None, (tr.get("title"), (tr.get("lang") or "").upper())))
                action = menu.addAction(label or f"Faixa {tid}")
                if group is None:
                    group = QActionGroup(action)
                group.addAction(action)
                action.setCheckable(True)
                action.setChecked(bool(tr.get("selected")))
                action.triggered.connect(lambda checked, key=prop, value=tid: setattr(self._player, key, value))

    def _poll_state(self) -> None:
        if not self._player:
            return
        try:
            pos = float(self._player.time_pos or 0.0)
            dur = float(self._player.duration or 0.0)
            ended = bool(self._player.eof_reached)
            paused = ended or bool(self._player.pause)
            if ended and dur:
                pos = dur
        except Exception:
            return

        self._position = pos
        self._duration = dur
        if not self._seeking:
            self.lbl_pos.setText(fmt_time(pos))
        self.lbl_dur.setText(fmt_time(dur))
        set_symbol(self.btn_play, "play" if paused else "pause",
                   "Reproduzir novamente" if ended else "Tocar (Espaço)" if paused else "Pausar (Espaço)")

        if not self._seeking and dur > 0:
            self.slider_pos.blockSignals(True)
            self.slider_pos.setValue(int(min(max(pos / dur, 0.0), 1.0) * self.slider_pos.maximum()))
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
        if self._player.eof_reached:
            self.seek(0, relative=False)
            paused = False
        else:
            paused = not bool(self._player.pause)
        self._player.pause = paused
        self._show_osd("Pausado" if paused else "Reproduzindo")
        self._poll_state()

    def seek(self, seconds: float, relative: bool = True) -> None:
        if not self._player:
            return
        try:
            self._player.seek(seconds, "relative" if relative else "absolute", "exact")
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
        set_symbol(self.btn_mute, "mute" if self._muted else "volume",
                   "Ativar som (M)" if self._muted else "Silenciar (M)")
        self._show_osd("Mudo" if self._muted else f"Volume: {self.slider_vol.value()}%")

    def _on_volume_changed(self, val: int) -> None:
        if self._player:
            self._player.volume = val

    def _set_speed(self, rate):
        if self._player:
            self._player.speed = rate
            self.speed.setText(f"{rate}×")

    def _seek_by_key(self, value):
        if not self._seeking and self._duration > 0:
            self.seek(value / self.slider_pos.maximum() * self._duration, relative=False)

    def _on_seek_start(self) -> None:
        self._seeking = True

    def _on_seek_end(self) -> None:
        self._seeking = False
        if self._player and self._duration > 0:
            target = (self.slider_pos.value() / self.slider_pos.maximum()) * self._duration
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

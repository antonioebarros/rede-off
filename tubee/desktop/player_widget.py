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


CONTROLS_QSS = """
QWidget#playerControls {
    background-color: #12161e;
    border-top: 1px solid #1e2532;
    color: #eaedf3;
    font-family: "Inter", "Noto Sans", "Cantarell", "Ubuntu", sans-serif;
}
QLabel {
    background: transparent;
    color: #8e97a8;
    font-size: 12px;
}
QPushButton {
    background-color: transparent;
    border: none;
    border-radius: 8px;
    padding: 6px 10px;
    color: #9ba5b7;
    font-size: 12.5px;
    font-weight: 500;
}
QPushButton:hover {
    background-color: #1c222e;
    color: #eaedf3;
}
QPushButton:pressed {
    background-color: #161b24;
}
QPushButton#btnPlay {
    background-color: #e0b33a;
    border: none;
    border-radius: 8px;
    color: #171205;
    font-weight: 700;
    min-width: 88px;
}
QPushButton#btnPlay:hover {
    background-color: #f2ca5b;
}
QComboBox {
    background-color: #161b24;
    border: 1px solid #242c3a;
    border-radius: 8px;
    padding: 5px 10px;
    color: #eaedf3;
    font-size: 12px;
}
QComboBox:hover {
    background-color: #1c222e;
}
QComboBox::drop-down {
    border: none;
    width: 20px;
}
QComboBox QAbstractItemView {
    background-color: #161b24;
    border: 1px solid #2a3345;
    color: #eaedf3;
    selection-background-color: #242d3d;
    selection-color: #f2ca5b;
}
QSlider::groove:horizontal {
    height: 4px;
    background: #242c3a;
    border-radius: 2px;
}
QSlider::sub-page:horizontal {
    background: #e0b33a;
    border-radius: 2px;
}
QSlider::handle:horizontal {
    background: #eaedf3;
    width: 12px;
    height: 12px;
    margin: -4px 0;
    border-radius: 6px;
}
QSlider::handle:horizontal:hover {
    background: #f2ca5b;
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 7px;
}
"""

CONTROLS_MPC_QSS = """
QWidget#playerControls {
    background-color: #242830;
    border-top: 1px solid #484f5e;
    color: #dfe3eb;
    font-family: "JetBrains Mono", "DejaVu Sans Mono", ui-monospace, monospace;
}
QLabel {
    background: #0e1014;
    color: #56d28b;
    border: 1px solid #3c4250;
    padding: 2px 5px;
    font-size: 11.5px;
}
QPushButton {
    background-color: #343a46;
    border: 1px solid #555d70;
    border-bottom-color: #12151a;
    border-right-color: #12151a;
    border-radius: 2px;
    padding: 5px 9px;
    color: #e4e7ee;
    font-size: 12px;
    font-weight: 600;
}
QPushButton:hover { background-color: #424958; }
QPushButton#btnPlay {
    background-color: #4eb87a;
    border: 1px solid #7fe0a6;
    border-bottom-color: #1c4e31;
    border-right-color: #1c4e31;
    color: #07190e;
    font-weight: 700;
    min-width: 88px;
}
QComboBox {
    background-color: #1a1d24;
    border: 1px solid #454c5c;
    border-radius: 2px;
    padding: 4px 8px;
    color: #dfe3eb;
    font-size: 11.5px;
}
QComboBox QAbstractItemView {
    background-color: #1a1d24;
    border: 1px solid #454c5c;
    color: #dfe3eb;
    selection-background-color: #2d4b3a;
    selection-color: #56d28b;
}
QSlider::groove:horizontal {
    height: 6px;
    background: #12151a;
    border: 1px solid #454c5c;
    border-radius: 1px;
}
QSlider::sub-page:horizontal { background: #4eb87a; }
QSlider::handle:horizontal {
    background: #cfd5e0;
    border: 1px solid #ffffff;
    border-bottom-color: #484f5e;
    border-right-color: #484f5e;
    width: 12px;
    height: 12px;
    margin: -4px 0;
    border-radius: 1px;
}
"""

CONTROLS_YT2007_QSS = """
QWidget#playerControls {
    background-color: #e6e6e6;
    border-top: 1px solid #bdbdbd;
    color: #222222;
    font-family: "Arial", "Liberation Sans", sans-serif;
}
QLabel {
    background: transparent;
    color: #444444;
    font-size: 12px;
    font-weight: 600;
}
QPushButton {
    background-color: #f4f4f4;
    border: 1px solid #c2c2c2;
    border-radius: 3px;
    padding: 5px 10px;
    color: #222222;
    font-size: 12px;
    font-weight: 600;
}
QPushButton:hover { background-color: #ffffff; border-color: #999999; }
QPushButton#btnPlay {
    background-color: #e62117;
    border: 1px solid #b8150d;
    border-radius: 3px;
    color: #ffffff;
    font-weight: 700;
    min-width: 88px;
}
QPushButton#btnPlay:hover { background-color: #ff2e24; }
QComboBox {
    background-color: #ffffff;
    border: 1px solid #c2c2c2;
    border-radius: 3px;
    padding: 4px 8px;
    color: #222222;
    font-size: 12px;
}
QComboBox QAbstractItemView {
    background-color: #ffffff;
    border: 1px solid #c2c2c2;
    color: #222222;
    selection-background-color: #e62117;
    selection-color: #ffffff;
}
QSlider::groove:horizontal {
    height: 5px;
    background: #c8c8c8;
    border-radius: 2px;
}
QSlider::sub-page:horizontal { background: #e62117; border-radius: 2px; }
QSlider::handle:horizontal {
    background: #ffffff;
    border: 1px solid #888888;
    width: 13px;
    height: 13px;
    margin: -4px 0;
    border-radius: 6px;
}
"""

CONTROLS_WINAMP_QSS = """
QWidget#playerControls {
    background-color: #232736;
    border-top: 1px solid #454b66;
    color: #dfe3ee;
    font-family: "JetBrains Mono", "DejaVu Sans Mono", ui-monospace, monospace;
}
QLabel {
    background: #000000;
    color: #00e800;
    border: 1px solid #454b66;
    padding: 2px 5px;
    font-size: 11.5px;
    font-weight: 700;
}
QPushButton {
    background-color: #34394e;
    border: 1px solid #555c7a;
    border-bottom-color: #11131b;
    border-right-color: #11131b;
    border-radius: 3px;
    padding: 5px 9px;
    color: #dfe3ee;
    font-size: 11.5px;
    font-weight: 600;
}
QPushButton:hover { background-color: #414761; color: #ffffff; }
QPushButton#btnPlay {
    background-color: #c8ccd6;
    border: 2px solid #eef1f7;
    border-bottom-color: #5e6372;
    border-right-color: #5e6372;
    border-radius: 3px;
    color: #101218;
    font-weight: 700;
    min-width: 88px;
}
QComboBox {
    background-color: #000000;
    border: 1px solid #454b66;
    border-radius: 2px;
    padding: 4px 8px;
    color: #00e800;
    font-size: 11.5px;
}
QComboBox QAbstractItemView {
    background-color: #000000;
    border: 1px solid #454b66;
    color: #00e800;
    selection-background-color: #132c52;
    selection-color: #ffffff;
}
QSlider::groove:horizontal {
    height: 6px;
    background: #0d0f17;
    border: 1px solid #424862;
    border-radius: 2px;
}
QSlider::sub-page:horizontal { background: #d8a830; }
QSlider::handle:horizontal {
    background: #e8c448;
    border: 1px solid #fff0a8;
    border-bottom-color: #6b5414;
    border-right-color: #6b5414;
    width: 14px;
    height: 12px;
    margin: -4px 0;
    border-radius: 2px;
}
"""

CONTROLS_THEMES = {
    "tubee": CONTROLS_QSS,
    "mpc": CONTROLS_MPC_QSS,
    "yt2007": CONTROLS_YT2007_QSS,
    "winamp": CONTROLS_WINAMP_QSS,
    "grafite": "",  # Herda a folha do tema da janela, incluindo os botões em relevo.
}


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
        self.controls.setStyleSheet(CONTROLS_QSS)
        ctrl_layout = QVBoxLayout(self.controls)
        ctrl_layout.setContentsMargins(14, 10, 14, 12)
        ctrl_layout.setSpacing(8)

        # Linha 1: Slider de tempo
        seek_row = QHBoxLayout()
        seek_row.setSpacing(10)
        self.lbl_pos = QLabel("00:00")
        self.lbl_pos.setFixedWidth(54)
        self.slider_pos = QSlider(Qt.Orientation.Horizontal)
        self.slider_pos.setRange(0, 1000)
        self.slider_pos.setCursor(Qt.CursorShape.PointingHandCursor)
        self.slider_pos.sliderPressed.connect(self._on_seek_start)
        self.slider_pos.sliderReleased.connect(self._on_seek_end)
        self.lbl_dur = QLabel("00:00")
        self.lbl_dur.setFixedWidth(54)
        self.lbl_dur.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        seek_row.addWidget(self.lbl_pos)
        seek_row.addWidget(self.slider_pos, stretch=1)
        seek_row.addWidget(self.lbl_dur)
        ctrl_layout.addLayout(seek_row)

        # Linha 2: Botões + faixas + volume
        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)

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

        btn_row.addWidget(self.btn_prev)
        btn_row.addWidget(self.btn_back10)
        btn_row.addWidget(self.btn_play)
        btn_row.addWidget(self.btn_fwd10)
        btn_row.addWidget(self.btn_next)
        btn_row.addSpacing(10)

        btn_row.addWidget(QLabel("Áudio:"))
        self.combo_audio = QComboBox()
        self.combo_audio.setMinimumWidth(120)
        self.combo_audio.setMaximumWidth(180)
        self.combo_audio.currentIndexChanged.connect(self._on_audio_changed)
        btn_row.addWidget(self.combo_audio)

        btn_row.addWidget(QLabel("Legenda:"))
        self.combo_sub = QComboBox()
        self.combo_sub.setMinimumWidth(120)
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

        btn_row.addWidget(self.btn_mute)
        btn_row.addWidget(self.slider_vol)
        btn_row.addWidget(self.btn_queue)
        btn_row.addWidget(self.btn_full)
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

    def set_theme(self, name: str) -> None:
        self.controls.setStyleSheet(CONTROLS_THEMES.get(name, CONTROLS_QSS))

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

"""Janela principal do Tubee Player (PySide6 + libmpv)."""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QEvent, QObject, QRunnable, QSettings, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QPainterPath, QRegion, QPalette, QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from api_client import TubeeClient, TubeeError
from hero_card import HeroCardWidget
from meta_dialog import MetaEditDialog
from player_widget import MpvPlayerWidget
from themes import (Appearance, COLORS, FloatingFrame, GlassPanel, fmt_size, load_appearance, save_appearance, player_glow, stylesheet)
from widgets import EpisodeRow, MediaCard, PosterCard, QueueCard, ResponsiveGrid

STATIC_IMG_DIR = Path(__file__).resolve().parent.parent / "app" / "static" / "img"


class _ImageSignals(QObject):
    loaded = Signal(str, bytes)


class _ImageTask(QRunnable):
    def __init__(self, client: TubeeClient, path: str, signals: _ImageSignals):
        super().__init__()
        self.client = client
        self.path = path
        self.signals = signals

    def run(self) -> None:
        data = self.client.get_bytes(self.path, timeout=6.0)
        if data:
            self.signals.loaded.emit(self.path, data)


class _MediaInfoSignals(QObject):
    loaded = Signal(int, str, dict)


class _MediaInfoTask(QRunnable):
    def __init__(self, client: TubeeClient, view_gen: int, cat_id: str, signals: _MediaInfoSignals):
        super().__init__()
        self.client = client
        self.view_gen = view_gen
        self.cat_id = cat_id
        self.signals = signals

    def run(self) -> None:
        try:
            data = self.client.category_mediainfo(self.cat_id)
            if isinstance(data, dict):
                self.signals.loaded.emit(self.view_gen, self.cat_id, data)
        except TubeeError as e:
            if e.status == 404:
                self.signals.loaded.emit(
                    self.view_gen,
                    self.cat_id,
                    {"has_info": False, "_error": "Servidor Tubee desatualizado — rode './tubee atualizar' para ativar MediaInfo."},
                )
        except Exception:
            pass


class DragEvents(QObject):
    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.MouseMove:
            if event.buttons() & Qt.MouseButton.LeftButton:
                self.parent().drag_to(event.globalPosition().toPoint())
                return True
            self.parent().end_drag()
        elif event.type() == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            self.parent().end_drag()
        return False


class TubeeFrame(FloatingFrame):
    """No X11, preserve o ponto de pega mesmo quando o clique vem do mpv."""

    def __init__(self, host):
        super().__init__(host)
        self._anchor = None
        self._drag_filter = DragEvents(self)
        self._native_motion = QTimer(self)
        self._native_motion.setInterval(16)
        self._native_motion.timeout.connect(lambda: self.drag_to(QCursor.pos()))

    def mousePressEvent(self, event):
        if (event.button() == Qt.MouseButton.LeftButton and not self.edges(event.position())
                and self.begin_drag(event.globalPosition().toPoint())):
            event.accept()
            return
        super().mousePressEvent(event)

    def begin_drag(self, point, native=False):
        host = self.window()
        if host.isFullScreen():
            return False
        if QApplication.platformName() == "wayland":
            return bool(host.windowHandle() and host.windowHandle().startSystemMove())
        self.end_drag()
        self._anchor = point - host.pos()
        self._press = point
        self._moving = False
        if native:
            self._native_motion.start()
        else:
            # O widget filho que recebeu o clique pode reter os eventos seguintes.
            QApplication.instance().installEventFilter(self._drag_filter)
        return True

    def drag_to(self, point):
        if self._anchor is None:
            return
        host = self.window()
        if not self._moving:
            if (point - self._press).manhattanLength() < QApplication.startDragDistance():
                return
            self._moving = True
            if host.isMaximized():
                fraction = self._anchor.x() / host.width()
                host.showNormal()
                self._anchor.setX(round(fraction * host.width()))
        host.move(point - self._anchor)

    def end_drag(self):
        if self._anchor is not None:
            self._native_motion.stop()
            QApplication.instance().removeEventFilter(self._drag_filter)
            self._anchor = None

    def eventFilter(self, obj, event):
        if obj == self.window() and event.type() in (QEvent.Type.Hide, QEvent.Type.WindowDeactivate):
            self.end_drag()
        return super().eventFilter(obj, event)


class MainWindow(QMainWindow):
    def __init__(self, client: TubeeClient, *, load_library: bool = True):
        super().__init__()
        self.client = client
        self._settings = QSettings("rede-off", "tubee-desktop")
        self.color, self.light = load_appearance(self._settings)
        self.accent = COLORS[self.color]
        self._video_view_mode = str(self._settings.value("video_view_mode", "list"))
        if self._video_view_mode not in ("list", "grid"):
            self._video_view_mode = "list"
        self._show_mediainfo = str(self._settings.value("show_mediainfo", "true")).lower() != "false"

        self.setWindowTitle("Tubee — biblioteca pessoal")
        self.resize(1240, 800)

        icon_path = STATIC_IMG_DIR / "favicon.png"
        if icon_path.is_file():
            self.setWindowIcon(QIcon(str(icon_path)))

        self._history: list[tuple[str, str | None]] = []
        self._view_gen = 0
        self._current_cat_data: dict | None = None
        self._current_hero: HeroCardWidget | None = None
        self._video_widgets: dict[str, EpisodeRow | MediaCard] = {}

        self._current_video_id: str | None = None
        self._current_video_watched = False
        self._current_video_duration = 0.0
        self._last_saved_pos = 0.0
        self._prev_id: str | None = None
        self._next_id: str | None = None
        self._local_files: list[Path] = []
        self._local_index = 0

        self._img_cache: dict[str, bytes] = {}
        self._img_targets: dict[str, list[tuple[int, Callable[[bytes], None]]]] = {}
        self._img_inflight: set[str] = set()
        self._img_signals = _ImageSignals()
        self._img_signals.loaded.connect(self._on_img_loaded)

        self._mi_signals = _MediaInfoSignals()
        self._mi_signals.loaded.connect(self._on_mediainfo_loaded)
        self._pool = QThreadPool.globalInstance()

        central = TubeeFrame(self)
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(12, 12, 12, 12)
        root_layout.setSpacing(0)

        # Barra superior
        self.topbar = GlassPanel()
        self.topbar.setObjectName("toolbar")
        header = QVBoxLayout(self.topbar)
        header.setContentsMargins(24, 12, 24, 12)
        header.setSpacing(12)
        top_layout = QHBoxLayout()
        header.addLayout(top_layout)
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.setSpacing(8)

        self.btn_back = QPushButton("← voltar")
        self.btn_back.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_back.clicked.connect(self._go_back)
        self.btn_back.hide()

        self.btn_brand = QPushButton()
        self.btn_brand.setFlat(True)
        self.btn_brand.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.btn_brand.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_brand.setStyleSheet("border: none; background: transparent; padding: 0 6px 0 0;")
        self.btn_brand.setAccessibleName("Tubee — Biblioteca")
        self.btn_brand.clicked.connect(self.load_home)
        brand_row = QHBoxLayout(self.btn_brand)
        brand_row.setContentsMargins(0, 0, 0, 0)
        brand_row.setSpacing(8)
        logo_lbl = QLabel()
        logo_path = STATIC_IMG_DIR / "favicon.png"
        if logo_path.is_file():
            logo_pix = QPixmap(str(logo_path)).scaled(
                28, 28, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
            logo_lbl.setPixmap(logo_pix)
        else:
            logo_lbl.setText("🐝")
        self.wordmark = QLabel()
        self.wordmark.setObjectName("wordmark")
        brand_row.addWidget(logo_lbl)
        brand_row.addWidget(self.wordmark)
        self.btn_brand.setFixedSize(152, 40)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("buscar obras, aulas ou vídeos ( / )")
        self.search_input.setMinimumWidth(120)
        self.search_input.setMaximumWidth(640)
        self.search_input.returnPressed.connect(self._do_search)

        self.btn_search = QPushButton("Pesquisar")
        self.btn_search.setObjectName("btnGold")
        self.btn_search.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_search.clicked.connect(self._do_search)

        self.btn_theme = QPushButton("◐  Aparência")
        self.btn_theme.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_theme.setToolTip("Aparência")
        self.btn_theme.clicked.connect(self._appearance)

        self.btn_refresh = QPushButton("↻")
        self.btn_refresh.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_refresh.setToolTip("Atualizar biblioteca")
        self.btn_refresh.clicked.connect(self._refresh_library)

        self.btn_vault = QPushButton("🔒 cofre")
        self.btn_vault.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_vault.clicked.connect(self._toggle_vault)
        self.btn_vault.hide()

        self.btn_open = QPushButton("Abrir arquivos")
        self.btn_open.clicked.connect(self._choose_local_files)

        top_layout.addWidget(self.btn_back)
        top_layout.addWidget(self.btn_brand)
        top_layout.addWidget(self.btn_open)
        top_layout.addStretch(1)

        top_layout.addWidget(self.btn_theme)
        top_layout.addWidget(self.btn_refresh)
        top_layout.addWidget(self.btn_vault)
        top_layout.addWidget(central.controls())
        search = QHBoxLayout()
        search.setSpacing(16)
        search.addWidget(QLabel("Buscar"))
        search.addWidget(self.search_input, 4)
        self.search_input.setAccessibleName("Buscar obras, aulas ou vídeos")
        search.addWidget(self.btn_search)
        search.addStretch(1)
        header.addLayout(search)
        root_layout.addWidget(self.topbar)

        # Área principal (Biblioteca vs Player)
        self.stack = QStackedWidget()
        body = QVBoxLayout()
        body.setContentsMargins(8, 0, 8, 12)
        self.body = body
        body.addWidget(self.stack, stretch=1)
        self.notice = QLabel()
        self.notice.setTextFormat(Qt.TextFormat.PlainText)
        self.notice.setWordWrap(True)
        self.notice.hide()
        self.notice_timer = QTimer(self)
        self.notice_timer.setSingleShot(True)
        self.notice_timer.timeout.connect(self.notice.hide)
        body.addWidget(self.notice)
        root_layout.addLayout(body, 1)

        # Página 0: Biblioteca
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)

        outer_browse = QWidget()
        outer_browse.setObjectName("browse")
        outer_lay = QVBoxLayout(outer_browse)
        outer_lay.setContentsMargins(24, 24, 24, 24)

        self.main_panel = GlassPanel()
        self.main_panel.setObjectName("mainPanel")
        self.browse_layout = QVBoxLayout(self.main_panel)
        self.browse_layout.setContentsMargins(24, 24, 24, 24)
        self.browse_layout.setSpacing(24)

        outer_lay.addWidget(self.main_panel)
        outer_lay.addStretch(1)
        self.scroll.setWidget(outer_browse)
        self.stack.addWidget(self.scroll)

        # Página 1: Player + Cabeçalho do episódio + Fila lateral
        self.player_page = QWidget()
        self.player_page.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        player_row = QHBoxLayout(self.player_page)
        player_row.setContentsMargins(0, 0, 0, 0)
        player_row.setSpacing(0)

        player_left = QWidget()
        player_left_lay = QVBoxLayout(player_left)
        player_left_lay.setContentsMargins(0, 0, 0, 0)
        player_left_lay.setSpacing(0)

        # Cabeçalho discreto do vídeo em reprodução
        self.player_header = QWidget()
        self.player_header.setObjectName("playerHeader")
        ph_lay = QHBoxLayout(self.player_header)
        ph_lay.setContentsMargins(16, 8, 16, 8)
        ph_lay.setSpacing(10)

        ph_titles = QVBoxLayout()
        ph_titles.setContentsMargins(0, 0, 0, 0)
        ph_titles.setSpacing(1)
        self.lbl_player_crumb = QLabel("")
        self.lbl_player_crumb.setStyleSheet("background: transparent; color: #b3b3b6; font-size: 11px;")
        self.lbl_player_title = QLabel("")
        self.lbl_player_title.setStyleSheet("background: transparent; font-size: 13.5px; font-weight: 700;")
        self.lbl_player_title.setTextFormat(Qt.TextFormat.PlainText)
        ph_titles.addWidget(self.lbl_player_crumb)
        ph_titles.addWidget(self.lbl_player_title)
        ph_lay.addLayout(ph_titles, stretch=1)

        self.btn_player_watched = QPushButton("✓ Marcar assistido")
        self.btn_player_watched.setObjectName("viewToggle")
        self.btn_player_watched.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_player_watched.clicked.connect(self._toggle_current_video_watched)
        ph_lay.addWidget(self.btn_player_watched)

        player_left_lay.addWidget(self.player_header)

        self.player = MpvPlayerWidget()
        self.player._stage.drag_frame = central
        self.player.progress_tick.connect(self._on_progress_tick)
        self._window_video = False
        self.player.portrait_changed.connect(self._set_portrait)
        self.player.window_requested.connect(self._toggle_window_video)
        self.player.fullscreen_requested.connect(self._toggle_fullscreen)
        self.player.toggle_queue_requested.connect(self._toggle_queue)
        self.player.prev_requested.connect(lambda: self._play_neighbor(-1))
        self.player.next_requested.connect(lambda: self._play_neighbor(1))
        self.player.eof_reached.connect(lambda: self._play_neighbor(1))
        self.player.playback_failed.connect(
            lambda: self._notice("Não foi possível reproduzir este vídeo.", 6000)
        )
        player_left_lay.addWidget(self.player, stretch=1)

        player_row.addWidget(player_left, stretch=1)

        self.queue_panel = QWidget()
        self.queue_panel.setObjectName("queuePanel")
        self.queue_panel.setFixedWidth(292)
        queue_layout = QVBoxLayout(self.queue_panel)
        queue_layout.setContentsMargins(10, 10, 8, 8)
        queue_layout.setSpacing(8)

        self.lbl_queue_hdr = QLabel("FILA NA PASTA")
        self.lbl_queue_hdr.setObjectName("queueHdr")
        queue_layout.addWidget(self.lbl_queue_hdr)

        self.queue_scroll = QScrollArea()
        self.queue_scroll.setObjectName("innerScroll")
        self.queue_scroll.setWidgetResizable(True)
        self.queue_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.queue_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.queue_container = QWidget()
        self.queue_list_layout = QVBoxLayout(self.queue_container)
        self.queue_list_layout.setContentsMargins(0, 0, 4, 0)
        self.queue_list_layout.setSpacing(8)
        self.queue_list_layout.addStretch(1)
        self.queue_scroll.setWidget(self.queue_container)
        queue_layout.addWidget(self.queue_scroll, stretch=1)
        player_row.addWidget(self.queue_panel)

        self.stack.addWidget(self.player_page)

        self._apply_theme()
        self.player.controls.setStyleSheet(player_glow(self.accent, self.light))
        self._setup_shortcuts()
        self.centralWidget().setFocus()
        if load_library:
            QTimer.singleShot(50, self.load_home)

    # --- Temas e atalhos ---------------------------------------------------

    def _appearance(self):
        dialog = Appearance(self)
        dialog.exec()
        dialog.deleteLater()

    def set_appearance(self, color, light):
        if (color, light) == (self.color, self.light):
            return
        changed = color != self.color
        self.color, self.light = color, light
        self.accent = COLORS[color]
        if changed:
            self._apply_theme()
        self.player.controls.setStyleSheet(player_glow(self.accent, self.light))
        self.topbar.update()
        self.main_panel.update()
        save_appearance(self._settings, color, light)

    def _apply_theme(self):
        app = QApplication.instance()
        palette = app.palette()
        palette.setColor(QPalette.ColorRole.Highlight, QColor(self.accent))
        palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#111315"))
        app.setPalette(palette)
        app.setStyleSheet(stylesheet(self.accent))
        self.wordmark.setText(f'Tubee<span style="color:{self.accent};">_</span>')

    def _setup_shortcuts(self) -> None:
        QShortcut(QKeySequence(Qt.Key.Key_Space), self, self._shortcut_pause)
        QShortcut(QKeySequence("J"), self, self._toggle_window_video)
        self._vertical_keys = [
            QShortcut(QKeySequence(Qt.Key.Key_Up), self, self.player.btn_prev.click),
            QShortcut(QKeySequence(Qt.Key.Key_Down), self, self.player.btn_next.click),
        ]
        for shortcut in self._vertical_keys:
            shortcut.setEnabled(False)
        QShortcut(QKeySequence("F"), self, self._toggle_fullscreen)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, self._exit_fullscreen)
        QShortcut(QKeySequence(Qt.Key.Key_Left), self, lambda: self._shortcut_seek(-10))
        QShortcut(QKeySequence(Qt.Key.Key_Right), self, lambda: self._shortcut_seek(10))
        QShortcut(QKeySequence("M"), self, self._shortcut_mute)
        QShortcut(QKeySequence("/"), self, self._focus_search)
        QShortcut(QKeySequence.StandardKey.Open, self, self._choose_local_files)

    def _focus_search(self) -> None:
        if self.stack.currentIndex() == 0:
            self.search_input.setFocus()
            self.search_input.selectAll()

    def _shortcut_pause(self) -> None:
        if self.stack.currentIndex() == 1 and not self.search_input.hasFocus():
            self.player.toggle_pause()

    def _shortcut_seek(self, sec: float) -> None:
        if self.stack.currentIndex() == 1 and not self.search_input.hasFocus():
            self.player.seek(sec)

    def _shortcut_mute(self) -> None:
        if self.stack.currentIndex() == 1 and not self.search_input.hasFocus():
            self.player.toggle_mute()

    def _update_corners(self):
        # A máscara também recorta a superfície nativa do mpv.
        if self.isFullScreen() or not (self.isMaximized() or self._window_video):
            self.clearMask()
            return
        path = QPainterPath()
        path.addRoundedRect(self.rect().toRectF(), 18, 18)
        self.setMask(QRegion(path.toFillPolygon().toPolygon()))

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange and hasattr(self, "_window_video"):
            self._update_corners()
            if self._window_video:
                self.centralWidget().layout().setContentsMargins(0, 0, 0, 0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not hasattr(self, "queue_panel"):
            return
        self._update_corners()
        narrow = self.width() < 1050
        layout = self.player_page.layout()
        layout.setDirection(layout.Direction.TopToBottom if narrow else layout.Direction.LeftToRight)
        self.queue_panel.setMinimumWidth(0 if narrow else 292)
        self.queue_panel.setMaximumWidth(16777215 if narrow else 292)
        self.queue_panel.setMaximumHeight(152 if narrow else 16777215)
        self.btn_open.setText("Abrir" if self.width() < 900 else "Abrir arquivos")
        self.btn_theme.setText("◐" if self.width() < 900 else "◐  Aparência")
        self.btn_theme.setAccessibleName("Aparência")

    def _toggle_queue(self) -> None:
        self.queue_panel.setVisible(not self.queue_panel.isVisible())

    def _notice(self, text, duration):
        self.notice.setText(text)
        self.notice.show()
        self.notice_timer.start(duration)

    def _set_portrait(self, portrait):
        for shortcut in self._vertical_keys:
            shortcut.setEnabled(portrait)
        immersive = self._window_video or self.isFullScreen()
        if portrait:
            self._queue_before_portrait = self._queue_hidden if immersive else self.queue_panel.isHidden()
        hidden = portrait or self._queue_before_portrait
        if immersive:
            self._queue_hidden = hidden
        else:
            self.queue_panel.setVisible(not hidden)

    def _set_video_only(self, enabled):
        if enabled:
            self._queue_hidden = self.queue_panel.isHidden()
        self.topbar.setVisible(not enabled)
        self.player_header.setVisible(not enabled)
        self.queue_panel.setVisible(not enabled and not self._queue_hidden)
        margin = 0 if enabled or self.isMaximized() else self.centralWidget().margin
        self.centralWidget().layout().setContentsMargins(margin, margin, margin, margin)
        self.body.setContentsMargins(*((0, 0, 0, 0) if enabled else (8, 0, 8, 12)))
        self.player.set_overlay(enabled)
        self._update_corners()

    def _toggle_window_video(self):
        if self.stack.currentIndex() != 1 or self.isFullScreen():
            return
        self._window_video = not self._window_video
        self._set_video_only(self._window_video)

    def _toggle_fullscreen(self):
        if self.stack.currentIndex() != 1:
            return
        if self.isFullScreen():
            self._exit_fullscreen()
        else:
            self.centralWidget().end_drag()
            self._was_maximized = self.isMaximized()
            self.showFullScreen()
            if self._window_video:
                self.player.btn_window.hide()
            else:
                self._set_video_only(True)

    def _exit_fullscreen(self):
        if self.isFullScreen():
            if self._was_maximized:
                self.showMaximized()
            else:
                self.showNormal()
            if self._window_video:
                self.centralWidget().layout().setContentsMargins(0, 0, 0, 0)
                self.player.btn_window.show()
            else:
                self._set_video_only(False)
        elif self._window_video:
            self._toggle_window_video()

    # --- Carregamento assíncrono de imagens e MediaInfo --------------------

    def _clear_browse(self) -> None:
        self._view_gen += 1
        self._img_targets.clear()
        self._current_hero = None
        self._video_widgets.clear()
        while self.browse_layout.count():
            item = self.browse_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def _request_image(self, path: str | None, callback: Callable[[bytes], None], gen: int | None = None) -> None:
        if not path:
            return
        if path in self._img_cache:
            try:
                callback(self._img_cache[path])
            except RuntimeError:
                pass
            return
        target_gen = self._view_gen if gen is None else gen
        self._img_targets.setdefault(path, []).append((target_gen, callback))
        if path not in self._img_inflight:
            self._img_inflight.add(path)
            self._pool.start(_ImageTask(self.client, path, self._img_signals))

    def _on_img_loaded(self, path: str, data: bytes) -> None:
        self._img_inflight.discard(path)
        self._img_cache[path] = data
        targets = self._img_targets.pop(path, [])
        for target_gen, cb in targets:
            if target_gen != -1 and target_gen != self._view_gen:
                continue
            try:
                cb(data)
            except RuntimeError:
                pass

    def _on_mediainfo_loaded(self, view_gen: int, cat_id: str, data: dict) -> None:
        if view_gen != self._view_gen:
            return
        if self._current_cat_data and self._current_cat_data.get("id") != cat_id:
            return
        if self._current_hero is not None:
            try:
                self._current_hero.apply_mediainfo(data)
            except RuntimeError:
                pass
        briefs = data.get("videos_brief") or {}
        for vid, brief in briefs.items():
            w = self._video_widgets.get(vid)
            if w is not None:
                try:
                    w.update_brief(
                        duration=float(brief.get("duration") or 0.0),
                        resolution_tag=str(brief.get("resolution_tag") or ""),
                    )
                except RuntimeError:
                    pass

    # --- Offline / Cofre ---------------------------------------------------

    def _render_offline(self, message: str) -> None:
        self._clear_browse()
        self._current_cat_data = None
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title = QLabel("⚠  Tubee offline")
        title.setObjectName("warning")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(title)
        lbl = QLabel(message)
        lbl.setTextFormat(Qt.TextFormat.PlainText)
        lbl.setWordWrap(True)
        lbl.setMaximumWidth(520)
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setStyleSheet("background: transparent; color: #b3b3b6; font-size: 14px;")
        btn_start = QPushButton("Ligar serviço Tubee")
        btn_start.setObjectName("btnGold")
        btn_start.clicked.connect(self._start_tubee_service)
        btn_retry = QPushButton("Tentar novamente")
        btn_retry.clicked.connect(self.load_home)
        lay.addWidget(lbl)
        lay.addSpacing(12)
        lay.addWidget(btn_start)
        lay.addWidget(btn_retry)
        self.browse_layout.addWidget(box)

    def _start_tubee_service(self) -> None:
        tubee_sh = Path(__file__).resolve().parent.parent / "tubee"
        if tubee_sh.is_file():
            subprocess.Popen([str(tubee_sh), "start"])
            QTimer.singleShot(3000, self.load_home)
        else:
            QMessageBox.warning(self, "Tubee", "Script ./tubee não encontrado.")

    def _update_vault_btn(self, configured: bool, is_open: bool) -> None:
        self._vault_open = is_open
        if not configured:
            self.btn_vault.hide()
            return
        self.btn_vault.show()
        self.btn_vault.setText("🔓 fechar cofre" if is_open else "🔒 cofre")

    def _toggle_vault(self) -> None:
        if getattr(self, "_vault_open", False):
            try:
                self.client.lock_vault()
            except TubeeError:
                pass
            self.load_home()
            return

        pin, ok = QInputDialog.getText(
            self, "Cofre do Tubee", "Digite o PIN do cofre:", QLineEdit.EchoMode.Password
        )
        if not ok or not pin:
            return
        try:
            self.client.unlock_vault(pin)
            self.load_home()
        except TubeeError as e:
            QMessageBox.warning(self, "Cofre", str(e))

    # --- Construtores de Cards e Seções ------------------------------------

    def _make_folder_card(self, item: dict) -> QWidget:
        if item.get("has_grid") and item.get("grid_url"):
            card = PosterCard(item)
            card.clicked.connect(lambda cid=item["id"]: self.load_category(cid))
            self._request_image(item["grid_url"], card.set_pixmap)
            return card

        total = int(item.get("total") or 0)
        watched = int(item.get("watched_count") or 0)
        parts = [f"{total} vídeos"]
        if watched > 0 and total > 0:
            parts.append(f"{watched} vistos")
        sz = fmt_size(int(item.get("total_size_bytes") or 0))
        if sz:
            parts.append(sz)
        prog = (watched / total) if total > 0 and watched > 0 else 0.0
        card = MediaCard(
            item.get("display_name") or item["name"],
            " · ".join(parts),
            progress=prog,
            is_folder=True,
        )
        card.clicked.connect(lambda cid=item["id"]: self.load_category(cid))
        if item.get("thumb_id"):
            self._request_image(f"/thumb/{item['thumb_id']}", card.set_pixmap)
        return card

    def _make_video_card(self, item: dict) -> MediaCard:
        sub = item.get("left") or item.get("label") or item.get("ext") or "vídeo"
        prog = float(item.get("fraction") or item.get("progress") or 0.0)
        watched = bool(item.get("watched") or prog >= 0.90)
        card = MediaCard(
            item["title"],
            sub,
            progress=prog,
            is_folder=False,
            video_id=item["id"],
            watched=watched,
            duration=float(item.get("duration") or 0.0),
            resolution_tag=str(item.get("resolution_tag") or ""),
        )
        card.clicked.connect(lambda vid=item["id"]: self.open_video(vid))
        card.toggle_watched_requested.connect(self._on_toggle_video_watched)
        if item.get("thumb_id"):
            self._request_image(f"/thumb/{item['thumb_id']}", card.set_pixmap)
        self._video_widgets[item["id"]] = card
        return card

    def _render_section_title(self, heading: str, count: int | None = None) -> QLabel:
        text = heading if count is None else f'{heading} <span style="color:#b3b3b6;">{count}</span>'
        lbl = QLabel(text)
        lbl.setObjectName("sectionHeading")
        return lbl

    def _render_horizontal_strip(self, heading: str, items: list[dict]) -> None:
        if not items:
            return
        self.browse_layout.addWidget(self._render_section_title(heading))

        strip_scroll = QScrollArea()
        strip_scroll.setObjectName("innerScroll")
        strip_scroll.setWidgetResizable(True)
        strip_scroll.setFrameShape(QFrame.Shape.NoFrame)
        strip_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        strip_scroll.setFixedHeight(222)

        row_w = QWidget()
        row_lay = QHBoxLayout(row_w)
        row_lay.setContentsMargins(0, 0, 0, 8)
        row_lay.setSpacing(16)
        for item in items:
            row_lay.addWidget(self._make_video_card(item))
        row_lay.addStretch(1)
        strip_scroll.setWidget(row_w)
        self.browse_layout.addWidget(strip_scroll)

    def _render_categories_section(self, heading: str, items: list[dict]) -> None:
        if not items:
            return
        self.browse_layout.addWidget(self._render_section_title(heading, len(items)))

        posters = [c for c in items if c.get("has_grid") and c.get("grid_url")]
        regulars = [c for c in items if not (c.get("has_grid") and c.get("grid_url"))]

        if posters:
            pgrid = ResponsiveGrid(card_width=176, spacing=16)
            pgrid.set_cards([self._make_folder_card(c) for c in posters])
            self.browse_layout.addWidget(pgrid)

        if regulars:
            rgrid = ResponsiveGrid(card_width=236, spacing=16)
            rgrid.set_cards([self._make_folder_card(c) for c in regulars])
            self.browse_layout.addWidget(rgrid)

    def _render_videos_section(
        self,
        heading: str,
        items: list[dict],
        allow_toggle: bool = False,
        force_grid: bool = False,
    ) -> None:
        if not items:
            return

        hdr_row = QHBoxLayout()
        hdr_row.setContentsMargins(0, 0, 0, 0)
        hdr_row.setSpacing(8)
        hdr_row.addWidget(self._render_section_title(heading, len(items)))
        hdr_row.addStretch(1)

        mode = "grid" if force_grid else self._video_view_mode

        if allow_toggle:
            btn_list = QPushButton("☰ Lista")
            btn_list.setObjectName("viewToggle")
            btn_list.setProperty("active", mode == "list")
            btn_list.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_list.clicked.connect(lambda: self._set_video_view_mode("list"))

            btn_grid = QPushButton("⊞ Grade")
            btn_grid.setObjectName("viewToggle")
            btn_grid.setProperty("active", mode == "grid")
            btn_grid.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_grid.clicked.connect(lambda: self._set_video_view_mode("grid"))

            hdr_row.addWidget(btn_list)
            hdr_row.addWidget(btn_grid)

        hdr_w = QWidget()
        hdr_w.setLayout(hdr_row)
        self.browse_layout.addWidget(hdr_w)

        if mode == "list":
            list_box = QWidget()
            lay = QVBoxLayout(list_box)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(8)
            for idx, item in enumerate(items, 1):
                row = EpisodeRow(idx, item)
                row.clicked.connect(lambda vid=item["id"]: self.open_video(vid))
                row.toggle_watched_requested.connect(self._on_toggle_video_watched)
                if item.get("thumb_id"):
                    self._request_image(f"/thumb/{item['thumb_id']}", row.set_pixmap)
                self._video_widgets[item["id"]] = row
                lay.addWidget(row)
            self.browse_layout.addWidget(list_box)
        else:
            vgrid = ResponsiveGrid(card_width=236, spacing=16)
            vgrid.set_cards([self._make_video_card(v) for v in items])
            self.browse_layout.addWidget(vgrid)

    def _set_video_view_mode(self, mode: str) -> None:
        if mode == self._video_view_mode:
            return
        self._video_view_mode = mode
        self._settings.setValue("video_view_mode", mode)
        if self._current_cat_data is not None:
            self._render_category_view(self._current_cat_data)

    @staticmethod
    def _should_show_hero(data: dict) -> bool:
        if data.get("videos"):
            return True
        if data.get("has_grid") or data.get("has_banner"):
            return True
        meta = data.get("meta") or {}
        return any(
            meta.get(k) not in (None, "")
            for k in ("display_title", "media_type", "year", "genres", "creator", "synopsis", "rating", "status")
        )

    def _render_folder_header(self, data: dict) -> None:
        """Cabeçalho limpo para pastas puramente organizadoras (ex.: Animes, Cursos)."""
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 4)
        lay.setSpacing(6)

        crumbs = data.get("crumbs") or []
        crumb_row = QHBoxLayout()
        crumb_row.setContentsMargins(0, 0, 0, 0)
        crumb_row.setSpacing(4)
        btn_home = QPushButton("Início")
        btn_home.setObjectName("crumbBtn")
        btn_home.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_home.clicked.connect(self.load_home)
        crumb_row.addWidget(btn_home)
        for c in crumbs[:-1]:
            sep = QLabel("›")
            sep.setStyleSheet("background: transparent; color: #b3b3b6;")
            crumb_row.addWidget(sep)
            bc = QPushButton(c["name"])
            bc.setObjectName("crumbBtn")
            bc.setCursor(Qt.CursorShape.PointingHandCursor)
            bc.clicked.connect(lambda _ch=False, cid=c["id"]: self.load_category(cid))
            crumb_row.addWidget(bc)
        crumb_row.addStretch(1)
        lay.addLayout(crumb_row)

        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        title_row.setSpacing(12)
        lbl = QLabel(data.get("display_name") or data["name"])
        lbl.setStyleSheet("background: transparent; font-size: 24px; font-weight: 600;")
        title_row.addWidget(lbl)

        total = int(data.get("total") or 0)
        sz = fmt_size(int(data.get("total_size_bytes") or 0))
        sub_parts = []
        if total > 0:
            sub_parts.append(f"{total} vídeos")
        if sz:
            sub_parts.append(sz)
        if sub_parts:
            lsub = QLabel(" · ".join(sub_parts))
            lsub.setStyleSheet("background: transparent; color: #b3b3b6; font-size: 13px; padding-top: 4px;")
            title_row.addWidget(lsub)

        title_row.addStretch(1)
        btn_edit = QPushButton("✏ Personalizar pasta")
        btn_edit.setObjectName("viewToggle")
        btn_edit.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_edit.clicked.connect(self._open_meta_editor)
        title_row.addWidget(btn_edit)
        lay.addLayout(title_row)

        self.browse_layout.addWidget(box)

    def _render_category_view(self, data: dict) -> None:
        self._clear_browse()
        self._current_cat_data = data
        display_name = data.get("display_name") or data["name"]
        self.setWindowTitle(f"{display_name} — Tubee")

        if self._should_show_hero(data):
            hero = HeroCardWidget(
                data,
                show_mediainfo=self._show_mediainfo,
            )
            hero.play_requested.connect(self.open_video)
            hero.edit_requested.connect(self._open_meta_editor)
            hero.crumb_clicked.connect(self._on_hero_crumb)
            hero.mediainfo_toggled.connect(self._on_mediainfo_toggled)
            self._current_hero = hero
            self.browse_layout.addWidget(hero)

            # Carrega arte do Hero Card (grid, banner e fallback)
            if data.get("grid_url"):
                self._request_image(data["grid_url"], hero.set_grid_bytes)
            if data.get("banner_url"):
                self._request_image(data["banner_url"], hero.set_banner_bytes)
            if data.get("thumb_id") and (not data.get("grid_url") or not data.get("banner_url")):
                self._request_image(f"/thumb/{data['thumb_id']}", hero.set_fallback_thumb_bytes)

            # Busca MediaInfo assíncrono via ffprobe
            self._pool.start(_MediaInfoTask(self.client, self._view_gen, data["id"], self._mi_signals))
        else:
            self._render_folder_header(data)

        subcats = data.get("categories") or []
        videos = data.get("videos") or []

        if subcats:
            meta_type = ((data.get("meta") or {}).get("media_type") or "").lower()
            sub_heading = "módulos / pastas" if meta_type == "curso" else "temporadas / pastas"
            if not self._should_show_hero(data):
                sub_heading = "coleções"
            self._render_categories_section(sub_heading, subcats)

        if videos:
            meta_type = ((data.get("meta") or {}).get("media_type") or "").lower()
            vid_heading = "aulas" if meta_type == "curso" else "episódios / vídeos"
            self._render_videos_section(vid_heading, videos, allow_toggle=True)

        self.scroll.verticalScrollBar().setValue(0)

    def _on_hero_crumb(self, cat_id: str) -> None:
        if not cat_id:
            self.load_home()
        else:
            self.load_category(cat_id)

    def _on_mediainfo_toggled(self, visible: bool) -> None:
        self._show_mediainfo = visible
        self._settings.setValue("show_mediainfo", "true" if visible else "false")

    def _open_meta_editor(self) -> None:
        if not self._current_cat_data:
            return
        dlg = MetaEditDialog(self.client, self._current_cat_data, parent=self)
        dlg.exec()
        if dlg.meta_saved or dlg.art_changed:
            # Limpa cache de arte para esta categoria e recarrega
            cid = self._current_cat_data["id"]
            for k in list(self._img_cache.keys()):
                if f"/art/{cid}/" in k:
                    self._img_cache.pop(k, None)
            self.load_category(cid, push_history=False)

    # --- Navegação principal -----------------------------------------------

    def _leave_player(self) -> None:
        self._exit_fullscreen()
        if self._window_video:
            self._toggle_window_video()
        self._flush_progress()
        self.player.stop()
        self._current_video_id = None
        self._local_files = []

    def load_home(self) -> None:
        self._leave_player()
        self.stack.setCurrentIndex(0)
        self._history = []
        self._current_cat_data = None
        self.btn_back.hide()
        self.setWindowTitle("Tubee — biblioteca pessoal")
        try:
            data = self.client.home()
        except TubeeError as e:
            self._render_offline(str(e))
            return

        self._update_vault_btn(data.get("vault_configured", False), data.get("vault_open", False))
        self._clear_browse()
        count = len(data.get("categories", []))
        status = QLabel(f"01  /  ACERVO LOCAL     •     {count} {'PASTA' if count == 1 else 'PASTAS'}")
        status.setObjectName("indicator")
        self.browse_layout.addWidget(status)
        if not any(data.get(k) for k in ("continue_items", "categories", "videos")):
            self.browse_layout.addWidget(self._render_section_title("Biblioteca vazia"))
            self.browse_layout.addWidget(QLabel("Abra um arquivo ou adicione vídeos à pasta do Tubee."))
        self._render_horizontal_strip("Continuar assistindo", data.get("continue_items", []))
        self._render_categories_section("Biblioteca", data.get("categories", []))
        self._render_videos_section("Vídeos na raiz", data.get("videos", []), force_grid=True)
        self.scroll.verticalScrollBar().setValue(0)

    def load_category(self, cat_id: str, push_history: bool = True) -> None:
        self._leave_player()
        self.stack.setCurrentIndex(0)
        if push_history:
            self._history.append(("cat", cat_id))
        self.btn_back.show()
        try:
            data = self.client.category(cat_id)
        except TubeeError as e:
            self._render_offline(str(e))
            return

        self._render_category_view(data)

    def _do_search(self) -> None:
        q = self.search_input.text().strip()
        if not q:
            self.load_home()
            return
        self._leave_player()
        self.stack.setCurrentIndex(0)
        self._current_cat_data = None
        self._history.append(("search", q))
        self.btn_back.show()
        try:
            data = self.client.search(q)
        except TubeeError as e:
            self._render_offline(str(e))
            return

        self._clear_browse()
        title = QLabel(f'busca: <span style="color:#f5f3ed;">"{q}"</span>')
        title.setStyleSheet("background: transparent; font-size: 18px; font-weight: 700;")
        self.browse_layout.addWidget(title)
        self._render_categories_section("pastas", data.get("categories", []))
        self._render_videos_section("vídeos", data.get("videos", []), force_grid=True)

    def _refresh_library(self) -> None:
        try:
            self.client.refresh()
            self._img_cache.clear()
            if self._current_cat_data and self.stack.currentIndex() == 0:
                self.load_category(self._current_cat_data["id"], push_history=False)
            else:
                self.load_home()
        except TubeeError as e:
            QMessageBox.warning(self, "Tubee", str(e))

    # --- Marcação manual de assistido --------------------------------------

    def _on_toggle_video_watched(self, video_id: str, watched: bool) -> None:
        try:
            if watched:
                self.client.mark_watched(video_id)
            else:
                self.client.clear_progress(video_id)
        except TubeeError as e:
            QMessageBox.warning(self, "Tubee", str(e))
            return

        if self._current_cat_data and self.stack.currentIndex() == 0:
            self.load_category(self._current_cat_data["id"], push_history=False)
        elif self.stack.currentIndex() == 0:
            self.load_home()

    def _update_player_watched_btn(self) -> None:
        if self._current_video_watched:
            self.btn_player_watched.setText("✓ Assistido")
            self.btn_player_watched.setProperty("active", True)
        else:
            self.btn_player_watched.setText("○ Marcar assistido")
            self.btn_player_watched.setProperty("active", False)
        self.btn_player_watched.style().unpolish(self.btn_player_watched)
        self.btn_player_watched.style().polish(self.btn_player_watched)

    def _toggle_current_video_watched(self) -> None:
        if not self._current_video_id:
            return
        target = not self._current_video_watched
        try:
            if target:
                _, dur = self.player.current_progress()
                self.client.mark_watched(self._current_video_id, dur or self._current_video_duration)
            else:
                self.client.clear_progress(self._current_video_id)
            self._current_video_watched = target
            self._update_player_watched_btn()
        except TubeeError as e:
            QMessageBox.warning(self, "Tubee", str(e))

    # --- Player ------------------------------------------------------------

    def _choose_local_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self, "Abrir vídeos", str(Path.home()),
            "Vídeo (*.mp4 *.mkv *.webm *.mov *.avi *.m4v *.mpg *.mpeg *.wmv *.flv *.ts *.m2ts *.ogv *.3gp);;Todos os arquivos (*)",
        )
        if files:
            self.open_local_files(files)

    def open_local_files(self, files: list[str]) -> None:
        paths = [path for name in files if (path := Path(name).absolute()).is_file()]
        if not paths:
            self._notice("Nenhum arquivo local disponível para abrir.", 6000)
            return
        self._flush_progress()
        self._current_video_id = None
        self._local_files = paths
        self._open_local_index(0)
        if len(paths) != len(files):
            self._notice("Alguns arquivos não puderam ser abertos.", 6000)

    def _open_local_index(self, index: int) -> None:
        if not 0 <= index < len(self._local_files):
            return
        self._local_index = index
        path = self._local_files[index]
        self.setWindowTitle(f"{path.stem} — Tubee")
        self.lbl_player_crumb.setText("Arquivo local")
        self.lbl_player_title.setText(path.stem)
        self.btn_player_watched.hide()
        self.btn_back.show()
        self.stack.setCurrentIndex(1)
        queue = [
            {"id": i, "title": file.stem, "ext": file.suffix.lower()}
            for i, file in enumerate(self._local_files)
        ]
        self._show_queue(queue, index, self._open_local_index, "FILA LOCAL")
        self.player.btn_prev.setEnabled(index > 0)
        self.player.btn_next.setEnabled(index + 1 < len(queue))
        self.player.play_url(str(path), advance_at_end=index + 1 < len(queue))

    def open_video(self, video_id: str) -> None:
        self._flush_progress()
        try:
            data = self.client.video(video_id)
        except TubeeError as e:
            QMessageBox.warning(self, "Tubee", str(e))
            return

        v = data["video"]
        self._local_files = []
        self._current_video_id = v["id"]
        self._current_video_watched = bool(v.get("watched") or float(v.get("progress") or 0.0) >= 0.90)
        self._current_video_duration = float(v.get("duration") or 0.0)
        self._last_saved_pos = 0.0
        self._prev_id = data["prev"]["id"] if data.get("prev") else None
        self._next_id = data["next"]["id"] if data.get("next") else None
        self.setWindowTitle(f"{v['title']} — Tubee")

        crumbs = data.get("crumbs") or []
        self.lbl_player_crumb.setText(" › ".join(c["name"] for c in crumbs) or "Biblioteca")
        self.lbl_player_title.setText(v["title"])
        self.btn_player_watched.show()
        self._update_player_watched_btn()
        self.player.btn_prev.setEnabled(bool(self._prev_id))
        self.player.btn_next.setEnabled(bool(self._next_id))
        self._show_queue(data.get("queue", []), v["id"], self.open_video, "FILA NA PASTA")

        self._history.append(("watch", v["id"]))
        self.btn_back.show()
        self.stack.setCurrentIndex(1)

        saved = data.get("saved") or {}
        start_pos = float(saved.get("position") or 0.0)
        if self._current_video_watched:
            start_pos = 0.0
        subs = [
            {"url": self.client.url(s["path"]), "label": s["label"], "lang": s["lang"]}
            for s in v.get("subtitles", [])
        ]
        self.player.play_url(self.client.url(v["file_path"]), start_pos=start_pos, external_subs=subs)

    def _show_queue(self, queue: list[dict], active_id: int | str, open_item: Callable, heading: str) -> None:
        while self.queue_list_layout.count() > 1:
            item = self.queue_list_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

        self.lbl_queue_hdr.setText(f"{heading} · {len(queue)}")
        active_card: QueueCard | None = None
        for qv in queue:
            is_active = qv["id"] == active_id
            card = QueueCard(qv, active=is_active)
            card.clicked.connect(lambda item_id=qv["id"]: open_item(item_id))
            self.queue_list_layout.insertWidget(self.queue_list_layout.count() - 1, card)
            if qv.get("thumb_id"):
                self._request_image(f"/thumb/{qv['thumb_id']}", card.set_pixmap, gen=-1)
            if is_active:
                active_card = card
        if active_card is not None:
            QTimer.singleShot(0, active_card, lambda: self.queue_scroll.ensureWidgetVisible(active_card))

    def _play_neighbor(self, step: int) -> None:
        if self.stack.currentIndex() != 1:
            return
        if self._local_files:
            self._open_local_index(self._local_index + step)
        elif vid := (self._next_id if step > 0 else self._prev_id):
            self.open_video(vid)

    def _go_back(self) -> None:
        if self.stack.currentIndex() == 1:
            self._leave_player()
            self.setWindowTitle("Tubee — biblioteca pessoal")
            if self._history and self._history[-1][0] == "watch":
                self._history.pop()
        elif self._history:
            self._history.pop()

        while self._history and self._history[-1][0] == "watch":
            self._history.pop()

        if not self._history:
            self.load_home()
            return

        kind, arg = self._history[-1]
        if kind == "cat" and arg:
            self.load_category(arg, push_history=False)
        else:
            self.load_home()

    def _on_progress_tick(self, pos: float, dur: float) -> None:
        if not self._current_video_id or dur <= 0:
            return
        if abs(pos - self._last_saved_pos) >= 10.0:
            self._last_saved_pos = pos
            self.client.save_progress(self._current_video_id, pos, dur)
            if pos / dur >= 0.90 and not self._current_video_watched:
                self._current_video_watched = True
                self._update_player_watched_btn()

    def _flush_progress(self) -> None:
        if not self._current_video_id:
            return
        pos, dur = self.player.current_progress()
        if dur > 0 and pos >= 5:
            self.client.save_progress(self._current_video_id, pos, dur)

    def closeEvent(self, event) -> None:
        self._flush_progress()
        self.player.shutdown()
        super().closeEvent(event)

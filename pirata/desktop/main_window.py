"""Janela principal da Rádio Pirata estilo Amberol (PySide6 + libmpv)."""
from __future__ import annotations

import random
import subprocess
from pathlib import Path
from PySide6.QtCore import QObject, QRect, QRunnable, QSettings, QSize, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSlider,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from api_client import PirataClient, PirataError
from audio_engine import MpvAudioEngine
from audio_visualizer import WaveformBars

ICON_PATH = Path(__file__).resolve().parent.parent / "app" / "static" / "icons" / "icon-512.png"

PIRATA_QSS = """
QMainWindow, QWidget {
    background-color: #12151b;
    color: #e2e6ed;
    font-family: "Inter", "Noto Sans", "Cantarell", "Ubuntu", sans-serif;
}
QWidget#playerCard, QWidget#sideCard {
    background-color: transparent;
}
QFrame#sepLine {
    background-color: #1e232c;
    border: none;
}
QFrame#transportBox {
    background-color: transparent;
    border: none;
}
QPushButton {
    background-color: transparent;
    border: none;
    border-radius: 8px;
    padding: 6px 10px;
    color: #9ba3b0;
    font-size: 12.5px;
    font-weight: 500;
}
QPushButton:hover {
    background-color: #1c212b;
    color: #e2e6ed;
}
QPushButton:checked {
    background-color: #182b31;
    color: #2bb8c6;
}
QPushButton#btnCyan {
    background-color: #2bb8c6;
    border: none;
    border-radius: 8px;
    color: #04161a;
    font-weight: 700;
}
QPushButton#btnCyan:hover {
    background-color: #3ccad8;
}
QPushButton#btnPlayMain {
    background-color: #2bb8c6;
    border: none;
    border-radius: 22px;
    color: #04161a;
    font-size: 16px;
    font-weight: 700;
}
QPushButton#btnPlayMain:hover {
    background-color: #3ccad8;
}
QLineEdit {
    background-color: #181c24;
    border: 1px solid #222732;
    border-radius: 8px;
    padding: 8px 12px;
    color: #e2e6ed;
    font-size: 12.5px;
}
QLineEdit:focus {
    border-color: #2bb8c6;
}
QSlider::groove:horizontal {
    height: 3px;
    background: #232833;
    border-radius: 1px;
}
QSlider::sub-page:horizontal {
    background: #2bb8c6;
    border-radius: 1px;
}
QSlider::handle:horizontal {
    background: #e2e6ed;
    width: 11px;
    height: 11px;
    margin: -4px 0;
    border-radius: 5px;
}
QTabWidget::pane {
    border: none;
    background: transparent;
}
QTabBar::tab {
    background: transparent;
    color: #8b929a;
    border: none;
    border-radius: 8px;
    padding: 6px 12px;
    margin-right: 4px;
    font-size: 12.5px;
    font-weight: 500;
}
QTabBar::tab:hover {
    background: #1c212b;
    color: #e2e6ed;
}
QTabBar::tab:selected {
    background: #182b31;
    color: #2bb8c6;
    font-weight: 600;
}
QListWidget {
    background: transparent;
    border: none;
    outline: none;
}
QListWidget::item {
    padding: 8px 10px;
    border-bottom: 1px solid #1a1f28;
    border-radius: 6px;
    font-size: 12.5px;
    color: #cfd5df;
}
QListWidget::item:hover {
    background: #1c212b;
}
QListWidget::item:selected {
    background: #182b31;
    color: #2bb8c6;
}
"""

WINAMP_QSS = """
QMainWindow, QWidget {
    background-color: #232736;
    color: #e4e6ec;
    font-family: "JetBrains Mono", "DejaVu Sans Mono", ui-monospace, monospace;
}
QWidget#playerCard, QWidget#sideCard {
    background-color: #232736;
}
QFrame#sepLine {
    background-color: #10121a;
    border-left: 1px solid #484e68;
}
QFrame#transportBox {
    background-color: #1b1e2b;
    border: 1px solid #454b66;
    border-radius: 3px;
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
QPushButton:hover {
    background-color: #414761;
    color: #ffffff;
}
QPushButton:pressed {
    background-color: #1c202e;
    border-color: #11131b;
}
QPushButton:checked {
    background-color: #192418;
    border-color: #00e800;
    color: #00e800;
}
QPushButton#btnCyan {
    background-color: #d8b448;
    border: 1px solid #f0d46a;
    border-bottom-color: #6b5414;
    border-right-color: #6b5414;
    border-radius: 3px;
    color: #141004;
    font-weight: 700;
}
QPushButton#btnCyan:hover {
    background-color: #e8c658;
}
QPushButton#btnPlayMain {
    background-color: #c8ccd6;
    border: 2px solid #eef1f7;
    border-bottom-color: #5e6372;
    border-right-color: #5e6372;
    border-radius: 4px;
    color: #101218;
    font-size: 15px;
    font-weight: 700;
}
QPushButton#btnPlayMain:hover {
    background-color: #dce0ea;
}
QLineEdit {
    background-color: #000000;
    border: 1px solid #454b66;
    border-radius: 2px;
    padding: 7px 10px;
    color: #00e800;
    font-size: 12px;
}
QLineEdit:focus {
    border-color: #e8c448;
}
QSlider::groove:horizontal {
    height: 6px;
    background: #0d0f17;
    border: 1px solid #424862;
    border-radius: 2px;
}
QSlider::sub-page:horizontal {
    background: #d8a830;
    border-radius: 1px;
}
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
QTabWidget::pane {
    border: 1px solid #454b66;
    background: #000000;
    border-radius: 2px;
}
QTabBar::tab {
    background: #2c3144;
    color: #b8bed0;
    border: 1px solid #4c526e;
    border-bottom: none;
    border-top-left-radius: 3px;
    border-top-right-radius: 3px;
    padding: 5px 11px;
    margin-right: 3px;
    font-size: 11.5px;
    font-weight: 600;
}
QTabBar::tab:hover {
    background: #383e56;
    color: #ffffff;
}
QTabBar::tab:selected {
    background: #000000;
    color: #00e800;
    border-color: #e8c448;
    font-weight: 700;
}
QListWidget {
    background: #000000;
    border: none;
    outline: none;
}
QListWidget::item {
    padding: 6px 8px;
    border-bottom: 1px solid #0e170e;
    border-radius: 0px;
    font-size: 12px;
    color: #00e800;
}
QListWidget::item:hover {
    background: #0a1b0a;
}
QListWidget::item:selected {
    background: #132c52;
    color: #ffffff;
}
"""


THEMES = {
    "pirata": ("◐", "Padrão", PIRATA_QSS, "#2bb8c6"),
    "winamp": ("◈", "Winamp", WINAMP_QSS, "#00e800"),
}
_grafite_style = Path(__file__).resolve().parents[2] / "desktop" / "calma-grafite.qss"
if _grafite_style.is_file():
    THEMES["grafite"] = ("◧", "Calma Grafite", _grafite_style.read_text(encoding="utf-8"), "#a6b8c5")


def _fmt_time(sec: float) -> str:
    s = max(0, int(sec))
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


class _CoverSignals(QObject):
    loaded = Signal(str, bytes)


class _CoverTask(QRunnable):
    def __init__(self, client: PirataClient, path: str, signals: _CoverSignals):
        super().__init__()
        self.client = client
        self.path = path
        self.signals = signals

    def run(self) -> None:
        data = self.client.get_bytes(self.path, timeout=4.0)
        if data:
            self.signals.loaded.emit(self.path, data)


class MainWindow(QMainWindow):
    def __init__(self, client: PirataClient, *, load_library: bool = True):
        super().__init__()
        self.client = client
        self._settings = QSettings("rede-off", "radio-pirata")
        self._theme = str(self._settings.value("theme", "pirata"))
        if self._theme not in THEMES:
            self._theme = "pirata"
        self.setWindowTitle("Rádio Pirata")
        self.resize(920, 680)
        if ICON_PATH.is_file():
            self.setWindowIcon(QIcon(str(ICON_PATH)))

        self.engine = MpvAudioEngine(self)
        self.engine.position_changed.connect(self._on_pos)
        self.engine.paused_changed.connect(self._on_paused)
        self.engine.eof_reached.connect(self._on_eof)
        self.engine.playback_failed.connect(self._on_playback_failed)

        self._queue: list[dict] = []
        self._queue_idx = -1
        self._shuffle = False
        self._repeat = 0  # 0: off, 1: all, 2: one
        self._speeds = [1.0, 1.25, 1.5, 0.75]
        self._speed_idx = 0
        self._seeking = False
        self._duration = 0.0
        self._vault_open = False

        self._cover_cache: dict[str, bytes] = {}
        self._cover_targets: dict[str, list[QListWidgetItem]] = {}
        self._current_cover_path: str | None = None
        self._cover_signals = _CoverSignals()
        self._cover_signals.loaded.connect(self._on_cover_loaded)
        self._pool = QThreadPool.globalInstance()

        self._lib_mode = "artists"  # artists | artist | album | search
        self._lib_artist: dict | None = None
        self._lib_album: dict | None = None
        self._pl_current: dict | None = None

        central = QWidget()
        self.setCentralWidget(central)
        self._panel_layout = QHBoxLayout(central)
        self._panel_layout.setContentsMargins(0, 0, 0, 0)
        self._panel_layout.setSpacing(0)
        self._compact_geometry: QRect | None = None

        # ---- Painel esquerdo: Player estilo Amberol ----
        self.player_card = QWidget()
        self.player_card.setObjectName("playerCard")
        self.player_card.setMinimumWidth(360)
        self.player_card.setMaximumWidth(420)
        pl = QVBoxLayout(self.player_card)
        pl.setContentsMargins(22, 16, 22, 20)
        pl.setSpacing(12)

        top_row = QHBoxLayout()
        top_row.setSpacing(8)
        self.btn_toggle_list = QPushButton("≡ Lista")
        self.btn_toggle_list.setCheckable(True)
        self.btn_toggle_list.setChecked(True)
        self.btn_toggle_list.clicked.connect(self._toggle_side_panel)

        btn_open = QPushButton("Abrir arquivos")
        btn_open.clicked.connect(self._choose_local_files)

        self.btn_rescan = QPushButton("↻")
        self.btn_rescan.setToolTip("Reescanear músicas")
        self.btn_rescan.clicked.connect(self._rescan)

        self.btn_vault = QPushButton("🔒")
        self.btn_vault.setToolTip("Cofre")
        self.btn_vault.clicked.connect(self._toggle_vault)

        self.btn_theme = QPushButton("◐")
        self.btn_theme.clicked.connect(self._toggle_theme)

        top_row.addWidget(self.btn_toggle_list)
        top_row.addWidget(btn_open)
        top_row.addStretch(1)
        top_row.addWidget(self.btn_theme)
        top_row.addWidget(self.btn_rescan)
        top_row.addWidget(self.btn_vault)
        pl.addLayout(top_row)

        self.lbl_cover = QLabel("♫")
        self.lbl_cover.setFixedSize(310, 310)
        self.lbl_cover.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_cover.setStyleSheet(
            "background: #1d2024; color: #2bb8c6; font-size: 64px; font-weight: 700; border-radius: 10px;"
        )
        pl.addWidget(self.lbl_cover, alignment=Qt.AlignmentFlag.AlignHCenter)

        self.wave = WaveformBars(count=34, read_level=self.engine.audio_level)
        pl.addWidget(self.wave)

        self.lbl_title = QLabel("Nenhuma faixa tocando")
        self.lbl_title.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_title.setWordWrap(True)
        self.lbl_title.setStyleSheet("background: transparent; font-size: 18px; font-weight: 700;")
        pl.addWidget(self.lbl_title)

        self.lbl_artist = QLabel("Rádio Pirata")
        self.lbl_artist.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_artist.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_artist.setStyleSheet("background: transparent; color: #8b929a; font-size: 13px;")
        pl.addWidget(self.lbl_artist)

        self.lbl_album = QLabel("escolha uma música na lista")
        self.lbl_album.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_album.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_album.setWordWrap(True)
        self.lbl_album.setStyleSheet("background: transparent; color: #8b929a; font-size: 12px;")
        pl.addWidget(self.lbl_album)

        seek_row = QHBoxLayout()
        seek_row.setSpacing(8)
        self.lbl_pos = QLabel("0:00")
        self.lbl_pos.setStyleSheet("background: transparent; color: #8b929a; font-size: 11px;")
        self.seek_slider = QSlider(Qt.Orientation.Horizontal)
        self.seek_slider.setRange(0, 1000)
        self.seek_slider.sliderPressed.connect(lambda: setattr(self, "_seeking", True))
        self.seek_slider.sliderReleased.connect(self._on_seek_released)
        self.lbl_dur = QLabel("0:00")
        self.lbl_dur.setStyleSheet("background: transparent; color: #8b929a; font-size: 11px;")
        seek_row.addWidget(self.lbl_pos)
        seek_row.addWidget(self.seek_slider, stretch=1)
        seek_row.addWidget(self.lbl_dur)
        pl.addLayout(seek_row)

        transport = QFrame()
        transport.setObjectName("transportBox")
        tr_lay = QHBoxLayout(transport)
        tr_lay.setContentsMargins(10, 10, 10, 10)
        tr_lay.setSpacing(8)

        self.btn_shuffle = QPushButton("aleatório")
        self.btn_shuffle.setCheckable(True)
        self.btn_shuffle.clicked.connect(self._toggle_shuffle)

        self.btn_prev = QPushButton("⏮")
        self.btn_prev.setFixedWidth(38)
        self.btn_prev.clicked.connect(self.play_prev)

        self.btn_play = QPushButton("▶")
        self.btn_play.setObjectName("btnPlayMain")
        self.btn_play.setFixedSize(44, 44)
        self.btn_play.clicked.connect(self.engine.toggle_pause)

        self.btn_next = QPushButton("⏭")
        self.btn_next.setFixedWidth(38)
        self.btn_next.clicked.connect(self.play_next)

        self.btn_repeat = QPushButton("repetir")
        self.btn_repeat.clicked.connect(self._cycle_repeat)

        tr_lay.addStretch(1)
        tr_lay.addWidget(self.btn_shuffle)
        tr_lay.addWidget(self.btn_prev)
        tr_lay.addWidget(self.btn_play)
        tr_lay.addWidget(self.btn_next)
        tr_lay.addWidget(self.btn_repeat)
        tr_lay.addStretch(1)
        pl.addWidget(transport)

        sec_row = QHBoxLayout()
        sec_row.setSpacing(8)
        btn_back10 = QPushButton("-10s")
        btn_back10.clicked.connect(lambda: self.engine.seek(-10))
        self.btn_speed = QPushButton("1x")
        self.btn_speed.clicked.connect(self._cycle_speed)
        btn_fwd10 = QPushButton("+10s")
        btn_fwd10.clicked.connect(lambda: self.engine.seek(10))
        sec_row.addStretch(1)
        sec_row.addWidget(btn_back10)
        sec_row.addWidget(self.btn_speed)
        sec_row.addWidget(btn_fwd10)
        sec_row.addStretch(1)
        pl.addLayout(sec_row)

        vol_row = QHBoxLayout()
        vol_row.setSpacing(8)
        self.btn_mute = QPushButton("som")
        self.btn_mute.clicked.connect(self._toggle_mute)
        self.vol_slider = QSlider(Qt.Orientation.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(100)
        self.vol_slider.valueChanged.connect(self.engine.set_volume)
        vol_row.addWidget(self.btn_mute)
        vol_row.addWidget(self.vol_slider, stretch=1)
        pl.addLayout(vol_row)

        self._panel_layout.addWidget(self.player_card)

        self.sep_line = QFrame()
        self.sep_line.setObjectName("sepLine")
        self.sep_line.setFixedWidth(1)
        self._panel_layout.addWidget(self.sep_line)

        # ---- Painel direito: Lista / Biblioteca / Playlists ----
        self.side_card = QWidget()
        self.side_card.setObjectName("sideCard")
        sl = QVBoxLayout(self.side_card)
        sl.setContentsMargins(18, 16, 18, 16)
        sl.setSpacing(10)

        search_row = QHBoxLayout()
        search_row.setSpacing(8)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("buscar músicas, álbuns, artistas...")
        self.search_input.returnPressed.connect(self._do_search)
        btn_search = QPushButton("buscar")
        btn_search.setObjectName("btnCyan")
        btn_search.clicked.connect(self._do_search)
        search_row.addWidget(self.search_input, stretch=1)
        search_row.addWidget(btn_search)
        sl.addLayout(search_row)

        self.tabs = QTabWidget()
        sl.addWidget(self.tabs, stretch=1)

        # Aba 0: Fila atual
        queue_tab = QWidget()
        ql = QVBoxLayout(queue_tab)
        ql.setContentsMargins(0, 8, 0, 0)
        self.queue_list = QListWidget()
        self.queue_list.itemClicked.connect(self._on_queue_clicked)
        ql.addWidget(self.queue_list)
        self.tabs.addTab(queue_tab, "Fila")

        # Aba 1: Biblioteca (Artistas -> Álbuns -> Faixas)
        lib_tab = QWidget()
        ll = QVBoxLayout(lib_tab)
        ll.setContentsMargins(0, 8, 0, 0)
        ll.setSpacing(8)

        lib_nav = QHBoxLayout()
        self.btn_lib_back = QPushButton("← voltar")
        self.btn_lib_back.clicked.connect(self._lib_go_back)
        self.btn_lib_back.hide()
        self.lbl_lib_title = QLabel("artistas")
        self.lbl_lib_title.setStyleSheet("color: #2bb8c6; font-weight: 700; font-size: 13px;")
        self.btn_play_all = QPushButton("▶ tocar tudo")
        self.btn_play_all.setObjectName("btnCyan")
        self.btn_play_all.clicked.connect(self._play_current_album)
        self.btn_play_all.hide()
        self.btn_start_service = QPushButton("Ligar rádio")
        self.btn_start_service.clicked.connect(self._start_service)
        self.btn_start_service.hide()
        lib_nav.addWidget(self.btn_lib_back)
        lib_nav.addWidget(self.lbl_lib_title, stretch=1)
        lib_nav.addWidget(self.btn_start_service)
        lib_nav.addWidget(self.btn_play_all)
        ll.addLayout(lib_nav)

        self.lib_list = QListWidget()
        self.lib_list.setIconSize(QSize(44, 44))
        self.lib_list.itemClicked.connect(self._on_lib_clicked)
        ll.addWidget(self.lib_list, stretch=1)
        self.tabs.addTab(lib_tab, "Biblioteca")

        # Aba 2: Playlists
        pl_tab = QWidget()
        pl_lay = QVBoxLayout(pl_tab)
        pl_lay.setContentsMargins(0, 8, 0, 0)
        pl_lay.setSpacing(8)

        pl_nav = QHBoxLayout()
        self.btn_pl_back = QPushButton("← playlists")
        self.btn_pl_back.clicked.connect(self._load_playlists)
        self.btn_pl_back.hide()
        self.lbl_pl_title = QLabel("playlists")
        self.lbl_pl_title.setStyleSheet("color: #2bb8c6; font-weight: 700; font-size: 13px;")
        self.btn_pl_play = QPushButton("▶ tocar")
        self.btn_pl_play.setObjectName("btnCyan")
        self.btn_pl_play.clicked.connect(self._play_current_playlist)
        self.btn_pl_play.hide()
        pl_nav.addWidget(self.btn_pl_back)
        pl_nav.addWidget(self.lbl_pl_title, stretch=1)
        pl_nav.addWidget(self.btn_pl_play)
        pl_lay.addLayout(pl_nav)

        self.pl_list = QListWidget()
        self.pl_list.itemClicked.connect(self._on_pl_clicked)
        pl_lay.addWidget(self.pl_list, stretch=1)
        self.tabs.addTab(pl_tab, "Playlists")

        self.tabs.setCurrentIndex(1 if load_library else 0)
        self._panel_layout.addWidget(self.side_card, stretch=1)

        self._apply_theme()
        self._setup_shortcuts()
        self._library_attempted = load_library
        self.tabs.currentChanged.connect(self._on_tab_changed)
        if load_library:
            QTimer.singleShot(50, self._bootstrap)

    def _setup_shortcuts(self) -> None:
        QShortcut(QKeySequence(Qt.Key.Key_Space), self, self._shortcut_pause)
        QShortcut(QKeySequence(Qt.Key.Key_Left), self, lambda: self._shortcut_seek(-10))
        QShortcut(QKeySequence(Qt.Key.Key_Right), self, lambda: self._shortcut_seek(10))
        QShortcut(QKeySequence("M"), self, self._toggle_mute)
        QShortcut(QKeySequence("L"), self, self._toggle_list_shortcut)
        QShortcut(QKeySequence("/"), self, self._focus_search)
        QShortcut(QKeySequence.StandardKey.Open, self, self._choose_local_files)

    def _choose_local_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self, "Abrir músicas", str(Path.home()),
            "Áudio (*.mp3 *.flac *.ogg *.oga *.opus *.m4a *.m4b *.aac *.wav *.wma *.aiff *.ape *.mka);;Todos os arquivos (*)",
        )
        if files:
            self.open_local_files(files)

    def open_local_files(self, files: list[str]) -> None:
        paths = [path for name in files if (path := Path(name).absolute()).is_file()]
        if not paths:
            self.statusBar().showMessage("Nenhum arquivo local disponível para abrir.", 6000)
            return
        self.tabs.setCurrentIndex(0)
        self._set_queue_and_play([
            {"title": path.stem, "artist": "Arquivo local", "album": path.parent.name, "local_path": str(path)}
            for path in paths
        ], 0)
        if len(paths) != len(files):
            self.statusBar().showMessage("Alguns arquivos não puderam ser abertos.", 6000)

    def _on_tab_changed(self, index: int) -> None:
        if index > 0 and not self._library_attempted:
            self._library_attempted = True
            self._bootstrap()

    def _shortcut_pause(self) -> None:
        if not self.search_input.hasFocus():
            self.engine.toggle_pause()

    def _shortcut_seek(self, sec: float) -> None:
        if not self.search_input.hasFocus():
            self.engine.seek(sec)

    def _toggle_list_shortcut(self) -> None:
        if not self.search_input.hasFocus():
            self.btn_toggle_list.click()

    def _focus_search(self) -> None:
        if not self.side_card.isVisible():
            self.btn_toggle_list.setChecked(True)
            self._toggle_side_panel(True)
        self.search_input.setFocus()
        self.search_input.selectAll()

    def _toggle_side_panel(self, visible: bool) -> None:
        if visible == (not self.side_card.isHidden()):
            return
        if visible:
            compact = self.geometry()
            self._compact_geometry = compact
            frame = self.frameGeometry()
            available = self.screen().availableGeometry()
            room_left = frame.left() - available.left()
            room_right = available.right() - frame.right()
            width = max(compact.width(), min(900, compact.width() + room_left + room_right))
            extra = width - compact.width()
            open_left = extra > room_right and room_left > room_right
            # Só desloca a janela expandida se nenhum lado tiver espaço para a lista toda.
            preferred_x = compact.x() - extra if open_left else compact.x()
            left = compact.x() - room_left
            right = compact.x() + room_right - extra
            expanded = QRect(max(left, min(preferred_x, right)), compact.y(), width, compact.height())

            direction = QHBoxLayout.Direction.RightToLeft if open_left else QHBoxLayout.Direction.LeftToRight
            self._panel_layout.setDirection(direction)
            self.setMaximumWidth(16777215)
            self.player_card.setFixedWidth(compact.width())
            self.side_card.show()
            self.sep_line.show()
            self.setMinimumWidth(min(780, width))
            self.setGeometry(expanded)
        else:
            compact = self._compact_geometry or QRect(self.geometry().topLeft(), QSize(390, self.height()))
            self.side_card.hide()
            self.sep_line.hide()
            self.player_card.setMinimumWidth(360)
            self.player_card.setMaximumWidth(16777215)
            self.setMinimumWidth(360)
            self.setMaximumWidth(420)
            self.setGeometry(compact)

    def _bootstrap(self) -> None:
        try:
            st = self.client.state()
            self._vault_open = bool(st.get("open", False))
            self.btn_vault.setText("🔓" if self._vault_open else "🔒")
        except PirataError as e:
            self._show_offline(str(e))
            return
        self._load_artists()
        self._load_playlists()

    def _show_offline(self, msg: str) -> None:
        self.lbl_lib_title.setText("Biblioteca offline")
        self.btn_start_service.show()
        self.statusBar().showMessage(msg, 6000)

    def _start_service(self) -> None:
        sh = Path(__file__).resolve().parent.parent / "radiox.sh"
        if sh.is_file():
            subprocess.Popen([str(sh), "start"])
            QTimer.singleShot(3000, self._bootstrap)

    def _rescan(self) -> None:
        try:
            self.client.rescan()
            QTimer.singleShot(1200, self._bootstrap)
        except PirataError as e:
            QMessageBox.warning(self, "Rádio Pirata", str(e))

    def _toggle_vault(self) -> None:
        if self._vault_open:
            try:
                self.client.lock()
            except PirataError:
                pass
            self._bootstrap()
            return
        pin, ok = QInputDialog.getText(self, "Cofre", "Digite o PIN do cofre:", QLineEdit.EchoMode.Password)
        if not ok or not pin:
            return
        try:
            self.client.unlock(pin)
            self._bootstrap()
        except PirataError as e:
            QMessageBox.warning(self, "Cofre", str(e))

    # ---- Capas assíncronas ----
    def _request_cover(self, path: str, item: QListWidgetItem | None = None) -> None:
        if path in self._cover_cache:
            if item is not None:
                self._apply_item_icon(item, self._cover_cache[path])
            if path == self._current_cover_path:
                self._apply_main_cover(self._cover_cache[path])
            return
        if item is not None:
            self._cover_targets.setdefault(path, []).append(item)
        self._pool.start(_CoverTask(self.client, path, self._cover_signals))

    def _on_cover_loaded(self, path: str, data: bytes) -> None:
        self._cover_cache[path] = data
        for item in self._cover_targets.pop(path, []):
            try:
                self._apply_item_icon(item, data)
            except RuntimeError:
                pass
        if path == self._current_cover_path:
            self._apply_main_cover(data)

    def _apply_item_icon(self, item: QListWidgetItem, data: bytes) -> None:
        pix = QPixmap()
        if pix.loadFromData(data):
            item.setIcon(QIcon(pix.scaled(44, 44, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)))

    def _apply_main_cover(self, data: bytes) -> None:
        pix = QPixmap()
        if pix.loadFromData(data):
            scaled = pix.scaled(
                self.lbl_cover.size(),
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            self.lbl_cover.setPixmap(scaled)

    # ---- Biblioteca & Playlists ----
    def _load_artists(self) -> None:
        self._lib_mode = "artists"
        self.btn_lib_back.hide()
        self.btn_play_all.hide()
        self.btn_start_service.hide()
        self.lbl_lib_title.setText("artistas")
        self._cover_targets.clear()
        self.lib_list.clear()
        try:
            artists = self.client.artists()
        except PirataError as e:
            QMessageBox.warning(self, "Rádio Pirata", str(e))
            return
        for ar in artists:
            item = QListWidgetItem(f"{ar['name']}  ({ar.get('albums', 0)} álbuns)")
            item.setData(Qt.ItemDataRole.UserRole, ("artist", ar["id"]))
            self.lib_list.addItem(item)
            if ar.get("cov"):
                self._request_cover(self.client.cover_path("artist", ar["id"]), item)

    def _load_artist(self, artist_id: str) -> None:
        try:
            data = self.client.artist(artist_id)
        except PirataError as e:
            QMessageBox.warning(self, "Rádio Pirata", str(e))
            return
        self._lib_mode = "artist"
        self._lib_artist = data
        self.btn_lib_back.show()
        self.btn_play_all.hide()
        self.lbl_lib_title.setText(data["name"])
        self._cover_targets.clear()
        self.lib_list.clear()
        for al in data.get("albums", []):
            item = QListWidgetItem(f"{al['name']}  ({al.get('tracks', 0)} faixas)")
            item.setData(Qt.ItemDataRole.UserRole, ("album", al["id"]))
            self.lib_list.addItem(item)
            if al.get("cov"):
                self._request_cover(self.client.cover_path("album", al["id"]), item)

    def _load_album(self, album_id: str) -> None:
        try:
            data = self.client.album(album_id)
        except PirataError as e:
            QMessageBox.warning(self, "Rádio Pirata", str(e))
            return
        self._lib_mode = "album"
        self._lib_album = data
        self.btn_lib_back.show()
        self.btn_play_all.show()
        self.lbl_lib_title.setText(f"{data['artist']} — {data['name']}")
        self._cover_targets.clear()
        self.lib_list.clear()
        tracks = data.get("tracks", [])
        for idx, tr in enumerate(tracks, start=1):
            item = QListWidgetItem(f"{idx:02d}  {tr['title']}")
            item.setData(Qt.ItemDataRole.UserRole, ("track", idx - 1, tracks))
            self.lib_list.addItem(item)

    def _do_search(self) -> None:
        q = self.search_input.text().strip()
        if not q:
            self._load_artists()
            self.tabs.setCurrentIndex(1)
            return
        try:
            res = self.client.search(q)
        except PirataError as e:
            QMessageBox.warning(self, "Busca", str(e))
            return
        self._lib_mode = "search"
        self.btn_lib_back.show()
        self.btn_play_all.hide()
        self.lbl_lib_title.setText(f'busca: "{q}"')
        self._cover_targets.clear()
        self.lib_list.clear()
        self.tabs.setCurrentIndex(1)

        for ar in res.get("artists", []):
            item = QListWidgetItem(f"👤 {ar['name']}")
            item.setData(Qt.ItemDataRole.UserRole, ("artist", ar["id"]))
            self.lib_list.addItem(item)
        for al in res.get("albums", []):
            item = QListWidgetItem(f"💿 {al['name']}")
            item.setData(Qt.ItemDataRole.UserRole, ("album", al["id"]))
            self.lib_list.addItem(item)
        tracks = res.get("tracks", [])
        for idx, tr in enumerate(tracks):
            item = QListWidgetItem(f"♫ {tr['title']} — {tr.get('artist', '')}")
            item.setData(Qt.ItemDataRole.UserRole, ("track", idx, tracks))
            self.lib_list.addItem(item)

    def _lib_go_back(self) -> None:
        if self._lib_mode == "album" and self._lib_artist:
            self._load_artist(self._lib_artist["id"])
        else:
            self._load_artists()

    def _on_lib_clicked(self, item: QListWidgetItem) -> None:
        payload = item.data(Qt.ItemDataRole.UserRole)
        if not payload:
            return
        kind = payload[0]
        if kind == "artist":
            self._load_artist(payload[1])
        elif kind == "album":
            self._load_album(payload[1])
        elif kind == "track":
            _, idx, tracks = payload
            self._set_queue_and_play(tracks, idx)

    def _play_current_album(self) -> None:
        if self._lib_album and self._lib_album.get("tracks"):
            self._set_queue_and_play(self._lib_album["tracks"], 0)

    def _load_playlists(self) -> None:
        self._pl_current = None
        self.btn_pl_back.hide()
        self.btn_pl_play.hide()
        self.lbl_pl_title.setText("playlists")
        self.pl_list.clear()
        try:
            pls = self.client.playlists()
        except PirataError:
            return
        for p in pls:
            item = QListWidgetItem(f"{p['name']}  ({p.get('n', 0)} faixas)")
            item.setData(Qt.ItemDataRole.UserRole, ("pl", p["id"]))
            self.pl_list.addItem(item)

    def _on_pl_clicked(self, item: QListWidgetItem) -> None:
        payload = item.data(Qt.ItemDataRole.UserRole)
        if not payload:
            return
        if payload[0] == "pl":
            try:
                data = self.client.playlist(payload[1])
            except PirataError as e:
                QMessageBox.warning(self, "Playlist", str(e))
                return
            self._pl_current = data
            self.btn_pl_back.show()
            self.btn_pl_play.show()
            self.lbl_pl_title.setText(data["name"])
            self.pl_list.clear()
            tracks = data.get("tracks", [])
            for idx, tr in enumerate(tracks, start=1):
                ti = QListWidgetItem(f"{idx:02d}  {tr['title']} — {tr.get('artist', '')}")
                ti.setData(Qt.ItemDataRole.UserRole, ("track", idx - 1, tracks))
                self.pl_list.addItem(ti)
        elif payload[0] == "track":
            _, idx, tracks = payload
            self._set_queue_and_play(tracks, idx)

    def _play_current_playlist(self) -> None:
        if self._pl_current and self._pl_current.get("tracks"):
            self._set_queue_and_play(self._pl_current["tracks"], 0)

    # ---- Fila & Reprodução ----
    def _set_queue_and_play(self, tracks: list[dict], index: int) -> None:
        self._queue = list(tracks)
        self._refresh_queue_widget()
        self._play_index(index)

    def _refresh_queue_widget(self) -> None:
        self.queue_list.clear()
        for idx, tr in enumerate(self._queue, start=1):
            item = QListWidgetItem(f"{idx:02d}  {tr['title']} — {tr.get('artist', '')}")
            item.setData(Qt.ItemDataRole.UserRole, idx - 1)
            self.queue_list.addItem(item)

    def _on_queue_clicked(self, item: QListWidgetItem) -> None:
        idx = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(idx, int):
            self._play_index(idx)

    def _play_index(self, idx: int) -> None:
        if not (0 <= idx < len(self._queue)):
            return
        self._queue_idx = idx
        tr = self._queue[idx]
        self.queue_list.setCurrentRow(idx)

        self.lbl_title.setText(tr["title"])
        self.lbl_artist.setText(tr.get("artist") or "Artista desconhecido")
        self.lbl_album.setText(tr.get("album") or "")
        self.setWindowTitle(f"{tr['title']} — Rádio Pirata")

        self.lbl_cover.clear()
        self.lbl_cover.setText((tr["title"][:1] or "♫").upper())
        if tr.get("cov") and tr.get("album_id"):
            cov_path = self.client.cover_path("album", tr["album_id"])
            self._current_cover_path = cov_path
            self._request_cover(cov_path)
        else:
            self._current_cover_path = None

        if local_path := tr.get("local_path"):
            self.engine.play_url(local_path)
        else:
            self.engine.play_url(self.client.stream_url(tr["id"]), self.client.cookie_header())
        self.wave.set_playing(True)

    def play_next(self) -> None:
        if not self._queue:
            return
        if self._shuffle and len(self._queue) > 1:
            choices = [i for i in range(len(self._queue)) if i != self._queue_idx]
            self._play_index(random.choice(choices))
            return
        nxt = self._queue_idx + 1
        if nxt < len(self._queue):
            self._play_index(nxt)
        elif self._repeat == 1:
            self._play_index(0)

    def play_prev(self) -> None:
        if not self._queue:
            return
        if self._queue_idx > 0:
            self._play_index(self._queue_idx - 1)
        elif self._repeat == 1:
            self._play_index(len(self._queue) - 1)

    def _on_eof(self) -> None:
        self.wave.set_playing(False)
        if self._repeat == 2 and self._queue_idx >= 0:
            self._play_index(self._queue_idx)
        else:
            self.play_next()

    def _on_playback_failed(self) -> None:
        self.wave.set_playing(False)
        self.statusBar().showMessage("Não foi possível reproduzir esta faixa.", 6000)

    def _toggle_theme(self) -> None:
        themes = list(THEMES)
        self._theme = themes[(themes.index(self._theme) + 1) % len(themes)]
        self._settings.setValue("theme", self._theme)
        self._apply_theme()

    def _apply_theme(self) -> None:
        icon, label, qss, _ = THEMES[self._theme]
        self.setStyleSheet(qss)
        self.btn_theme.setText(icon)
        self.btn_theme.setToolTip(f"Tema: {label} (clique para trocar)")
        self.wave.set_theme(self._theme)
        self._update_repeat_style()
        if self._theme == "grafite":
            self.lbl_cover.setStyleSheet(
                "background: #1a1c1d; color: #8d9ca7; font-size: 64px; font-weight: 700; "
                "border: 1px solid #414446; border-radius: 5px;"
            )
            self.lbl_title.setStyleSheet(
                "background: #191b1c; color: #e1e3e3; font-size: 16px; font-weight: 700; "
                "padding: 6px 10px; border: 1px solid #44484a; border-radius: 4px;"
            )
            self.lbl_artist.setStyleSheet("color: #c3ccd2; font-size: 13px; font-weight: 600;")
            self.lbl_album.setStyleSheet("color: #aeb7bd; font-size: 12px;")
            clock_style = ("background: #191b1c; color: #c6d2db; font-size: 12px; "
                           "padding: 2px 5px; border: 1px solid #45484a; border-radius: 3px;")
            self.lbl_pos.setStyleSheet(clock_style)
            self.lbl_dur.setStyleSheet(clock_style)
            self.lbl_lib_title.setStyleSheet("color: #bdc7ce; font-weight: 700;")
            self.lbl_pl_title.setStyleSheet("color: #bdc7ce; font-weight: 700;")
        elif self._theme == "winamp":
            self.lbl_cover.setStyleSheet(
                "background: #000000; color: #00e800; font-size: 64px; font-weight: 700; "
                "border: 1px solid #454b66; border-radius: 3px;"
            )
            self.lbl_title.setStyleSheet(
                "background: #000000; color: #00e800; font-size: 16px; font-weight: 700; "
                "padding: 6px 10px; border: 1px solid #454b66; border-radius: 2px;"
            )
            self.lbl_artist.setStyleSheet("background: transparent; color: #e8c448; font-size: 12px; font-weight: 600;")
            self.lbl_album.setStyleSheet("background: transparent; color: #9aa2bc; font-size: 11px;")
            self.lbl_pos.setStyleSheet(
                "background: #000000; color: #00e800; font-size: 12px; font-weight: 700; "
                "padding: 2px 6px; border: 1px solid #454b66;"
            )
            self.lbl_dur.setStyleSheet(
                "background: #000000; color: #00e800; font-size: 12px; font-weight: 700; "
                "padding: 2px 6px; border: 1px solid #454b66;"
            )
            self.lbl_lib_title.setStyleSheet("color: #e8c448; font-weight: 700; font-size: 13px;")
            self.lbl_pl_title.setStyleSheet("color: #e8c448; font-weight: 700; font-size: 13px;")
        else:
            self.lbl_cover.setStyleSheet(
                "background: #1d2024; color: #2bb8c6; font-size: 64px; font-weight: 700; border-radius: 10px;"
            )
            self.lbl_title.setStyleSheet("background: transparent; font-size: 18px; font-weight: 700;")
            self.lbl_artist.setStyleSheet("background: transparent; color: #8b929a; font-size: 13px;")
            self.lbl_album.setStyleSheet("background: transparent; color: #8b929a; font-size: 12px;")
            self.lbl_pos.setStyleSheet("background: transparent; color: #8b929a; font-size: 11px;")
            self.lbl_dur.setStyleSheet("background: transparent; color: #8b929a; font-size: 11px;")
            self.lbl_lib_title.setStyleSheet("color: #2bb8c6; font-weight: 700; font-size: 13px;")
            self.lbl_pl_title.setStyleSheet("color: #2bb8c6; font-weight: 700; font-size: 13px;")

    def _toggle_shuffle(self) -> None:
        self._shuffle = self.btn_shuffle.isChecked()

    def _cycle_repeat(self) -> None:
        self._repeat = (self._repeat + 1) % 3
        labels = ["repetir", "repetir ∞", "repetir 1"]
        self.btn_repeat.setText(labels[self._repeat])
        self._update_repeat_style()

    def _update_repeat_style(self) -> None:
        if self._repeat:
            cor = THEMES[self._theme][3]
            self.btn_repeat.setStyleSheet(f"border-color: {cor}; color: {cor};")
        else:
            self.btn_repeat.setStyleSheet("")

    def _cycle_speed(self) -> None:
        self._speed_idx = (self._speed_idx + 1) % len(self._speeds)
        sp = self._speeds[self._speed_idx]
        self.engine.set_speed(sp)
        self.btn_speed.setText(f"{sp:g}x")

    def _toggle_mute(self) -> None:
        muted = self.engine.toggle_mute()
        self.btn_mute.setText("mudo" if muted else "som")

    def _on_pos(self, pos: float, dur: float) -> None:
        self._duration = dur
        if not self._seeking and dur > 0:
            self.seek_slider.setValue(int(min(1.0, max(0.0, pos / dur)) * 1000))
        self.lbl_pos.setText(_fmt_time(pos))
        self.lbl_dur.setText(_fmt_time(dur))

    def _on_seek_released(self) -> None:
        self._seeking = False
        if self._duration > 0:
            target = (self.seek_slider.value() / 1000.0) * self._duration
            self.engine.seek_abs(target)

    def _on_paused(self, paused: bool) -> None:
        self.btn_play.setText("▶" if paused else "⏸")
        self.wave.set_playing(not paused and self._queue_idx >= 0)

    def closeEvent(self, event) -> None:
        self.engine.shutdown()
        super().closeEvent(event)

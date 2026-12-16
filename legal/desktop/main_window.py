"""Biblioteca local e remota, cofre e leitura."""
from hashlib import sha256
from pathlib import Path
import unicodedata

from PySide6.QtCore import QBuffer, QSettings, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPalette, QIcon, QImageReader, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListView, QListWidget,
    QListWidgetItem, QStackedWidget, QTabBar,
    QVBoxLayout, QWidget,
)
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from api_client import Client
import book_theme as theme
from readers import EpubReader, PdfReader, button


FORMATS = {".epub", ".pdf"}
BOOK_FILTER = "Livros (*.epub *.pdf *.EPUB *.PDF)"
META = Qt.ItemDataRole.UserRole


def plain(text=""):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    return label


def folded(text):
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))


def cover_icon(raw):
    buffer = QBuffer()
    buffer.setData(raw)
    buffer.open(QBuffer.OpenModeFlag.ReadOnly)
    reader = QImageReader(buffer)
    bounds = reader.size()
    if not bounds.isValid() or bounds.width() * bounds.height() > 18_000_000:
        return None
    bounds.scale(QSize(152, 205), Qt.AspectRatioMode.KeepAspectRatio)
    reader.setScaledSize(bounds)
    result = reader.read()
    return QIcon(QPixmap.fromImage(result)) if not result.isNull() else None


class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("legal")
        self.setWindowTitle("Lêgal")
        self.resize(990, 690)
        self.setMinimumSize(680, 450)
        self.settings = QSettings()
        self.color, self.light = theme.load_appearance(self.settings)
        self.accent = theme.COLORS[self.color]
        self._apply_theme()
        self.client = Client(self)
        self.unlocked = False
        self.configured = False
        self.vault_busy = False
        self.vault_serial = 0
        self.view_serial = 0
        self.read_serial = 0
        self.path = ""
        self.remote_recent = False
        self.local_root = None
        self.local_folder = None
        self.cover_requests = set()
        self.reader = None
        self.open_item = None
        self.loading_item = None
        self.current_read_reply = None
        self.reading = {}
        self.progress_queue = {}
        self.progress_inflight = set()
        self.close_pending = False
        self.closed = False

        self.search_timer = self.timer(260, self.refresh, single=True)
        self.cover_timer = self.timer(85, self.load_covers, single=True)
        self.save_timer = self.timer(650, self.save_position, single=True)
        self.vault_timer = self.timer(30_000, self.check_vault)
        self._build()
        self.setFocus()
        root = self.settings.value("local_root", "")
        if root:
            self.local_root = self.local_folder = Path(root)
        self.check_vault()
        self.refresh()

    def timer(self, interval, slot, single=False):
        timer = QTimer(self)
        timer.setInterval(interval)
        timer.setSingleShot(single)
        timer.timeout.connect(slot)
        return timer

    def _apply_theme(self):
        app = QApplication.instance()
        palette = app.palette()
        palette.setColor(QPalette.ColorRole.Highlight, QColor(self.accent))
        palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#111315"))
        app.setPalette(palette)
        app.setStyleSheet(theme.stylesheet(self.accent, theme.QSS))

    def appearance(self):
        dialog = theme.Appearance(self)
        dialog.exec()
        dialog.deleteLater()

    def set_appearance(self, color, light):
        if (color, light) == (self.color, self.light):
            return
        changed = color != self.color
        self.color, self.light = color, light
        self.accent = theme.COLORS[color]
        if changed:
            self._apply_theme()
            self.items.viewport().update()
        self.bar.update()
        theme.save_appearance(self.settings, color, light)

    def _build(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        frame = theme.FloatingFrame(self)
        outer.addWidget(frame)
        root = QVBoxLayout(frame)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(16)
        self.bar = theme.GlassPanel()
        top = QHBoxLayout(self.bar)
        top.setContentsMargins(16, 12, 16, 12)
        top.setSpacing(6)
        logo = plain("Lêgal")
        logo.setObjectName("wordmark")
        self.logo = logo
        top.addWidget(logo)
        self.tabs = QTabBar()
        self.tabs.setExpanding(False)
        self.tabs.setDrawBase(False)
        self.tabs.addTab("Biblioteca")
        self.tabs.addTab("Locais")
        self.tabs.currentChanged.connect(self.change_tab)
        top.addWidget(self.tabs)
        top.addStretch(1)
        self.vault_button = button("Cofre", self.toggle_vault)
        top.addWidget(self.vault_button)
        top.addWidget(button("Servidor", self.configure_server))
        self.theme_button = button("◐  Aparência", self.appearance)
        self.theme_button.setAccessibleName("Aparência")
        self.theme_button.setToolTip("Aparência")
        top.addWidget(self.theme_button)
        top.addWidget(frame.controls())
        root.addWidget(self.bar)

        self.stack = QStackedWidget()
        self.library = QWidget()
        self.stack.addWidget(self.library)
        pages = QVBoxLayout()
        pages.setContentsMargins(12, 0, 12, 0)
        pages.addWidget(self.stack)
        root.addLayout(pages, 1)

        col = QVBoxLayout(self.library)
        col.setContentsMargins(4, 0, 4, 0)
        col.setSpacing(12)
        actions = QHBoxLayout()
        self.up = button("Voltar pasta", self.go_up)
        actions.addWidget(self.up)
        self.recent = button("Continuar lendo", self.show_recent)
        self.recent.setCheckable(True)
        actions.addWidget(self.recent)
        self.folder_button = button("Escolher pasta…", self.choose_folder)
        actions.addWidget(self.folder_button)
        open_book = button("Abrir arquivo", self.choose_file)
        open_book.setObjectName("btnGold")
        actions.addWidget(open_book)
        actions.setSpacing(8)
        self.query = QLineEdit()
        self.query.setAccessibleName("Buscar livros")
        self.query.setPlaceholderText("Buscar livros…")
        self.query.setClearButtonEnabled(True)
        self.query.textChanged.connect(lambda: self.search_timer.start())
        actions.addWidget(self.query, 1)
        actions.addWidget(button("Atualizar", self.refresh))
        col.addLayout(actions)
        self.heading = theme.Heading("sectionHeading")
        col.addWidget(self.heading)
        self.items = QListWidget()
        self.items.setViewMode(QListView.ViewMode.IconMode)
        self.items.setResizeMode(QListView.ResizeMode.Adjust)
        self.items.setMovement(QListView.Movement.Static)
        self.items.setWordWrap(True)
        self.items.setUniformItemSizes(True)
        self.items.setObjectName("shelf")
        self.empty = plain()
        self.empty.setObjectName("empty")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        self.empty.hide()
        col.addWidget(self.empty, 1)
        self.items.setAccessibleName("Estante")
        self.items.setMouseTracking(True)
        self.items.setItemDelegate(theme.ShelfDelegate(self.items))
        self.items.setGridSize(QSize(174, 252))
        self.items.setIconSize(QSize(118, 148))
        self.items.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        self.items.itemActivated.connect(self.activate)
        self.items.verticalScrollBar().valueChanged.connect(lambda: self.cover_timer.start())
        col.addWidget(self.items, 1)

        self.reading_page = QWidget()
        self.stack.addWidget(self.reading_page)
        self.reading_layout = QVBoxLayout(self.reading_page)
        self.reading_layout.setContentsMargins(0, 0, 0, 0)
        reading_bar = QHBoxLayout()
        reading_bar.addWidget(button("Voltar à biblioteca", self.back_to_library))
        self.title = theme.Heading("bookTitle")
        reading_bar.addWidget(self.title, 1)
        self.reading_layout.addLayout(reading_bar)
        self.status = plain()
        self.status.setObjectName("mensagem")
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        open_file = QShortcut(QKeySequence.StandardKey.Open, self)
        open_file.activated.connect(self.choose_file)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.logo.setVisible(self.width() >= 790)
        self.theme_button.setText("◐" if self.width() < 900 else "◐  Aparência")
        self.up.setText("←" if self.width() < 820 else "←  Voltar")
        self.up.setAccessibleName("Voltar à pasta anterior")
        self.up.setToolTip("Voltar à pasta anterior")

    def local(self):
        return self.tabs.currentIndex() == 1

    def change_tab(self):
        self.back_to_library(refresh=False)
        self.query.blockSignals(True)
        self.query.clear()
        self.query.blockSignals(False)
        self.remote_recent = False
        self.refresh()

    def connect_state(self):
        if self.vault_busy:
            self.vault_button.setText("Cofre…")
        else:
            self.vault_button.setText("Trancar cofre" if self.unlocked else "Abrir cofre")
        self.vault_button.setEnabled(not self.vault_busy)
        self.vault_button.setToolTip("Cofre da biblioteca no servidor")

    def check_vault(self):
        if self.vault_busy or self.closed:
            return
        serial = self.vault_serial

        def received(data, error, _code):
            if self.closed or serial != self.vault_serial:
                return
            was_open = self.unlocked
            self.configured = bool(data and data.get("configured"))
            self.unlocked = bool(data and data.get("unlocked"))
            if was_open and not self.unlocked:
                self.restrict_vault()
                self.status.setText("O cofre foi fechado.")
            self.connect_state()
        self.client.json("/api/vault", received)

    def restrict_vault(self, *, clear_cookie=True):
        self.vault_timer.stop()
        if clear_cookie:
            self.client.cookies.clear()
        self.view_serial += 1
        self.cancel_covers()
        for path in [key for key, position in self.reading.items() if position.get("private")]:
            self.reading.pop(path, None)
            self.progress_queue.pop(path, None)
        if any(item and item.get("remote") and item.get("private") for item in (self.open_item, self.loading_item)):
            self.back_to_library(save=False, refresh=False)
        if not self.local():
            self.items.clear()
            self.path = ""
            if clear_cookie:
                self.refresh()

    def toggle_vault(self):
        if self.unlocked:
            self.vault_serial += 1
            self.vault_busy = True
            self.unlocked = False
            serial = self.vault_serial
            self.connect_state()

            def locked(_data, _error, _code):
                if not self.closed and serial == self.vault_serial:
                    self.vault_busy = False
                    self.client.cookies.clear()
                    self.connect_state()
                    self.refresh()
            self.client.json("/api/vault/lock", locked, method="POST")
            self.restrict_vault(clear_cookie=False)
            return
        pin, accepted = QInputDialog.getText(self, "Cofre do Lêgal", "PIN", QLineEdit.EchoMode.Password)
        if not accepted or not pin:
            return
        self.vault_serial += 1
        serial = self.vault_serial
        self.vault_busy = True
        self.connect_state()

        def opened(data, error, _code):
            if self.closed or serial != self.vault_serial:
                return
            self.vault_busy = False
            self.unlocked = bool(data and data.get("ok"))
            self.connect_state()
            if self.unlocked:
                self.vault_timer.start()
                if not self.local() and self.stack.currentWidget() is self.library:
                    self.refresh()
                self.status.setText("Cofre aberto.")
            else:
                self.status.setText(error or "Não consegui abrir o cofre.")
        self.client.json("/api/vault/unlock", opened, method="POST", body={"pin": pin})

    def configure_server(self):
        url, accepted = QInputDialog.getText(
            self, "Servidor do Lêgal", "Endereço", text=self.client.url,
        )
        if not accepted or url.strip() in (self.client.url, self.client.url + "/"):
            return
        try:
            address = self.client.validate_server(url)
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        if not self.local():
            self.back_to_library(save=False, refresh=False)
        self.vault_serial += 1
        self.view_serial += 1
        self.progress_queue.clear()
        self.client.set_server(address)
        self.settings.setValue("server", address)
        self.vault_busy = self.unlocked = False
        self.vault_timer.stop()
        self.reading.clear()
        self.path = ""
        self.connect_state()
        self.check_vault()
        self.refresh()

    def choose_folder(self):
        picked = QFileDialog.getExistingDirectory(self, "Escolher pasta de livros",
                                                   str(self.local_folder or Path.home()))
        if picked:
            self.local_root = self.local_folder = Path(picked)
            self.settings.setValue("local_root", picked)
            self.tabs.setCurrentIndex(1)
            self.refresh()

    def choose_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Abrir livro", str(self.local_folder or Path.home()), BOOK_FILTER)
        if path:
            self.open_local_file(path)

    def open_local_file(self, path):
        file = Path(path).expanduser().absolute()
        if file.suffix.lower() not in FORMATS or not file.is_file():
            self.status.setText("Escolha um arquivo EPUB ou PDF.")
            return
        self.tabs.setCurrentIndex(1)
        self.open_book({"path": str(file), "title": file.stem, "type": file.suffix[1:].lower(), "remote": False})

    def go_up(self):
        if self.local():
            if self.local_folder and self.local_folder != self.local_root:
                self.local_folder = self.local_folder.parent
        else:
            self.remote_recent = False
            self.path = self.path.rpartition("/")[0]
        self.refresh()

    def show_recent(self, enabled):
        self.remote_recent = enabled
        self.query.clear()
        self.refresh()

    def cancel_covers(self):
        for reply in self.cover_requests.copy():
            reply.abort()
        self.cover_requests.clear()

    def show_empty(self, message):
        self.empty.setText(message)
        self.empty.setVisible(bool(message))
        self.items.setVisible(not message)

    def refresh(self):
        if self.closed or self.stack.currentWidget() is not self.library:
            return
        self.show_empty("")
        self.search_timer.stop()
        self.view_serial += 1
        serial = self.view_serial
        self.cancel_covers()
        self.items.clear()
        self.folder_button.setVisible(self.local())
        self.recent.setVisible(not self.local())
        self.recent.setChecked(self.remote_recent and not self.query.text().strip())
        query = self.query.text().strip()
        if self.local():
            self.up.setEnabled(bool(self.local_folder and self.local_folder != self.local_root))
            self.show_local(query)
            return
        if self.vault_busy and not self.unlocked:
            return
        self.up.setEnabled(bool(self.path or self.remote_recent))
        endpoint, params = ("/api/search", {"q": query}) if query else (
            ("/api/recent", {"limit": 24}) if self.remote_recent else ("/api/browse", {"path": self.path})
        )
        self.heading.setText("Busca na biblioteca" if query else (
            "Continuar lendo" if self.remote_recent else self.path.replace("/", " › ") or "Biblioteca"))
        self.status.setText("Consultando a biblioteca…")

        def received(data, error, code):
            if self.closed or self.view_serial != serial:
                return
            if error:
                self.show_empty("Biblioteca indisponível. Use Locais para ler livros deste computador.")
                self.status.setText(error)
                return
            for folder in data.get("folders", []):
                self.add_item(dict(folder, type="folder", title=folder["name"], remote=True))
            for book in data.get("books", []):
                self.add_item(dict(book, remote=True))
            self.status.setText("" if self.items.count() else (
                "Nenhum livro para continuar." if self.remote_recent else "Nenhum livro encontrado."))
            self.cover_timer.start()
        self.client.json(endpoint, received, query=params)

    def show_local(self, query):
        folder = self.local_folder
        self.heading.setText(str(folder) if folder else "Livros no computador")
        if folder is None:
            self.status.clear()
            self.show_empty("Escolha uma pasta de livros ou abra um arquivo EPUB ou PDF.")
            return
        try:
            if any((p / ".privado").exists() for p in (folder, *folder.parents)):
                self.status.setText("Esta pasta está marcada como privada. Use a Biblioteca para abrir pelo cofre.")
                return
            entries = sorted(folder.iterdir(), key=lambda p: p.name.casefold())
            dirs, books = [], []
            for path in entries:
                if path.name.startswith(".") or path.is_symlink():
                    continue
                if path.is_dir() and not (path / ".privado").exists():
                    dirs.append({"path": str(path), "title": path.name, "type": "folder", "remote": False})
                elif path.is_file() and path.suffix.lower() in FORMATS:
                    books.append({"path": str(path), "title": path.stem, "type": path.suffix[1:].lower(), "remote": False})
        except OSError:
            self.status.setText("Não consegui ler esta pasta. Confira se o disco está acessível.")
            return
        for item in dirs + books:
            if folded(query) in folded(item["title"]):
                self.add_item(item)
        self.status.setText("" if self.items.count() else "Nenhum livro ou pasta encontrado.")

    def add_item(self, item):
        folder = item["type"] == "folder"
        sub = "Pasta" if folder else item["type"].upper()
        if folder and "count" in item:
            sub = "1 livro" if item["count"] == 1 else f"{item['count']} livros"
        if item.get("percent") is not None:
            sub += f" · {round(item['percent'] * 100)}%"
        if item.get("private"):
            sub += " · Cofre"
        cell = QListWidgetItem(f"{item['title']}\n{sub}")
        cell.setToolTip(item["title"])
        cell.setData(META, item)
        self.items.addItem(cell)

    def load_covers(self):
        if self.stack.currentWidget() is not self.library or self.local():
            return
        serial = self.view_serial
        visible = self.items.viewport().rect().adjusted(0, -160, 0, 160)
        for index in range(self.items.count()):
            cell = self.items.item(index)
            if not self.items.visualItemRect(cell).intersects(visible) or cell.data(META + 1):
                continue
            info = cell.data(META)
            paths = info.get("previews", []) if info["type"] == "folder" else [info["path"]]
            if not paths:
                continue
            cell.setData(META + 1, True)
            self.load_cover(cell, paths[0], serial)

    def load_cover(self, cell, path, serial):
        def loaded(raw, _error, _code):
            self.cover_requests.discard(reply)
            if not self.closed and self.view_serial == serial and raw:
                if icon := cover_icon(raw):
                    cell.setIcon(icon)
        reply = self.client.cover(path, loaded)
        self.cover_requests.add(reply)

    def activate(self, cell):
        item = cell.data(META)
        if item["type"] == "folder":
            self.query.clear()
            if self.local():
                self.local_folder = Path(item["path"])
            else:
                self.path = item["path"]
                self.remote_recent = False
            self.refresh()
        else:
            self.open_book(item)

    def local_key(self, item):
        return "local_progress/" + sha256(item["path"].encode("utf-8")).hexdigest()

    def open_book(self, item):
        self.back_to_library(refresh=False)
        self.read_serial += 1
        serial = self.read_serial
        if not item.get("remote"):
            saved = self.settings.value(self.local_key(item), {})
            self.mount_reader(item, item["path"], saved if isinstance(saved, dict) else {})
            return
        self.loading_item = item
        self.status.setText(f"Carregando {item['title']}…")

        def loaded(raw, error, code, position):
            if self.closed or serial != self.read_serial:
                return
            self.current_read_reply = None
            self.loading_item = None
            if error:
                self.status.setText(error)
                if item.get("private") and code in (401, 403, 404):
                    self.check_vault()
            else:
                self.mount_reader(item, raw, position)

        def progress(data, _error, _code):
            if self.closed or serial != self.read_serial:
                return
            path = item["path"]
            saved = self.reading.get(path, data or {})
            self.current_read_reply = self.client.book(path, lambda *args: loaded(*args, saved))
        self.current_read_reply = self.client.json("/api/progress", progress, query={"path": item["path"]})

    def mount_reader(self, item, raw, position):
        try:
            self.reader = (EpubReader if item["type"] == "epub" else PdfReader)(raw, position)
        except (OSError, ValueError, KeyError, RuntimeError, BadZipFile, ParseError):
            self.status.setText("Não consegui abrir este livro. Confira o formato e se o arquivo está íntegro.")
            return
        self.open_item = item
        self.reading_layout.addWidget(self.reader, 1)
        self.reader.changed.connect(lambda: self.save_timer.start())
        self.reader.error.connect(self.status.setText)
        self.title.setText(item["title"])
        self.stack.setCurrentWidget(self.reading_page)
        self.status.clear()

    def save_position(self):
        if self.reader is None or self.open_item is None:
            return
        item = self.open_item
        position = self.reader.position()
        values = {"cfi": position.cfi, "percent": position.percent, "offset": position.offset}
        if not item["remote"]:
            self.settings.setValue(self.local_key(item), values)
            return
        path = item["path"]
        values["private"] = bool(item.get("private"))
        self.reading[path] = values
        self.progress_queue[path] = {"path": path, "cfi": position.cfi, "percent": position.percent}
        self.send_progress(path)

    def send_progress(self, path):
        if path in self.progress_inflight or path not in self.progress_queue:
            return
        self.progress_inflight.add(path)
        address = self.client.url

        def done(_data, error, _code):
            self.progress_inflight.discard(path)
            if self.client.url == address and not self.closed:
                if error and self.stack.currentWidget() is self.reading_page:
                    self.status.setText("Não consegui sincronizar a posição neste momento.")
                self.send_progress(path)
            if self.close_pending and not self.progress_inflight:
                self.close()

        self.client.json("/api/progress", done, method="PUT", body=self.progress_queue.pop(path))

    def back_to_library(self, *, save=True, refresh=True):
        if self.save_timer.isActive():
            self.save_timer.stop()
            if save:
                self.save_position()
        self.read_serial += 1
        if self.current_read_reply:
            self.current_read_reply.abort()
            self.current_read_reply = None
        self.loading_item = None
        if self.reader is not None:
            self.reader.hide()
            self.reader.dispose()
            self.reading_layout.removeWidget(self.reader)
            self.reader.deleteLater()
            self.reader = None
        self.open_item = None
        self.stack.setCurrentWidget(self.library)
        if refresh:
            self.refresh()

    def closeEvent(self, event):
        if self.save_timer.isActive():
            self.save_timer.stop()
            self.save_position()
        if self.progress_inflight and not self.close_pending:
            self.close_pending = True
            QTimer.singleShot(1500, self.close)
            event.ignore()
            return
        self.closed = True
        self.back_to_library(save=False, refresh=False)
        # Conclui o descarte nativo antes que o interpretador encerre o PDFium.
        pool = getattr(QApplication.instance(), "legal_pdf_pool", None)
        if pool is not None:
            pool.waitForDone()
        event.accept()

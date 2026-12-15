"""Leitores Qt para EPUB e PDF. Nenhum conteúdo executa scripts."""
from contextlib import closing
from dataclasses import dataclass
from io import BytesIO
import math
from pathlib import Path
from zipfile import BadZipFile

import pypdfium2 as pdfium
from PySide6.QtCore import QByteArray, QBuffer, QObject, QRunnable, QSettings, QSize, Qt, QThreadPool, Signal, QTimer
from PySide6.QtGui import QColor, QFont, QImage, QImageReader, QKeySequence, QPainter, QPixmap, QShortcut, QTextOption
from PySide6.QtWidgets import (
    QApplication, QComboBox, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSpinBox,
    QTextBrowser, QVBoxLayout, QWidget,
)

from epub import Epub, MAX_IMAGE


READING_WIDTH = 820
READING_MARGIN = 27
FONT_SIZE_KEY = "epub/font_size"
PAGE_BACKGROUND = "#1c1d20"
PAGE_TEXT = "#f5f3ed"


def illustration(image):
    """Dá contraste às tintas de ilustrações que dependem de um suporte atrás delas."""
    if image.isNull() or not image.hasAlphaChannel():
        return image
    step_x = max(1, image.width() // 32)
    step_y = max(1, image.height() // 32)
    opacity = luminance = 0
    transparent = False
    for y in range(0, image.height(), step_y):
        for x in range(0, image.width(), step_x):
            red, green, blue, alpha = image.pixelColor(x, y).getRgb()
            transparent |= alpha < 255
            opacity += alpha
            luminance += alpha * (red * 3 + green * 6 + blue)
    if not transparent or not opacity:
        return image
    background = "#a4a29b" if luminance < opacity * 1170 else "#34383b"
    margin = 8
    result = QImage(image.width() + 2 * margin, image.height() + 2 * margin, QImage.Format.Format_RGB32)
    result.fill(QColor(background))
    painter = QPainter(result)
    painter.drawImage(margin, margin, image)
    painter.end()
    return result


@dataclass(frozen=True)
class Position:
    cfi: str
    percent: float
    offset: int = 0


def button(text, action):
    widget = QPushButton(text)
    widget.clicked.connect(action)
    return widget


class EpubText(QTextBrowser):
    def __init__(self, book):
        super().__init__()
        self.book = book
        self.setOpenLinks(False)
        self.setOpenExternalLinks(False)
        self.setFrameShape(QTextBrowser.Shape.NoFrame)
        self.setMaximumWidth(READING_WIDTH)
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.document().setDocumentMargin(READING_MARGIN)
        self.font_size = min(28, max(11, QSettings().value(FONT_SIZE_KEY, 14, type=int)))
        self.apply_font()
        self.document().setDefaultStyleSheet(
            f"body {{ color: {PAGE_TEXT}; }} "
            "p { margin: 0 0 14px; line-height: 150%; } "
            "li { line-height: 145%; } "
            "a { color: #bfd2df; } blockquote { color: #c8cdd0; } "
            "h1,h2,h3,h4,h5,h6 { color: #e2c8a2; } "
            "pre { background-color: #24282b; color: #e4e7e9; } "
            "img { max-width: 100%; }"
        )

    def set_chapter(self, html):
        self.setHtml(f"<html><body>{html}</body></html>")

    def apply_font(self):
        font = QFont()
        font.setStyleHint(QFont.StyleHint.Serif)
        font.setFamily("serif")
        font.setPointSize(self.font_size)
        self.setStyleSheet(
            f"QTextBrowser {{ background-color: {PAGE_BACKGROUND}; color: {PAGE_TEXT}; "
            f"font: {self.font_size}pt serif; border: 1px solid #404145; border-radius: 12px; }}"
        )
        self.document().setDefaultFont(font)

    def change_font(self, step):
        self.font_size = min(28, max(11, self.font_size + step))
        self.apply_font()
        QSettings().setValue(FONT_SIZE_KEY, self.font_size)

    def loadResource(self, kind, url):
        if url.scheme() != "ebook" or url.host() or self.book is None:
            return QByteArray()
        try:
            data = self.book.read(url.path().lstrip("/"), MAX_IMAGE)
            buffer = QBuffer()
            buffer.setData(QByteArray(data))
            buffer.open(QBuffer.OpenModeFlag.ReadOnly)
            reader = QImageReader(buffer)
            if bytes(reader.format()).lower() not in {b"png", b"jpg", b"jpeg", b"gif", b"webp", b"bmp"}:
                return QByteArray()
            size = reader.size()
            if not size.isValid() or size.width() * size.height() > 20_000_000:
                return QByteArray()
            limit = QSize(READING_WIDTH - 2 * READING_MARGIN - 16, 1100)
            if size.width() > limit.width() or size.height() > limit.height():
                size.scale(limit, Qt.AspectRatioMode.KeepAspectRatio)
                reader.setScaledSize(size)
            return illustration(reader.read())
        except (KeyError, OSError, ValueError, BadZipFile, RuntimeError):
            return QByteArray()


class EpubReader(QWidget):
    changed = Signal()
    error = Signal(str)

    def __init__(self, source, position):
        super().__init__()
        self.book = Epub(BytesIO(bytes(source)) if isinstance(source, QByteArray) else source)
        self.current = -1
        self.loading = True
        self.navigation = 0
        self.text = EpubText(self.book)
        self.text.setObjectName("textoLivro")
        self.text.anchorClicked.connect(self._link)
        self.text.verticalScrollBar().valueChanged.connect(self._scrolled)

        top = QHBoxLayout()
        top.setSpacing(8)
        self.previous = button("Anterior", lambda: self.open_chapter(self.current - 1))
        self.next = button("Próximo", lambda: self.open_chapter(self.current + 1))
        self.next.setObjectName("btnGold")
        top.addWidget(self.previous)
        top.addWidget(self.next)
        self.contents = QComboBox()
        self.contents.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.contents.setAccessibleName("Sumário")
        for chapter in self.book.chapters:
            self.contents.addItem(chapter.title)
        self.contents.activated.connect(self.open_chapter)
        top.addWidget(self.contents, 1)
        top.addWidget(button("A−", lambda: self.resize_text(-1)))
        top.addWidget(button("A+", lambda: self.resize_text(1)))
        self.count = QLabel()
        self.count.setObjectName("counter")
        top.addWidget(self.count)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(top)
        reading_area = QHBoxLayout()
        reading_area.addWidget(self.text, 1)
        layout.addLayout(reading_area, 1)
        for key, delta in (("Alt+Left", -1), ("Alt+Right", 1)):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(lambda delta=delta: self.open_chapter(self.current + delta))

        index = self.book.from_cfi(position.get("cfi"))
        percent = position.get("percent")
        fraction = None
        if "offset" in position and isinstance(percent, (int, float)):
            fraction = min(1.0, max(0.0, percent * len(self.book.chapters) - index))
        if not self.open_chapter(index, fraction=fraction, offset=position.get("offset", 0), user=False):
            self.dispose()
            raise ValueError("Não consegui ler o capítulo inicial deste EPUB.")

    def open_chapter(self, index, anchor="", *, fraction=None, offset=0, user=True):
        if not 0 <= index < len(self.book.chapters):
            return False
        try:
            html = self.book.html(self.book.chapters[index])
        except (KeyError, OSError, ValueError, RuntimeError, BadZipFile):
            self.error.emit("Não consegui ler este capítulo.")
            return False
        self.loading = True
        self.current = index
        self.navigation += 1
        navigation = self.navigation
        self.text.set_chapter(html)
        self.contents.setCurrentIndex(index)
        self.count.setText(f"{index + 1} / {len(self.book.chapters)}")
        self.previous.setEnabled(index > 0)
        self.next.setEnabled(index + 1 < len(self.book.chapters))

        def restore():
            if self.navigation != navigation:
                return
            if anchor:
                self.text.scrollToAnchor(anchor)
            else:
                scroll = self.text.verticalScrollBar()
                scroll.setValue(offset if fraction is None else round(fraction * scroll.maximum()))
            self.loading = False

        QTimer.singleShot(0, self, restore)
        if user:
            self.changed.emit()
        return True

    def resize_text(self, step):
        scroll = self.text.verticalScrollBar()
        fraction = scroll.value() / max(1, scroll.maximum())
        self.text.change_font(step)
        scroll.setValue(round(fraction * scroll.maximum()))

    def _link(self, url):
        if url.scheme() == "ebook" and not url.host():
            path = url.path().lstrip("/")
            for index, chapter in enumerate(self.book.chapters):
                if chapter.path == path:
                    self.open_chapter(index, url.fragment())
                    break

    def _scrolled(self):
        if not self.loading:
            self.changed.emit()

    def position(self):
        scroll = self.text.verticalScrollBar()
        count = len(self.book.chapters)
        fraction = scroll.value() / scroll.maximum() if scroll.maximum() else 0
        return Position(self.book.cfi(self.book.chapters[self.current]), (self.current + fraction) / count, scroll.value())

    def dispose(self):
        self.loading = True
        self.navigation += 1
        self.text.book = None
        self.book.close()


class PdfWorkSignals(QObject):
    ready = Signal(int, object, str)


class PdfWork(QRunnable):
    def __init__(self, serial, action, signals=None):
        super().__init__()
        self.serial, self.action, self.signals = serial, action, signals

    def run(self):
        try:
            value = self.action()
        except (pdfium.PdfiumError, OSError, ValueError, IndexError, TypeError) as exc:
            value = None
            error = "PDF protegido por senha." if "password" in str(exc).casefold() else "Não consegui ler este PDF."
        else:
            error = ""
        if self.signals:
            self.signals.ready.emit(self.serial, value, error)


def pdf_pool():
    app = QApplication.instance()
    pool = getattr(app, "legal_pdf_pool", None)
    if pool is None:
        pool = app.legal_pdf_pool = QThreadPool(app)
        # O PDFium exige que operações nativas sejam serializadas, inclusive entre documentos.
        pool.setMaxThreadCount(1)
    return pool


class PdfDocument:
    def __init__(self, source):
        self.source = bytes(source) if isinstance(source, QByteArray) else Path(source)
        self.handle = None

    def page(self, index, width):
        if self.handle is None:
            self.handle = pdfium.PdfDocument(self.source)
            self.source = None
        total = len(self.handle)
        index = min(total - 1, max(0, index))
        with closing(self.handle[index]) as page:
            w, h = page.get_size()
            if min(w, h) <= 0:
                raise ValueError("Página inválida")
            scale = min(width / w, 4096 / max(w, h), math.sqrt(10_000_000 / w / h))
            with closing(page.render(scale=scale, prefer_bgrx=True, rev_byteorder=True)) as bitmap:
                view = QImage(bitmap.buffer, bitmap.width, bitmap.height, bitmap.stride, QImage.Format.Format_RGBX8888)
                return index, total, view.copy()

    def close(self):
        if self.handle is not None:
            self.handle.close()
            self.handle = None
        self.source = None


class PdfReader(QWidget):
    changed = Signal()
    error = Signal(str)

    def __init__(self, source, position):
        super().__init__()
        self.document = PdfDocument(source)
        self.pool = pdf_pool()
        self.worker_signals = PdfWorkSignals()
        self.worker_signals.ready.connect(self._rendered, Qt.ConnectionType.QueuedConnection)
        self.serial = 0
        self.closed = False
        self.user = False
        self.total = 0
        cfi = position.get("cfi", "")
        self.index = int(cfi[4:]) - 1 if cfi.startswith("pdf:") and cfi[4:].isascii() and cfi[4:].isdecimal() and len(cfi) < 15 else 0
        self.zoom = 1.0
        self.label = QLabel("Carregando PDF…")
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.scroller = QScrollArea()
        self.scroller.setObjectName("pdf")
        self.scroller.setWidgetResizable(True)
        self.scroller.setWidget(self.label)
        self.scroller.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.resize_timer = QTimer(self)
        self.resize_timer.setSingleShot(True)
        self.resize_timer.setInterval(160)
        self.resize_timer.timeout.connect(self._request)

        self.prev = button("Anterior", lambda: self.go(self.index - 1))
        self.next = button("Próxima", lambda: self.go(self.index + 1))
        self.prev.setEnabled(False)
        self.next.setEnabled(False)
        self.spin = QSpinBox()
        self.spin.setPrefix("Página ")
        self.spin.setAccessibleName("Ir para a página")
        self.spin.setKeyboardTracking(False)
        self.spin.setMinimumWidth(138)
        self.spin.setEnabled(False)
        self.spin.valueChanged.connect(lambda n: self.go(n - 1))
        self.count = QLabel()
        self.count.setObjectName("counter")
        top = QHBoxLayout()
        top.setSpacing(8)
        self.next.setObjectName("btnGold")
        for widget in (self.prev, self.next, self.spin, self.count):
            top.addWidget(widget)
        top.addStretch()
        top.addWidget(button("−", lambda: self._zoom(0.8)))
        top.addWidget(button("+", lambda: self._zoom(1.25)))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(top)
        layout.addWidget(self.scroller, 1)

        for key, delta in (("Alt+Left", -1), ("Alt+Right", 1)):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(lambda delta=delta: self.go(self.index + delta))
        self._request()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self.closed:
            self.resize_timer.start()

    def _zoom(self, factor):
        self.zoom = min(3.0, max(0.4, self.zoom * factor))
        self._request()

    def go(self, index):
        if 0 <= index < self.total and index != self.index:
            self.index = index
            self.user = True
            self._request()

    def _request(self):
        if self.closed:
            return
        self.serial += 1
        document, index = self.document, self.index
        width = min(3500, int(max(360, self.scroller.width() - 32) * self.zoom * self.devicePixelRatioF()))
        self.pool.start(PdfWork(self.serial, lambda: document.page(index, width), self.worker_signals))

    def _rendered(self, serial, value, error):
        if self.closed or self.serial != serial:
            return
        if error:
            self.label.setText(error)
            self.error.emit(error)
            return
        self.index, self.total, image = value
        pixmap = QPixmap.fromImage(image)
        pixmap.setDevicePixelRatio(self.devicePixelRatioF())
        self.label.setPixmap(pixmap)
        self.spin.blockSignals(True)
        self.spin.setRange(1, self.total)
        self.spin.setValue(self.index + 1)
        self.spin.blockSignals(False)
        self.spin.setEnabled(True)
        self.count.setText(f"de {self.total}")
        self.prev.setEnabled(self.index > 0)
        self.next.setEnabled(self.index + 1 < self.total)
        if self.user:
            self.user = False
            self.scroller.verticalScrollBar().setValue(0)
            self.changed.emit()

    def position(self):
        return Position(f"pdf:{self.index + 1}", (self.index + 1) / max(1, self.total))

    def dispose(self):
        self.closed = True
        self.resize_timer.stop()
        self.pool.start(PdfWork(self.serial, self.document.close))

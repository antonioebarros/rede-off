"""Restauração local e isolamento das referências de EPUB."""
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from zipfile import ZipFile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QSettings
from PySide6.QtGui import QColor, QImage, QPainter, QPdfWriter
from PySide6.QtWidgets import QApplication

from epub import Epub, target
from main_window import MainWindow
from readers import EpubReader, PdfReader, PAGE_BACKGROUND, PAGE_TEXT, READING_WIDTH, illustration


def make_epub(path):
    with ZipFile(path, "w") as book:
        book.writestr("META-INF/container.xml", '<container><rootfiles><rootfile full-path="OEBPS/book.opf"/></rootfiles></container>')
        book.writestr("OEBPS/book.opf", """<package><metadata/><manifest>
          <item id="one" href="one.xhtml" media-type="application/xhtml+xml"/>
          <item id="two" href="two.xhtml" media-type="application/xhtml+xml"/>
        </manifest><spine><itemref idref="one"/><itemref idref="two"/></spine></package>""")
        book.writestr("OEBPS/one.xhtml", """<html><body><h1>Capítulo um</h1><p>Texto de teste</p>
          <a href="two.xhtml#fim">Capítulo dois</a>
          <img src="file:///imagem-externa.png"/>
          <img src="https://exemplo.invalid/imagem.png"/>
          <script>conteudoOculto()</script></body></html>""")
        book.writestr("OEBPS/two.xhtml", '<html><body><p id="fim">Fim do livro</p></body></html>')


class ReadersTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setOrganizationName("Rede Off tests")
        cls.app.setApplicationName("Lêgal tests")
        cls.tmp = tempfile.TemporaryDirectory()
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, cls.tmp.name)
        cls.root = Path(cls.tmp.name) / "books"
        cls.root.mkdir()
        cls.epub = cls.root / "História.epub"
        cls.pdf = cls.root / "Manual local.pdf"
        make_epub(cls.epub)
        author = QPdfWriter(str(cls.pdf))
        painter = QPainter(author)
        painter.drawText(400, 500, "Manual")
        author.newPage()
        painter.drawText(400, 500, "Segunda página")
        painter.end()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def wait_for(self, predicate, seconds=3):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.app.processEvents()
            if predicate():
                return
            time.sleep(0.01)
        self.fail("O leitor não respondeu no tempo esperado")

    def test_epub_cfi_and_resources(self):
        book = Epub(self.epub)
        self.addCleanup(book.close)
        chapter = book.chapters[0]
        html = book.html(chapter)
        self.assertIn("ebook:/OEBPS/two.xhtml#fim", html)
        for blocked in ("imagem-externa", "exemplo.invalid", "conteudoOculto"):
            self.assertNotIn(blocked, html)
        self.assertEqual(book.from_cfi("epubcfi(/6/4[two]!/4/2/1:4)"), 1)
        self.assertEqual(book.cfi(book.chapters[1]), "epubcfi(/6/4!/4)")
        self.assertIsNone(target("../../outside", chapter.path))
        self.assertIsNone(target("https://exemplo.invalid/x", chapter.path))

    def test_epub_reading_column_and_text_size(self):
        reader = EpubReader(self.epub, {})
        self.addCleanup(reader.dispose)
        self.addCleanup(reader.close)
        reader.resize(1600, 700)
        reader.show()
        self.wait_for(lambda: reader.text.width() == READING_WIDTH and not reader.loading)
        self.assertEqual(reader.text.x(), (reader.width() - READING_WIDTH) // 2)
        document = reader.text.document()
        paragraph = document.firstBlock().next()
        self.assertEqual(paragraph.blockFormat().lineHeight(), 150)
        self.assertEqual(paragraph.begin().fragment().charFormat().foreground().color().name(), PAGE_TEXT)
        rendered = reader.text.viewport().grab().toImage()
        self.assertEqual(rendered.pixelColor(3, 3).name(), PAGE_BACKGROUND)
        initial = document.defaultFont().pointSize()
        reader.resize_text(1)
        self.assertEqual(document.defaultFont().pointSize(), initial + 1)
        reader.resize(680, 700)
        self.wait_for(lambda: reader.text.width() < READING_WIDTH)

    def test_transparent_illustrations_keep_contrast(self):
        image = QImage(24, 24, QImage.Format.Format_ARGB32)
        image.fill(QColor(0, 0, 0, 0))
        image.setPixelColor(13, 13, QColor("#111111"))
        result = illustration(image)
        self.assertEqual(result.pixelColor(0, 0).name(), "#a4a29b")
        self.assertEqual(result.pixelColor(21, 21).name(), "#111111")

        image.setPixelColor(13, 13, QColor("#ffffff"))
        result = illustration(image)
        self.assertEqual(result.pixelColor(0, 0).name(), "#34383b")
        self.assertEqual(result.pixelColor(21, 21).name(), "#ffffff")

        image.fill(QColor("#777777"))
        self.assertEqual(illustration(image), image)

    def test_local_open_and_resume_without_server(self):
        QSettings().setValue("server", "http://127.0.0.1:1")
        window = MainWindow()
        self.addCleanup(window.close)
        window.show()
        window.open_local_file(self.epub)
        self.assertIsInstance(window.reader, EpubReader)
        self.assertIn("Texto de teste", window.reader.text.toPlainText())
        window.reader.open_chapter(1)
        window.back_to_library()
        window.open_local_file(self.epub)
        self.assertEqual(window.reader.current, 1)
        window.open_local_file(self.pdf)
        self.assertIsInstance(window.reader, PdfReader)
        self.wait_for(lambda: window.reader.total == 2)
        self.assertFalse(window.reader.label.pixmap().isNull())
        window.reader.go(1)
        self.wait_for(lambda: window.reader.spin.value() == 2)
        window.back_to_library()
        window.open_local_file(self.pdf)
        self.wait_for(lambda: window.reader.spin.value() == 2)
        window.local_root = window.local_folder = self.root
        window.back_to_library()
        self.assertEqual(window.items.count(), 2)


if __name__ == "__main__":
    unittest.main()

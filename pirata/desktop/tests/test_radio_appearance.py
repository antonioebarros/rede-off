"""Verificações do Fósforo em um perfil isolado, sem biblioteca ou saída de som."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mpv
from pirata.desktop import main_window as radio


class RadioAppearanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(self.app.setPalette, self.app.palette())
        self.addCleanup(self.app.setStyleSheet, self.app.styleSheet())
        self.enterContext(patch.object(radio, "QSettings", side_effect=lambda *_:
            QSettings(str(Path(tmp.name) / "radio.ini"), QSettings.Format.IniFormat)))
        make = mpv.MPV
        self.enterContext(patch.object(mpv, "MPV", side_effect=lambda **kw: make(ao="null", **kw)))

    def window(self):
        window = radio.MainWindow(None, load_library=False)
        self.addCleanup(window.close)
        window.show()
        self.app.processEvents()
        return window

    def test_colors_light_and_persistence(self):
        w = self.window()
        self.assertEqual((w.color, w.light), ("Menta", 50))
        dialog = radio.Appearance(w)
        dialog.show()
        self.app.processEvents()
        for color, accent in radio.COLORS.items():
            button = dialog.buttons[color]
            button.setFocus()
            QTest.keyClick(button, Qt.Key.Key_Space)
            self.assertEqual(button.text(), "✓")
            self.assertEqual(w.wave._display.low, accent)
            self.assertEqual(w.btn_play.palette().highlight().color().name(), accent.lower())
        dialog.slider.setFocus()
        QTest.keyClick(dialog.slider, Qt.Key.Key_Home)
        self.assertEqual(w.light, 0)
        samples = []
        for level in (0, 50, 100):
            dialog.slider.setValue(level)
            image = w.player_card.grab().toImage()
            y = w.lbl_cover.geometry().center().y()
            samples.append(image.pixelColor(10, round(y * image.devicePixelRatio())).name())
            self.assertEqual(dialog.percent.text(), f"{level}%")
        self.assertEqual(len(set(samples)), 3)
        dialog.buttons["Lavanda"].click()
        dialog.slider.setValue(35)
        dialog.close()
        w.close()
        restored = self.window()
        self.assertEqual((restored.color, restored.light), ("Lavanda", 35))

    def test_album_light(self):
        w = self.window()
        card = w.player_card
        def edge():
            image = card.grab().toImage()
            y = w.lbl_cover.geometry().center().y()
            return image.pixelColor(10, round(y * image.devicePixelRatio()))

        original = edge()
        cover = radio.QPixmap(80, 60)
        for color in ("red", "blue"):
            cover.fill(radio.QColor(color))
            card.set_album(cover)
            QTest.qWait(810)
            sample = edge()
            self.assertEqual(sample.red() > sample.blue(), color == "red")
            self.assertEqual(w.accent, radio.COLORS["Menta"])
        w.set_appearance("Menta", 0)
        dark = edge()
        card.set_album(None)
        self.assertEqual(edge(), dark)
        w.set_appearance("Menta", 50)
        self.assertEqual(edge(), original)
        card.set_album(cover)
        w._set_album_light(False)
        self.assertEqual(edge(), original)
        w.close()
        self.assertFalse(self.window().player_card.album_light)

    def test_compact_and_pause(self):
        w = self.window()
        w.btn_toggle_list.click()
        self.app.processEvents()
        self.assertTrue(w.side_card.isHidden())
        self.assertLessEqual(w.width(), 448)
        w._ended = False
        w._queue_idx = 0
        w._on_paused(False)
        self.assertTrue(w.wave._timer.isActive())
        w._on_paused(True)
        self.assertFalse(w.wave._timer.isActive())
        self.assertIn("EM PAUSA", w.status.text())
        w.btn_toggle_list.click()
        self.assertTrue(w.side_card.isVisible())

    def test_album_heading_uses_full_row_without_repeating_artist(self):
        w = self.window()
        w.client = Mock()
        w._library_attempted = True
        w.tabs.setCurrentIndex(1)
        w.resize(900, 760)
        album = {"artist": "sepultura", "name": "Sepultura - Kairos (2011)"}
        w.client.album.return_value = album
        w._load_album("kairos")
        self.app.processEvents()
        heading = w.lbl_lib_title
        self.assertEqual(heading.text(), "Sepultura — Kairos (2011)")
        self.assertGreater(heading.y(), w.btn_play_all.geometry().bottom())
        height = heading.height()
        album["name"] = "Uma faixa muito longa " * 8
        w._load_album("long")
        self.app.processEvents()
        self.assertEqual(heading.height(), height)
        self.assertTrue(heading.text().endswith("…"))
        self.assertEqual(heading.toolTip(), "sepultura — " + album["name"].strip())

    def test_transport_and_volume(self):
        w = self.window()
        for compact in (False, True):
            if compact:
                w.btn_toggle_list.click()
            self.app.processEvents()
            self.assertLess(w.vol_slider.width(), w.seek_slider.width() * .8)
            w._on_pos(131, 181)
            w.vol_slider.setValue(50)
            self.assertEqual(w.volume_percent.text(), "50%")
            self.assertEqual(w.lbl_pos.text(), "2:11")
            center = w.btn_play.geometry().center()
            for mode in (1, 2, 0):
                w.btn_repeat.click()
                self.app.processEvents()
                self.assertEqual(w._repeat, mode)
                self.assertEqual(w.btn_play.geometry().center(), center)

    def test_mouse_does_not_leave_keyboard_focus(self):
        w = self.window()
        QTest.mouseClick(w.btn_toggle_list, Qt.MouseButton.LeftButton)
        self.app.processEvents()
        self.assertFalse(w.btn_toggle_list.hasFocus())
        self.assertFalse(w.btn_toggle_list.isChecked())
        QTest.keyClick(w, Qt.Key.Key_Tab)
        self.assertTrue(w.btn_toggle_list.hasFocus())
        QTest.keyClick(w.btn_toggle_list, Qt.Key.Key_Space)
        self.assertTrue(w.side_card.isVisible())
        QTest.mouseClick(w.btn_shuffle, Qt.MouseButton.LeftButton)
        self.assertFalse(w.btn_toggle_list.hasFocus())
        self.assertFalse(w.btn_shuffle.hasFocus())
        self.assertTrue(w.btn_shuffle.isChecked())

    def test_floating_window(self):
        from PySide6.QtCore import QPoint
        from PySide6.QtWidgets import QPushButton
        w = self.window()
        self.assertTrue(w.windowFlags() & Qt.WindowType.FramelessWindowHint)
        self.assertTrue(w.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground))
        frame = w.centralWidget()
        for compact in (False, True):
            if compact:
                w.btn_toggle_list.click()
            self.app.processEvents()
            image = w.grab().toImage()
            self.assertEqual(image.pixelColor(0, 0).alpha(), 0)
            self.assertEqual(image.pixelColor(image.width()-1, image.height()-1).alpha(), 0)
            self.assertEqual(frame.edges(QPoint(3, 3)), Qt.Edge.LeftEdge | Qt.Edge.TopEdge)
        with patch.object(w, "windowHandle") as handle:
            QTest.mouseClick(w.status, Qt.MouseButton.LeftButton)
            handle.return_value.startSystemMove.assert_called_once()
            QTest.mouseClick(frame, Qt.MouseButton.LeftButton, pos=QPoint(3, 100))
            handle.return_value.startSystemResize.assert_called_once_with(Qt.Edge.LeftEdge)
        buttons = {b.accessibleName(): b for b in w.findChildren(QPushButton, "windowButton")}
        buttons["Minimizar"].click()
        self.assertTrue(w.isMinimized())
        w.showNormal()
        buttons["Fechar"].click()
        self.assertFalse(w.isVisible())

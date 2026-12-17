"""Verifica o Fósforo sem acessar o acervo ou as preferências reais."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from main_window import MainWindow
from themes import Appearance, COLORS, KEY, load_appearance
from widgets import MediaCard


def contrast(a, b):
    def luminance(color):
        channels = QColor(color).getRgbF()[:3]
        linear = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in channels]
        return sum(c * k for c, k in zip(linear, (.2126, .7152, .0722)))
    dark, bright = sorted((luminance(a), luminance(b)))
    return (bright + .05) / (dark + .05)


class AppearanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = str(Path(tmp.name) / "settings.ini")
        settings = patch("main_window.QSettings", side_effect=lambda *_: self.settings())
        settings.start()
        self.addCleanup(settings.stop)
        self.addCleanup(self.app.setPalette, self.app.palette())
        self.addCleanup(self.app.setStyleSheet, self.app.styleSheet())

    def settings(self):
        return QSettings(self.path, QSettings.Format.IniFormat)

    def window(self):
        win = MainWindow(None, load_library=False)
        self.addCleanup(win.close)
        win.resize(680, 660)
        win.show()
        self.app.processEvents()
        return win

    def test_defaults_and_invalid_data(self):
        settings = self.settings()
        for invalid in ("", "{}", '{"cor":"Mel","brilho":101}', '{"cor":"Azul","brilho":35}'):
            settings.setValue(KEY, invalid)
            self.assertEqual(load_appearance(settings), ("Menta", 50))

    def test_live_preview_keyboard_and_restore(self):
        win = self.window()
        card = MediaCard("Pasta", "2 vídeos", is_folder=True)
        win.browse_layout.addWidget(card)
        dialog = Appearance(win)
        dialog.show()
        self.app.processEvents()
        self.assertEqual(win.width(), 680)
        for name, hex_color in COLORS.items():
            button = dialog.buttons[name]
            button.setFocus()
            QTest.keyClick(button, Qt.Key.Key_Space)
            self.app.processEvents()
            self.assertEqual(dialog.title.text(), name)
            self.assertEqual(button.text(), "✓")
            for widget in (card, win.player.btn_play, dialog.slider):
                self.assertEqual(widget.palette().highlight().color(), QColor(hex_color))
            self.assertGreaterEqual(contrast(hex_color, "#111315"), 4.5)
            self.assertGreaterEqual(contrast(hex_color, "#393a3e"), 3)
        card.hide()
        win.main_panel.setMinimumHeight(200)
        self.app.processEvents()
        dialog.slider.setFocus()
        QTest.keyClick(dialog.slider, Qt.Key.Key_Home)
        self.assertEqual(win.light, 0)
        samples = []
        for level in (0, 50, 100):
            dialog.slider.setValue(level)
            image = win.main_panel.grab().toImage()
            samples.append(image.pixelColor(round(image.width() * .18), round(89 * image.devicePixelRatio())))
        self.assertEqual(len(set(c.name() for c in samples)), 3)
        self.assertTrue(all(contrast(c, "#b3b3b6") >= 4.5 for c in samples))
        dialog.buttons["Lavanda"].click()
        dialog.slider.setValue(35)
        dialog.close()
        win.close()
        restored = self.window()
        self.assertEqual((restored.color, restored.light), ("Lavanda", 35))

    def test_offline_primary_action_in_silver(self):
        from PySide6.QtWidgets import QPushButton
        win = self.window()
        win.set_appearance("Prata", 0)
        win._render_offline("Serviço indisponível")
        QTest.qWait(60)
        button = win.main_panel.findChild(QPushButton, "btnGold")
        image = button.grab().toImage()
        background = image.pixelColor(round(12 * image.devicePixelRatio()), image.height() // 2)
        self.assertGreaterEqual(contrast(background, "#111315"), 4.5)
        self.assertGreaterEqual(contrast(background, "#1c1d20"), 3)

    def test_fullscreen_restores_frame_and_queue(self):
        win = self.window()
        win.stack.setCurrentIndex(1)
        win.queue_panel.hide()
        win.showMaximized()
        self.app.processEvents()
        win._toggle_fullscreen()
        self.app.processEvents()
        self.assertEqual(win.size(), win.stack.size())
        win._exit_fullscreen()
        self.app.processEvents()
        self.assertTrue(win.isMaximized())
        self.assertTrue(win.queue_panel.isHidden())
        win.showNormal()
        self.app.processEvents()
        self.assertEqual(win.grab().toImage().pixelColor(0, 0).alpha(), 0)

    def test_drag_preserves_grab_point_in_header_and_video(self):
        win = self.window()
        win.move(110, 90)
        start = win.pos()
        point = QPoint(280, 28)
        delta = QPoint(65, 42)
        QTest.mousePress(win.topbar, Qt.MouseButton.LeftButton, pos=point)
        QTest.mouseMove(win.topbar, point + QPoint(1, 1))
        self.assertEqual(win.pos(), start)
        QTest.mouseMove(win.topbar, point + delta)
        self.assertEqual(win.pos(), start + delta)
        QTest.mouseRelease(win.topbar, Qt.MouseButton.LeftButton, pos=point)
        self.assertIsNone(win.centralWidget()._anchor)

        win.stack.setCurrentIndex(1)
        win._toggle_window_video()
        self.app.processEvents()
        start = win.pos()
        with patch("player_widget.QCursor.pos", return_value=win.mapToGlobal(point)):
            win.player._native_press("d")
        self.assertEqual(win.pos(), start)
        win.centralWidget().drag_to(win.mapToGlobal(point + delta))
        self.assertEqual(win.pos(), start + delta)
        win.player._native_press("u")
        win.centralWidget().drag_to(QPoint(0, 0))
        self.assertEqual(win.pos(), start + delta)
        self.assertFalse(win.player.surface._click_timer.isActive())

    def test_window_corners_follow_display_mode(self):
        win = self.window()
        win.stack.setCurrentIndex(1)
        win._toggle_window_video()
        for width in (680, 920):
            win.resize(width, 660)
            self.app.processEvents()
            self.assertEqual(win.mask().boundingRect(), win.rect())
            self.assertFalse(win.mask().contains(win.rect().topLeft()))
            self.assertFalse(win.mask().contains(win.rect().bottomRight()))
        win._toggle_fullscreen()
        self.assertTrue(win.mask().isEmpty())
        win._exit_fullscreen()
        self.assertFalse(win.mask().isEmpty())
        win._toggle_window_video()
        self.assertTrue(win.mask().isEmpty())
        win.showMaximized()
        self.app.processEvents()
        self.assertFalse(win.mask().isEmpty())

    def test_vertical_navigation_and_window_overlay(self):
        win = self.window()
        win.stack.setCurrentIndex(1)
        player = win.player
        player._stage.set_video_aspect(9 / 16)
        self.app.processEvents()
        self.assertTrue(win.queue_panel.isHidden())
        self.assertTrue(player._rail.isVisible())
        with patch.object(win, "_play_neighbor") as neighbor:
            QTest.keyClick(win, Qt.Key.Key_Down)
            neighbor.assert_called_once_with(1)
        player.btn_window.click()
        self.app.processEvents()
        self.assertEqual(player.size(), win.size())
        self.assertFalse(win.isFullScreen())
        player._idle.stop()
        player.controls.setAttribute(Qt.WidgetAttribute.WA_UnderMouse, False)
        player._rail.setAttribute(Qt.WidgetAttribute.WA_UnderMouse, False)
        player._hide_controls()
        self.assertTrue(player.controls.isHidden())
        player._reveal_controls()
        self.assertTrue(player.controls.isVisible())
        win._toggle_fullscreen()
        win._exit_fullscreen()
        self.assertTrue(win.topbar.isHidden())
        player._stage.set_video_aspect(16 / 9)
        win._exit_fullscreen()
        self.assertTrue(win.topbar.isVisible())
        self.assertTrue(win.queue_panel.isVisible())
        self.assertTrue(player._rail.isHidden())

    def test_open_button_focus_after_cancel(self):
        win = self.window()
        with patch("main_window.QFileDialog.getOpenFileNames", return_value=([], "")) as choose:
            QTest.mouseClick(win.btn_open, Qt.MouseButton.LeftButton)
            self.app.processEvents()
            choose.assert_called_once()
            self.assertFalse(win.btn_open.hasFocus())
            win.btn_brand.setFocus()
            QTest.keyClick(win.btn_brand, Qt.Key.Key_Tab)
            self.assertTrue(win.btn_open.hasFocus())
            QTest.mouseClick(win.btn_open, Qt.MouseButton.LeftButton)
            self.assertFalse(win.btn_open.hasFocus())

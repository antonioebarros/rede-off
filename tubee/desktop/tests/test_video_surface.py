"""Verifica que o alvo Qt do vídeo distingue cliques simples e duplos."""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication

from tubee.desktop.player_widget import VideoStage, VideoSurface


class VideoSurfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.application = QApplication.instance() or QApplication([])

    def setUp(self):
        self.surface = VideoSurface()
        self.addCleanup(self.surface.close)
        self.single = QSignalSpy(self.surface.clicked)
        self.double = QSignalSpy(self.surface.double_clicked)
        self.interval = self.application.doubleClickInterval()

    def test_single_click_waits_before_toggling_playback(self):
        QTest.mouseClick(self.surface, Qt.MouseButton.LeftButton)
        self.assertEqual(self.single.count(), 0)
        self.assertTrue(self.single.wait(self.interval + 300))
        self.assertEqual(self.single.count(), 1)
        self.assertEqual(self.double.count(), 0)

    def test_double_click_cancels_the_pending_single_click(self):
        QTest.mouseClick(self.surface, Qt.MouseButton.LeftButton)
        QTest.mouseDClick(self.surface, Qt.MouseButton.LeftButton)
        QTest.mouseRelease(self.surface, Qt.MouseButton.LeftButton)
        QTest.qWait(self.interval + 50)
        self.assertEqual(self.single.count(), 0)
        self.assertEqual(self.double.count(), 1)

    def test_portrait_surface_is_centered_and_resets_for_landscape(self):
        stage = VideoStage()
        self.addCleanup(stage.close)
        stage.resize(800, 640)
        stage.set_video_aspect(9 / 16)
        self.assertEqual(stage.surface.geometry().getRect(), (220, 0, 360, 640))

        stage.show()
        stage.resize(270, 640)
        self.application.processEvents()
        self.assertEqual(stage.surface.geometry().getRect(), (0, 80, 270, 480))

        stage.set_video_aspect(16 / 9)
        self.assertEqual(stage.surface.geometry(), stage.rect())

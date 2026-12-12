"""Testa a troca de tema da Rádio Pirata Desktop com o Qt sem tela."""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from pirata.desktop.audio_visualizer import SEGMENTED_DISPLAYS, WaveformBars


class VisualizerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.application = QApplication.instance() or QApplication([])

    def test_themes_preserve_and_use_the_same_audio_levels(self):
        level = 0.5
        bars = WaveformBars(read_level=lambda: level)

        for theme in ("pirata", *SEGMENTED_DISPLAYS, "tema-novo"):
            with self.subTest(theme=theme):
                before = bars._bars.copy()
                bars.set_theme(theme)
                self.assertEqual(bars._bars, before)
                self.assertEqual(bars._timer.interval(), 33)

                level = 0.25
                for _ in range(12):
                    bars._tick()
                quiet = max(bars._bars)
                level = 0.85
                bars._tick()
                self.assertGreater(max(bars._bars), quiet + 0.2)

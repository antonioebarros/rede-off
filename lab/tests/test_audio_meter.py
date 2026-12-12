"""Regressões do medidor de áudio da Rádio Pirata Desktop."""

import unittest

from pirata.desktop.audio_meter import AudioLevelMeter


class AudioMeterTests(unittest.TestCase):
    def setUp(self):
        self.meter = AudioLevelMeter()

    def frame(self, timestamp, decibels):
        prefix = AudioLevelMeter.LOG_PREFIX
        self.meter.read_log("v", "ffmpeg", f"{prefix}frame:0 pts:0 pts_time:{timestamp}")
        self.meter.read_log("v", "ffmpeg", f"{prefix}{AudioLevelMeter.RMS_KEY}={decibels}")

    def test_buffered_peak_waits_for_playback_and_falls_afterwards(self):
        self.frame(0.00, -14)
        self.frame(0.10, -5)
        self.frame(0.20, -14)
        quiet = self.meter.level_at(0.05)
        peak = self.meter.level_at(0.12)
        after = self.meter.level_at(0.24)
        self.assertGreater(quiet, 0.0)
        self.assertGreater(peak - quiet, 0.2)
        self.assertGreater(peak - after, 0.2)

    def test_short_peak_between_ui_updates_is_visible(self):
        self.frame(0.00, -14)
        quiet = self.meter.level_at(0.01)
        self.frame(0.02, -5)
        self.frame(0.04, -14)
        self.assertGreater(self.meter.level_at(0.05) - quiet, 0.2)

    def test_seek_and_silence_clear_previous_level(self):
        self.frame(10.00, -5)
        self.assertGreater(self.meter.level_at(10.01), 0.0)
        self.meter.reset()
        self.frame(2.00, "-inf")
        self.assertEqual(self.meter.level_at(2.03), 0.0)
        self.frame(2.04, -10)
        self.assertEqual(self.meter.level_at(2.30), 0.0)

"""Motor de áudio da Rádio Pirata via libmpv."""
from __future__ import annotations

import mpv
from PySide6.QtCore import QObject, Signal

from audio_meter import AudioLevelMeter


class MpvAudioEngine(QObject):
    """Wrapper Qt para reprodução de áudio via libmpv."""

    position_changed = Signal(float, float)
    paused_changed = Signal(bool)
    eof_reached = Signal()
    playback_failed = Signal()

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._duration = 0.0
        self._position = 0.0
        self._ignore_eof = False
        self._meter = AudioLevelMeter()

        self.mpv = mpv.MPV(
            vid="no",
            audio_display="no",
            keep_open="no",
            ytdl=False,
            log_handler=self._meter.read_log,
            loglevel="no",
        )

        @self.mpv.event_callback("start-file", "seek")
        def _reset_meter(_event):
            self._meter.reset()

        @self.mpv.property_observer("time-pos")
        def _on_time(_name, val):
            if val is not None:
                self._position = float(val)
                self.position_changed.emit(self._position, self._duration)

        @self.mpv.property_observer("duration")
        def _on_dur(_name, val):
            if val is not None:
                self._duration = float(val)
                self.position_changed.emit(self._position, self._duration)

        @self.mpv.property_observer("pause")
        def _on_pause(_name, val):
            if val is not None:
                self.paused_changed.emit(bool(val))

        @self.mpv.event_callback("end-file")
        def _on_end(event):
            if self._ignore_eof:
                return
            try:
                reason = event.data.reason
            except Exception:
                reason = None
            if reason == 0:  # EOF natural
                self.eof_reached.emit()
            elif reason == 4:
                self.playback_failed.emit()

        self._meter_enabled = self._start_metering()

    def _start_metering(self) -> bool:
        graph = ("asetnsamples=n=1024:p=0,astats=metadata=1:reset=1:"
                 "measure_perchannel=none:measure_overall=RMS_level,"
                 f"ametadata@pirata_meter=mode=print:key={AudioLevelMeter.RMS_KEY}")
        try:
            self.mpv.command("af", "add", f"@pirata-meter:lavfi=[{graph}]")
            self.mpv.set_loglevel("v")
        except (AttributeError, RuntimeError, SystemError):
            return False
        return True

    def audio_level(self) -> float:
        if not self._meter_enabled:
            return 0.0
        try:
            position = self.mpv.audio_pts
        except (AttributeError, RuntimeError, SystemError):
            return 0.0
        return self._meter.level_at(position) if position is not None else 0.0

    def play_url(self, url: str, cookie_header: str = "") -> None:
        self._ignore_eof = True
        self._duration = 0.0
        self._position = 0.0
        try:
            self.mpv["http-header-fields"] = [f"Cookie: {cookie_header}"] if cookie_header else []
        except Exception:
            pass
        self._ignore_eof = False
        self.mpv.pause = False
        self.mpv.play(url)

    def toggle_pause(self) -> None:
        self.mpv.pause = not bool(self.mpv.pause)

    def seek(self, seconds: float) -> None:
        try:
            self.mpv.seek(seconds, reference="relative")
        except Exception:
            pass

    def seek_abs(self, seconds: float) -> None:
        try:
            self.mpv.seek(max(0.0, seconds), reference="absolute")
        except Exception:
            pass

    def set_volume(self, vol: int) -> None:
        self.mpv.volume = max(0, min(100, vol))

    def toggle_mute(self) -> bool:
        self.mpv.mute = not bool(self.mpv.mute)
        return bool(self.mpv.mute)

    def set_speed(self, speed: float) -> None:
        self.mpv.speed = speed

    def stop(self) -> None:
        self._ignore_eof = True
        try:
            self.mpv.command("stop")
        except Exception:
            pass

    def shutdown(self) -> None:
        self._ignore_eof = True
        try:
            self.mpv.terminate()
        except Exception:
            pass

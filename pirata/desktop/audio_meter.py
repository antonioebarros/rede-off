"""Leitura dos níveis de áudio pela posição de reprodução."""
from __future__ import annotations

import math
from collections import deque
from threading import Lock


class AudioLevelMeter:
    """Consome os níveis do filtro na hora em que o áudio chega à reprodução."""

    LOG_PREFIX = "ametadata@pirata_meter: "
    RMS_KEY = "lavfi.astats.Overall.RMS_level"

    def __init__(self):
        self._lock = Lock()
        self._frames: deque[tuple[float, float]] = deque(maxlen=512)
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self._frames.clear()
            self._timestamp = None
            self._last_frame = None
            self._reference = -12.0
            self._last_position = None

    def read_log(self, _level: str, prefix: str, message: str) -> None:
        if prefix != "ffmpeg" or not message.startswith(self.LOG_PREFIX):
            return
        data = message.removeprefix(self.LOG_PREFIX)
        with self._lock:
            try:
                if data.startswith("frame:"):
                    self._timestamp = None
                    self._timestamp = float(data.rsplit("pts_time:", 1)[-1])
                elif data.startswith(f"{self.RMS_KEY}=") and self._timestamp is not None:
                    decibels = float(data.split("=", 1)[1])
                    timestamp, self._timestamp = self._timestamp, None
                    previous = self._frames[-1] if self._frames else self._last_frame
                    if previous is not None and timestamp < previous[0]:
                        self._frames.clear()
                        self._last_frame = None
                    if math.isfinite(timestamp):
                        self._frames.append((timestamp, decibels))
            except ValueError:
                self._timestamp = None

    def level_at(self, position: float) -> float:
        with self._lock:
            recent_peak = -math.inf
            while self._frames and self._frames[0][0] <= position:
                self._last_frame = self._frames.popleft()
                if position - self._last_frame[0] <= 0.045:
                    recent_peak = max(recent_peak, self._last_frame[1])
            frame = self._last_frame
            if frame is None or not 0 <= position - frame[0] <= 0.16:
                return 0.0
            decibels = max(recent_peak, frame[1])
            if not math.isfinite(decibels) or decibels <= -60:
                return 0.0
            elapsed = position - self._last_position if self._last_position is not None else 0.0
            self._last_position = position
            self._reference = max(-24.0, self._reference - 1.6 * max(0.0, min(0.1, elapsed)), decibels)
            absolute = min(1.0, 1.25 * 10 ** (decibels / 26))
            relative = 10 ** ((decibels - self._reference) / 16)
            return 0.65 * absolute + 0.35 * relative

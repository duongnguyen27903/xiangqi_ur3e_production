"""Latest raw frame storage; timestamps and generation are acquisition-owned."""
from dataclasses import dataclass
from threading import RLock
from contextlib import contextmanager
import math
import time

@dataclass(frozen=True)
class FrameSnapshot:
    sequence: int
    received_monotonic: float
    received_ms: int
    frame: object
    generation: int = 0
    color_profile: tuple | None = None

class VisionService:
    def __init__(self):
        self._lock = RLock()
        self._latest = None
        self._sequence = 0
        self._generation = 0

    def observe(self, frame, *, color_profile=None):
        stamp = time.monotonic(); wall = int(time.time()*1000)
        image = None if frame is None else frame.copy()
        with self._lock:
            self._sequence += 1
            if image is None:
                self._generation += 1
                self._latest = None
                return None
            self._latest = FrameSnapshot(self._sequence, stamp, wall, image, self._generation, color_profile)
            return FrameSnapshot(self._sequence, stamp, wall, image.copy(), self._generation, color_profile)

    def fresh(self, max_age=100.0):
        if not math.isfinite(max_age) or max_age <= 0:
            raise ValueError('Invalid frame age')
        with self._lock:
            item = self._latest
            if item is None or not 0 <= time.monotonic()-item.received_monotonic <= max_age:
                raise ValueError('No fresh camera observation')
            return FrameSnapshot(item.sequence,item.received_monotonic,item.received_ms,item.frame.copy(),item.generation,item.color_profile)

    def valid(self, item, max_age=5.0):
        with self._lock:
            return self._latest is not None and item.generation == self._generation and 0 <= time.monotonic()-item.received_monotonic <= max_age

    def generation_valid(self, generation):
        with self._lock:
            item = self._latest
            return item is not None and generation == self._generation and 0 <= time.monotonic()-item.received_monotonic <= 5

    @contextmanager
    def current(self, item):
        # Short commit section only, no inference or network IO.
        with self._lock:
            yield self.valid(item)

    def status(self):
        with self._lock:
            item = self._latest
            if item is None or not 0 <= time.monotonic()-item.received_monotonic <= 5:
                return '**Camera:** chưa có ảnh mới (<=5s).'
            h,w = item.frame.shape[:2]
            return f'**Camera:** {w} × {h} · ảnh {time.monotonic()-item.received_monotonic:.1f}s trước (raw; không xác minh bàn).'

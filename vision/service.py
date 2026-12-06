"""Independent latest camera observation; never grants motion authority.
Raw acquisition and diagnostic inference do not hold physical-task exclusion.
Only fresh idle observations may update registered game evidence; calibration
remains synchronized at its own data boundary.
"""
from dataclasses import dataclass
from threading import RLock
import math
import time

@dataclass(frozen=True)
class FrameSnapshot:
    sequence: int
    received_monotonic: float
    received_ms: int
    frame: object

class VisionService:
    def __init__(self):
        self._lock = RLock()
        self._latest = None
        self._sequence = 0

    def observe(self, frame):
        stamp = time.monotonic(); wall = int(time.time()*1000)
        image = None if frame is None else frame.copy()
        with self._lock:
            self._sequence += 1
            self._latest = None if image is None else FrameSnapshot(self._sequence, stamp, wall, image)
            return None if self._latest is None else FrameSnapshot(self._sequence, stamp, wall, image.copy())

    def fresh(self, max_age=5.0):
        if not math.isfinite(max_age) or max_age <= 0:
            raise ValueError('Invalid frame age')
        with self._lock:
            item = self._latest
        if item is None or not 0 <= time.monotonic()-item.received_monotonic <= max_age:
            raise ValueError('No fresh camera observation')
        return FrameSnapshot(item.sequence, item.received_monotonic, item.received_ms, item.frame.copy())

    def status(self):
        try:
            item = self.fresh()
        except ValueError:
            return '**Camera:** chưa có ảnh mới (<=5s).'
        h,w = item.frame.shape[:2]
        return f'**Camera:** {w} × {h} · ảnh {time.monotonic()-item.received_monotonic:.1f}s trước (raw; không xác minh bàn).'

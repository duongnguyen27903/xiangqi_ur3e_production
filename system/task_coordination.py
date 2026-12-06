"""Caller-side task exclusion and camera observation epoch; no device I/O."""
from threading import Lock, RLock
from contextlib import contextmanager
import time


@contextmanager
def _try_work(lock, message='BUSY: coordinated operation in progress; no command queued'):
    """Nonwaiting admission; the caller must explicitly submit a new request."""
    if not lock.acquire(blocking=False):
        raise RuntimeError(message)
    try:
        yield
    finally:
        lock.release()


class PhysicalTaskLock:
    """Exclusive physical/commissioning task, independent of vision and serial reads.

    Reentrant for a synchronous caller's nested steps. Camera evidence may commit
    only if acquired after the last task and no task is active. The short state
    lock is never held during inference or I/O to physical devices.
    """
    def __init__(self):
        self._mutex = RLock()
        self._state = Lock()
        self._depth = 0
        self._last_release = float('-inf')

    def acquire(self, blocking=True):
        if not self._mutex.acquire(blocking=blocking):
            return False
        with self._state:
            self._depth += 1
        return True

    def release(self):
        with self._state:
            self._mutex.release()
            self._depth -= 1
            if self._depth == 0:
                self._last_release = time.monotonic()

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *_):
        self.release()

    @property
    def active(self):
        with self._state:
            return self._depth != 0

    @contextmanager
    def observation(self, received_monotonic):
        # The caller holds its vision-data lock. No inference in this scope.
        with self._state:
            yield self._last_release if self._depth == 0 and received_monotonic > self._last_release else None

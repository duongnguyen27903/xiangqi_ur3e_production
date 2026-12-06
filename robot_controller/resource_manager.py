"""Device state and scoped physical-task exclusion; no application-wide lock."""
import time
from dataclasses import dataclass, replace
from threading import Lock, RLock
from contextlib import contextmanager
from typing import Optional, Tuple


@contextmanager
def try_work(lock, message='BUSY: coordinated operation in progress; no command queued'):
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


@dataclass(frozen=True)
class GripperState:
    config: Optional[Tuple[str, str, int, int]] = None
    uncertain: bool = False
    command_pending: bool = False


class ResourceManager:
    """One gripper connection/acknowledgement record; no shared device lock."""
    def __init__(self):
        self._state_lock = Lock()
        self._gripper_registered = False
        self._gripper_state = GripperState()

    def bind_gripper(self):
        # Prevent duplicate drivers for the same connection record, not caller authorization.
        with self._state_lock:
            if self._gripper_registered:
                raise RuntimeError('Gripper driver already registered')
            self._gripper_registered = True

    def gripper_state(self):
        with self._state_lock:
            return self._gripper_state

    def connected(self, config):
        with self._state_lock:
            if self._gripper_state.config is not None:
                raise RuntimeError('Gripper session already connected')
            self._gripper_state = replace(self._gripper_state, config=tuple(config))

    def command_started(self):
        with self._state_lock:
            state = self._gripper_state
            if state.config is None or state.config[0] != 'hardware' or state.uncertain:
                raise RuntimeError('No verified hardware session available for a new command')
            self._gripper_state = replace(state, uncertain=True, command_pending=True)

    def command_acknowledged(self):
        with self._state_lock:
            state = self._gripper_state
            if not state.command_pending:
                raise RuntimeError('No pending hardware command to acknowledge')
            self._gripper_state = replace(state, uncertain=False, command_pending=False)

    def mark_uncertain(self):
        """A failed hardware operation is not evidence of a safe release."""
        with self._state_lock:
            self._gripper_state = replace(self._gripper_state, uncertain=True, command_pending=False)

    def disconnected(self, *, verified):
        with self._state_lock:
            # Only the existing verified disconnect path clears uncertainty.
            state = self._gripper_state
            hardware = state.config is not None and state.config[0] == 'hardware'
            self._gripper_state = GripperState(uncertain=(not verified and (state.uncertain or hardware)))

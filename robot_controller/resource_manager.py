"""Shared I/O lock and SUSGRIP command acknowledgement, not game ownership."""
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


@dataclass(frozen=True)
class GripperState:
    config: Optional[Tuple[str, str, int, int]] = None
    uncertain: bool = False
    command_pending: bool = False

    @property
    def blocks_arm(self):
        return self.uncertain or (self.config is not None and self.config[0] == 'hardware')


class ResourceManager:
    """One shared I/O lock and one gripper connection record; no game state."""
    def __init__(self, *, work_lock=None):
        self.work_lock = RLock() if work_lock is None else work_lock
        self._state_lock = Lock()
        self._gripper_registered = False
        self._gripper_state = GripperState()

    def bind_gripper(self):
        # Prevent duplicate drivers for the same connection record, not caller authorization.
        with self.work_lock, self._state_lock:
            if self._gripper_registered:
                raise RuntimeError('Gripper driver already registered')
            self._gripper_registered = True

    def gripper_state(self):
        with self._state_lock:
            return self._gripper_state

    def connected(self, config):
        with self.work_lock, self._state_lock:
            if self._gripper_state.config is not None:
                raise RuntimeError('Gripper session already connected')
            self._gripper_state = replace(self._gripper_state, config=tuple(config))

    def command_started(self):
        with self.work_lock, self._state_lock:
            state = self._gripper_state
            if state.config is None or state.config[0] != 'hardware' or state.uncertain:
                raise RuntimeError('No verified hardware session available for a new command')
            self._gripper_state = replace(state, uncertain=True, command_pending=True)

    def command_acknowledged(self):
        with self.work_lock, self._state_lock:
            state = self._gripper_state
            if not state.command_pending:
                raise RuntimeError('No pending hardware command to acknowledge')
            self._gripper_state = replace(state, uncertain=False, command_pending=False)

    def mark_uncertain(self):
        """A failed hardware operation is not evidence of a safe release."""
        with self.work_lock, self._state_lock:
            self._gripper_state = replace(self._gripper_state, uncertain=True, command_pending=False)

    def disconnected(self, *, verified):
        with self.work_lock, self._state_lock:
            # Only the existing verified disconnect path clears uncertainty.
            state = self._gripper_state
            hardware = state.config is not None and state.config[0] == 'hardware'
            self._gripper_state = GripperState(uncertain=(not verified and (state.uncertain or hardware)))

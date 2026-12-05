"""In-process device ownership; not a route authority or hardware interlock.

T03 phase 1: share the existing application work lock with the gripper
session. Keep the commissioned/manual hardware-session exclusion policy.
Camera lock separation and cross-process device ownership are not provided.
"""
from dataclasses import dataclass, replace
from threading import RLock
from typing import Optional, Tuple


@dataclass(frozen=True)
class GripperState:
    config: Optional[Tuple[str, str, int, int]] = None
    uncertain: bool = False

    @property
    def blocks_arm(self):
        return self.uncertain or (self.config is not None and self.config[0] == 'hardware')


class ResourceManager:
    """One application-scoped lock and one registered gripper session.

    The driver and all physical checks remain in GripperSession. All state
    changes and device I/O use the same reentrant lock as existing app actions.
    Registration is for the lifetime of this manager, not a connection lease.
    """
    def __init__(self):
        self.work_lock = RLock()
        self._gripper_owner = None
        self._gripper_state = GripperState()

    def bind_gripper(self):
        with self.work_lock:
            if self._gripper_owner is not None:
                raise RuntimeError('ResourceManager already owns a gripper session')
            self._gripper_owner = object()
            return self._gripper_owner

    def _require_owner(self, owner):
        if self._gripper_owner is None or owner is not self._gripper_owner:
            raise RuntimeError('Unknown gripper session owner')

    def gripper_state(self):
        with self.work_lock:
            return self._gripper_state

    def connected(self, owner, config):
        with self.work_lock:
            self._require_owner(owner)
            if self._gripper_state.config is not None:
                raise RuntimeError('Gripper session already connected')
            self._gripper_state = replace(self._gripper_state, config=tuple(config))

    def command_started(self, owner):
        with self.work_lock:
            self._require_owner(owner)
            self._gripper_state = replace(self._gripper_state, uncertain=True)

    def command_acknowledged(self, owner):
        with self.work_lock:
            self._require_owner(owner)
            self._gripper_state = replace(self._gripper_state, uncertain=False)

    def disconnected(self, owner, *, verified):
        with self.work_lock:
            self._require_owner(owner)
            # Only the existing verified disconnect path clears uncertainty.
            self._gripper_state = GripperState(uncertain=(self._gripper_state.uncertain and not verified))

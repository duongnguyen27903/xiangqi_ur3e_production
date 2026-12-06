"""In-process device ownership; not a route authority or hardware interlock.

T03 phase 2: share the application work lock with the gripper session;
track command acknowledgement and retain uncertainty on unverified release.
T10.08: reserve device I/O for an active game task, not an armed idle match.
Camera lock separation and cross-process device ownership are not provided.
"""
from dataclasses import dataclass, replace
from threading import RLock
from typing import Optional, Tuple


@dataclass(frozen=True)
class GripperState:
    config: Optional[Tuple[str, str, int, int]] = None
    uncertain: bool = False
    command_pending: bool = False

    @property
    def blocks_arm(self):
        return self.uncertain or (self.config is not None and self.config[0] == 'hardware')


@dataclass(frozen=True)
class GameState:
    armed: bool = False
    active: bool = False

    @property
    def reserved(self):
        # ARM is game protocol readiness, not an idle-device reservation.
        return self.active


class ResourceManager:
    """One application-scoped I/O lock and one game/gripper owner each.

    Device I/O and gripper state use work_lock. Game admission shares it;
    game state revocation uses a separate short lock so cancellation is not
    blocked by device I/O. Owner tokens are in-process, not safety interlocks.
    Registration is for the lifetime of this manager, not a connection lease.
    """
    def __init__(self, *, work_lock=None):
        self.work_lock = RLock() if work_lock is None else work_lock
        # Separate short state lock: cancellation must not wait for device I/O.
        self._game_lock = RLock()
        self._game_owner = None
        self._game_state = GameState()
        self._gripper_owner = None
        self._gripper_state = GripperState()

    def bind_game(self):
        """Register one local bridge, not a remote client or motion authority."""
        with self._game_lock:
            if self._game_owner is not None:
                raise RuntimeError('ResourceManager already owns a game bridge')
            self._game_owner = object()
            return self._game_owner

    def _require_game_owner(self, owner):
        if self._game_owner is None or owner is not self._game_owner:
            raise RuntimeError('Unknown game session owner')

    def game_state(self):
        with self._game_lock:
            return self._game_state

    def arm_game(self, owner):
        # Serialize the protocol handshake; do not reserve idle devices.
        with self.work_lock, self._game_lock:
            self._require_game_owner(owner)
            if self._game_state.active:
                raise RuntimeError('Game cycle is active')
            self._game_state = GameState(armed=True)

    def begin_game_cycle(self, owner):
        with self.work_lock, self._game_lock:
            self._require_game_owner(owner)
            if not self._game_state.armed or self._game_state.active:
                raise RuntimeError('Game reservation is not available')
            self._game_state = GameState(armed=True, active=True)

    def revoke_game(self, owner):
        # Never wait on work_lock; an active synchronous cycle still owns it.
        with self._game_lock:
            self._require_game_owner(owner)
            self._game_state = replace(self._game_state, armed=False)

    def finish_game_cycle(self, owner):
        with self._game_lock:
            self._require_game_owner(owner)
            if not self._game_state.active:
                raise RuntimeError('No active game cycle')
            self._game_state = replace(self._game_state, active=False)

    def require_cycle_access(self, game_owner=None):
        """Software admission only. Call under work_lock; never certifies safety."""
        with self._game_lock:
            state = self._game_state
            if game_owner is None:
                if state.reserved:
                    raise RuntimeError('Chu trình game đang thực thi; không chen lệnh thủ công.')
            else:
                self._require_game_owner(game_owner)
                if not state.armed or not state.active:
                    raise RuntimeError('Quyền chu trình game không còn hợp lệ.')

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
            state = self._gripper_state
            if state.config is None or state.config[0] != 'hardware' or state.uncertain:
                raise RuntimeError('No verified hardware session available for a new command')
            self._gripper_state = replace(state, uncertain=True, command_pending=True)

    def command_acknowledged(self, owner):
        with self.work_lock:
            self._require_owner(owner)
            state = self._gripper_state
            if not state.command_pending:
                raise RuntimeError('No pending hardware command to acknowledge')
            self._gripper_state = replace(state, uncertain=False, command_pending=False)

    def mark_uncertain(self, owner):
        """A failed hardware operation is not evidence of a safe release."""
        with self.work_lock:
            self._require_owner(owner)
            self._gripper_state = replace(self._gripper_state, uncertain=True, command_pending=False)

    def disconnected(self, owner, *, verified):
        with self.work_lock:
            self._require_owner(owner)
            # Only the existing verified disconnect path clears uncertainty.
            state = self._gripper_state
            hardware = state.config is not None and state.config[0] == 'hardware'
            self._gripper_state = GripperState(uncertain=(not verified and (state.uncertain or hardware)))

"""Local one-click candidate updater. Verifies affected baseline files; no commit/push or equipment operations."""
import argparse
import json
import os
import tempfile
from datetime import datetime, timezone
import ast
import hashlib
from pathlib import Path
import subprocess

BASE = '44db6325ba346a685d3f7ea495364de27bb3c3e2'
HERE = Path(__file__).resolve().parent
EXPECTED_BLOBS = {'robot_controller/resource_manager.py': 'a2c1b3c7fdc59826576b9cd9dfd3aaabeaf3f3f3',
 'robot_controller/supervised_game.py': '3bce663a663a86ad143cd25771cac26a7bf8d410',
 'robot_controller/gripper_session.py': 'aa9111ef8a83e46a228c25ccca4d6cd35eaa0a5e',
 'robot_controller/hardware_cycle.py': 'e33a2d22670b9323f09bd0b5e2d74bab3143cf83',
 'app.py': 'd94b6f693cf95682acba39a76c6de2e999b5dab0',
 'server/game_manager.js': 'e70353cdb4a611a7d9c093b7bdfdb3cfacd6acab',
 'AGENTS.md': 'e3805adb94b77ce279892ea18ed8a3ee3fd5fdd0',
 'ROADMAP.md': '42d38db36c03c350c031634ae9cc8651df48cb77',
 'PROJECT_STATE.md': 'daff64d007c24e5650d7123547c39daefb3a5b4f',
 'ARCHITECTURE.md': '0f05f50ccdca1a302dc7dcbd59e20ae9f194386e',
 'SYSTEM_DESCRIPTION.md': '053fd801652dbff470700fd3b1cf0d478d501838',
 'docs/tracking/decisions.md': '12b427616408bc166903de8482d17830b058cee3',
 'docs/tracking/D10_motion_gate_policy.md': '0f7034055cd167a851b4661b2287a18a337d5bb7',
 'docs/tracking/development_assets.md': '149a382d9079f81517672e45f62fb5f6271f1e9d',
 'docs/tracking/issues.md': 'aedd481ba0779c7c0ea5c110aa4053372252b262',
 'docs/tracking/acceptance.md': 'd27edacbcc42fb25e67b5f07c686dab7cd599aff',
 'docs/tracking/journal.md': '05257a4260ef0799c938080f5e6e5338626919b1',
 'docs/tracking/README.md': 'b7bf6a60cb0fd53544e62fb96201ab17bc57de85',
 'CHANGELOG.md': 'd88a40651d19b7093d09d85f8a7671309e546605'}

CHECK_ONLY_BLOBS = {'calibration_identity.py': '40f30c0ddac2784ea9e27c47b3e651df2bf3b4af',
 'robot_controller/pick_place.py': '18397f68eecd92bbb5896f6ca8ccc20d52de2164',
 'robot_controller/ur3e_driver.py': 'a8d432ca350230c95be678232e8049c3bb0ec3b0',
 'robot_controller/motion_cycle.py': '4ffa5e926e76566d9df18826087b446e384bad1d',
 'robot_controller/cycle_preview.py': 'cd53626d0f738c7c114eabd7409831099e39710f',
 'robot_controller/precision_preview.py': 'c21a168bb7f863175692408d77e34585d8b33489',
 'robot_controller/adaptive_board_test.py': 'bacd39979a8c87f8d6d1a7f25b99b9ca4f4856e7',
 'robot_controller/adaptive_corner_test.py': 'edebf8bdc0a16fe83bc795e4e29b3a3688d4caa6',
 'robot_controller/reachability.py': 'c760ab819a7f50e8ecfdd125e7dc096bd16b0c93',
 'vision/base_registration.py': '45d6d033a1c11f8feb45086a31758134cf864d5d',
 'server/server.js': 'e1145cf52138370d9ebf64e4cb055604327f233f'}

EDITS = {'robot_controller/resource_manager.py': [('Camera lock separation and cross-process device ownership are not '
                                           'provided.',
                                           'T03 phase 4: reserve the device pair for a game session separately from '
                                           'connection.\n'
                                           'Camera lock separation and cross-process device ownership are not '
                                           'provided.'),
                                          ('class ResourceManager:\n',
                                           '@dataclass(frozen=True)\n'
                                           'class GameState:\n'
                                           '    armed: bool = False\n'
                                           '    active: bool = False\n'
                                           '\n'
                                           '    @property\n'
                                           '    def reserved(self):\n'
                                           '        return self.armed or self.active\n'
                                           '\n'
                                           '\n'
                                           'class ResourceManager:\n'),
                                          ('    def __init__(self):\n        self.work_lock = RLock()',
                                           '    def __init__(self, *, work_lock=None):\n'
                                           '        self.work_lock = RLock() if work_lock is None else work_lock\n'
                                           '        # Separate short state lock: cancellation must not wait for device '
                                           'I/O.\n'
                                           '        self._game_lock = RLock()\n'
                                           '        self._game_owner = None\n'
                                           '        self._game_state = GameState()'),
                                          ('    def bind_gripper(self):',
                                           '    def bind_game(self):\n'
                                           '        """Register one local bridge, not a remote client or motion '
                                           'authority."""\n'
                                           '        with self._game_lock:\n'
                                           '            if self._game_owner is not None:\n'
                                           "                raise RuntimeError('ResourceManager already owns a game "
                                           "bridge')\n"
                                           '            self._game_owner = object()\n'
                                           '            return self._game_owner\n'
                                           '\n'
                                           '    def _require_game_owner(self, owner):\n'
                                           '        if self._game_owner is None or owner is not self._game_owner:\n'
                                           "            raise RuntimeError('Unknown game session owner')\n"
                                           '\n'
                                           '    def game_state(self):\n'
                                           '        with self._game_lock:\n'
                                           '            return self._game_state\n'
                                           '\n'
                                           '    def arm_game(self, owner):\n'
                                           '        # Serialize admission with manual operations; caller performs '
                                           'preflight.\n'
                                           '        with self.work_lock, self._game_lock:\n'
                                           '            self._require_game_owner(owner)\n'
                                           '            if self._game_state.active:\n'
                                           "                raise RuntimeError('Game cycle is active')\n"
                                           '            self._game_state = GameState(armed=True)\n'
                                           '\n'
                                           '    def begin_game_cycle(self, owner):\n'
                                           '        with self.work_lock, self._game_lock:\n'
                                           '            self._require_game_owner(owner)\n'
                                           '            if not self._game_state.armed or self._game_state.active:\n'
                                           "                raise RuntimeError('Game reservation is not available')\n"
                                           '            self._game_state = GameState(armed=True, active=True)\n'
                                           '\n'
                                           '    def revoke_game(self, owner):\n'
                                           '        # Never wait on work_lock; an active synchronous cycle still owns '
                                           'it.\n'
                                           '        with self._game_lock:\n'
                                           '            self._require_game_owner(owner)\n'
                                           '            self._game_state = replace(self._game_state, armed=False)\n'
                                           '\n'
                                           '    def finish_game_cycle(self, owner):\n'
                                           '        with self._game_lock:\n'
                                           '            self._require_game_owner(owner)\n'
                                           '            if not self._game_state.active:\n'
                                           "                raise RuntimeError('No active game cycle')\n"
                                           '            self._game_state = replace(self._game_state, active=False)\n'
                                           '\n'
                                           '    def require_cycle_access(self, game_owner=None):\n'
                                           '        """Software admission only. Call under work_lock; never certifies '
                                           'safety."""\n'
                                           '        with self._game_lock:\n'
                                           '            state = self._game_state\n'
                                           '            if game_owner is None:\n'
                                           '                if state.reserved:\n'
                                           "                    raise RuntimeError('DISARM game trước khi thao tác "
                                           "thiết bị thủ công.')\n"
                                           '            else:\n'
                                           '                self._require_game_owner(game_owner)\n'
                                           '                if not state.armed or not state.active:\n'
                                           "                    raise RuntimeError('Quyền chu trình game không còn hợp "
                                           "lệ.')\n"
                                           '\n'
                                           '    def bind_gripper(self):'),
                                          ('    """One application-scoped lock and one registered gripper session.\n'
                                           '\n'
                                           '    The driver and all physical checks remain in GripperSession. All '
                                           'state\n'
                                           '    changes and device I/O use the same reentrant lock as existing app '
                                           'actions.\n'
                                           '    Registration is for the lifetime of this manager, not a connection '
                                           'lease.\n'
                                           '    """',
                                           '    """One application-scoped I/O lock and one game/gripper owner each.\n'
                                           '\n'
                                           '    Device I/O and gripper state use work_lock. Game admission shares it;\n'
                                           '    game state revocation uses a separate short lock so cancellation is '
                                           'not\n'
                                           '    blocked by device I/O. Owner tokens are in-process, not safety '
                                           'interlocks.\n'
                                           '    Registration is for the lifetime of this manager, not a connection '
                                           'lease.\n'
                                           '    """')],
 'robot_controller/supervised_game.py': [('from robot_controller.game_cycle import decode_move',
                                          'from robot_controller.game_cycle import decode_move\n'
                                          'from robot_controller.resource_manager import ResourceManager'),
                                         ('def __init__(self, url, cycle, consensus, reset_vision):',
                                          'def __init__(self, url, cycle, consensus, reset_vision, *, '
                                          'resources=None):'),
                                         ('        self.armed = False\n        self.active = False',
                                          "        configured = getattr(cycle, 'resources', None)\n"
                                          '        self.resources = resources if resources is not None else '
                                          'configured\n'
                                          '        if self.resources is None:\n'
                                          '            self.resources = ResourceManager(work_lock=cycle.work_lock)\n'
                                          '        if self.resources.work_lock is not cycle.work_lock or (configured '
                                          'is not None and configured is not self.resources):\n'
                                          "            raise ValueError('Game bridge and cycle must share the same "
                                          "ResourceManager lock')\n"
                                          '        self._game_owner = self.resources.bind_game()'),
                                         ('    def start(self):',
                                          '    @property\n'
                                          '    def armed(self):\n'
                                          '        return self.resources.game_state().armed\n'
                                          '\n'
                                          '    @property\n'
                                          '    def active(self):\n'
                                          '        return self.resources.game_state().active\n'
                                          '\n'
                                          '    def _revoke_locked(self):\n'
                                          '        # Call with bridge.lock. Revocation never waits on work_lock.\n'
                                          '        self.cancel.set()\n'
                                          '        self.pending = None\n'
                                          '        self.resources.revoke_game(self._game_owner)\n'
                                          '\n'
                                          '    def start(self):'),
                                         ('                self.cancel.set(); self.armed = False; return False',
                                          '                self._revoke_locked(); return False'),
                                         ('            self.ws = ws; self.serial += 1; self.state = None; self.armed = '
                                          'False\n'
                                          '            self.cancel.set(); self.pending = None',
                                          '            self.ws = ws; self.serial += 1; self.state = None\n'
                                          '            self._revoke_locked()'),
                                         ('            self.ws = None; self.armed = False; self.cancel.set(); '
                                          'self.pending = None',
                                          '            self.ws = None; self._revoke_locked()'),
                                         ('        try:\n            data = json.loads(raw)',
                                          '        try:\n'
                                          '            with self.lock:\n'
                                          '                if self.ws is not ws:\n'
                                          '                    return\n'
                                          '            data = json.loads(raw)'),
                                         ("                with self.lock: self.state = data.get('state')",
                                          '                with self.lock:\n'
                                          '                    if self.ws is not ws: return\n'
                                          "                    self.state = data.get('state')"),
                                         ('                with self.lock: self.state = data',
                                          '                with self.lock:\n'
                                          '                    if self.ws is not ws: return\n'
                                          '                    self.state = data'),
                                         ('                            self.cancel.clear(); self.armed = True',
                                          '                            self.resources.arm_game(self._game_owner)\n'
                                          '                            self.cancel.clear()'),
                                         ('                    self.cancel.set(); self.armed = False; self.pending = '
                                          'None',
                                          '                    if self.ws is not ws: return\n'
                                          '                    self._revoke_locked()'),
                                         ('                with self.lock:\n'
                                          '                    if not self.armed or self.active or self.pending is not '
                                          'None or self.cancel.is_set():',
                                          '                with self.lock:\n'
                                          '                    if self.ws is not ws: return\n'
                                          '                    if not self.armed or self.active or self.pending is not '
                                          'None or self.cancel.is_set():'),
                                         ('                self.last = str(exc); self.cancel.set(); self.armed = False',
                                          '                if self.ws is ws:\n'
                                          '                    self.last = str(exc); self._revoke_locked()'),
                                         ('            return self.active or self.armed or self.pending is not None',
                                          '            return self.resources.game_state().reserved or self.pending is '
                                          'not None'),
                                         ('                self.active = True; self.pending = None; serial = '
                                          'self.serial',
                                          '                self.resources.begin_game_cycle(self._game_owner)\n'
                                          '                self.pending = None; serial = self.serial'),
                                         ('                report = '
                                          'self.cycle.run(src,dst,confirmed=True,publishing=False,cancelled=self.cancel.is_set)',
                                          '                report = '
                                          'self.cycle.run(src,dst,confirmed=True,publishing=False,cancelled=self.cancel.is_set,game_owner=self._game_owner)'),
                                         ('            finally:\n'
                                          '                self.reset_vision()\n'
                                          '                with self.lock:\n'
                                          '                    self.active = False\n'
                                          '                    if self.cancel.is_set() and serial == self.serial:\n'
                                          '                        # ACK means session permission revoked, not '
                                          'certified safety.\n'
                                          '                        '
                                          "self.send({'type':'ROBOT_DISARMED','armed':False,'message':'Chu trình đã "
                                          "trả về; kiểm tra trạng thái thực tế.'})",
                                          '            finally:\n'
                                          '                try:\n'
                                          '                    self.reset_vision()\n'
                                          '                except Exception as exc:\n'
                                          '                    with self.lock:\n'
                                          "                        self.last = 'Lỗi reset camera: ' + str(exc)\n"
                                          '                        self._revoke_locked()\n'
                                          '                finally:\n'
                                          '                    with self.lock:\n'
                                          '                        self.resources.finish_game_cycle(self._game_owner)\n'
                                          '                        if self.cancel.is_set() and serial == self.serial:\n'
                                          '                            # ACK means session permission revoked, not '
                                          'certified safety.\n'
                                          '                            '
                                          "self.send({'type':'ROBOT_DISARMED','armed':False,'message':'Chu trình đã "
                                          "trả về; kiểm tra trạng thái thực tế.'})"),
                                         ('                '
                                          "self.send({'type':'ROBOT_STATUS','taskId':p['taskId'],'phase':'EXECUTING','message':'Đang "
                                          "thực hiện chu trình thật có giám sát.'})",
                                          '                with self.lock:\n'
                                          '                    if serial != self.serial or self.cancel.is_set() or not '
                                          "self.send({'type':'ROBOT_STATUS','taskId':p['taskId'],'phase':'EXECUTING','message':'Đang "
                                          "thực hiện chu trình thật có giám sát.'}):\n"
                                          "                        raise RuntimeError('Game session cancelled before "
                                          "cycle start')")],
 'robot_controller/gripper_session.py': [('    def connect(self, mode, port, slave, baud):\n        with self.lock:',
                                          '    def connect(self, mode, port, slave, baud):\n'
                                          '        with self.lock:\n'
                                          '            self.resources.require_cycle_access()'),
                                         ('    def move(self, target, *, confirmed, speed=None, force=None, '
                                          'publishing=False):\n'
                                          '        with self.lock:',
                                          '    def move(self, target, *, confirmed, speed=None, force=None, '
                                          'publishing=False, game_owner=None):\n'
                                          '        with self.lock:\n'
                                          '            self.resources.require_cycle_access(game_owner)'),
                                         ('    def disconnect(self, confirmed_empty=False):\n        with self.lock:',
                                          '    def disconnect(self, confirmed_empty=False):\n'
                                          '        with self.lock:\n'
                                          '            self.resources.require_cycle_access()')],
 'robot_controller/hardware_cycle.py': [('    def __init__(self, pick_place, work_lock, authority=None):',
                                         '    def __init__(self, pick_place, work_lock, authority=None, *, '
                                         'resources=None):'),
                                        ('        self.authority = authority\n',
                                         '        self.authority = authority\n'
                                         '        self.resources = resources\n'
                                         '        if resources is not None and (resources.work_lock is not work_lock '
                                         'or\n'
                                         '                                      pick_place.grip.resources is not '
                                         'resources):\n'
                                         "            raise ValueError('HardwareCycle and gripper must share "
                                         "ResourceManager')\n"),
                                        ('    def run(self, src, dst, *, confirmed, publishing=False, '
                                         'cancelled=lambda: False):',
                                         '    def run(self, src, dst, *, confirmed, publishing=False, '
                                         'cancelled=lambda: False, game_owner=None):'),
                                        ("                if cancelled(): raise RuntimeError('Game task cancelled "
                                         "before start')",
                                         '                if self.resources is not None:\n'
                                         '                    self.resources.require_cycle_access(game_owner)\n'
                                         '                elif game_owner is not None:\n'
                                         "                    raise RuntimeError('Game cycle requires a shared "
                                         "ResourceManager')\n"
                                         "                if cancelled(): raise RuntimeError('Game task cancelled "
                                         "before start')"),
                                        ("                    if cancelled(): raise RuntimeError('Game task cancelled: "
                                         "'+phase)",
                                         '                    if self.resources is not None:\n'
                                         '                        self.resources.require_cycle_access(game_owner)\n'
                                         "                    if cancelled(): raise RuntimeError('Game task cancelled: "
                                         "'+phase)"),
                                        ('                    info = grip.move(target, confirmed=confirmed, '
                                         'publishing=publishing)',
                                         '                    if self.resources is None:\n'
                                         '                        info = grip.move(target, confirmed=confirmed, '
                                         'publishing=publishing)\n'
                                         '                    else:\n'
                                         '                        info = grip.move(target, confirmed=confirmed, '
                                         'publishing=publishing, game_owner=game_owner)')],
 'app.py': [('hardware_cycle=HardwareCycle(pick_place,work_lock)',
             'hardware_cycle=HardwareCycle(pick_place,work_lock,resources=device_resources)'),
            ('game_bridge = SupervisedGameBridge(WS_URL, hardware_cycle, full_consensus, reset_game_vision)',
             'game_bridge = SupervisedGameBridge(WS_URL, hardware_cycle, full_consensus, reset_game_vision, '
             'resources=device_resources)')],
 'server/game_manager.js': [("      this.state.gameStatus = 'FINISHED';\n"
                             '      this.state.winner = this.humanSide;\n'
                             "      this.broadcast({ type: 'GAME_OVER', winner: this.humanSide });\n"
                             '      this.emitState();\n'
                             '      return;',
                             '      this.finishGame(this.humanSide);\n      return;'),
                            ("      if (this.state.gameStatus !== 'ERROR') {\n        if (!this.getCameraClient())",
                             "      if (!['ERROR', 'FINISHED'].includes(this.state.gameStatus)) {\n"
                             '        if (!this.getCameraClient())'),
                            ("    this.broadcast({ type: 'GAME_OVER', winner: normalizedWinner });\n"
                             '    this.emitState();',
                             "    this.broadcast({ type: 'GAME_OVER', winner: normalizedWinner });\n"
                             '    // Match completion revokes game admission through the existing ACK handshake.\n'
                             '    // Never claim hardware stopped/disconnected; a pending task uses its error path.\n'
                             "    if (this.executionMode === 'hardware' && !this.pendingRobotMove &&\n"
                             '        !this.robotDisarmPending && (this.hardwareArmed || this.robotArmPending) &&\n'
                             '        this.getRobotClient()) {\n'
                             '      this.disarmHardware();\n'
                             '    }\n'
                             '    this.emitState();'),
                            ("        this.state.robotStatus = 'DISARMING_NOT_READY';\n"
                             "        this.state.gameStatus = 'WAITING_FOR_HARDWARE_ARM';\n"
                             '        this.state.lastError',
                             "        this.state.robotStatus = 'DISARMING_NOT_READY';\n"
                             "        if (this.state.gameStatus !== 'FINISHED') this.state.gameStatus = "
                             "'WAITING_FOR_HARDWARE_ARM';\n"
                             '        this.state.lastError'),
                            ("        this.state.robotStatus = 'DISARMING_NOT_READY';\n"
                             "        this.state.gameStatus = 'WAITING_FOR_HARDWARE_ARM';\n"
                             '      }',
                             "        this.state.robotStatus = 'DISARMING_NOT_READY';\n"
                             "        if (this.state.gameStatus !== 'FINISHED') this.state.gameStatus = "
                             "'WAITING_FOR_HARDWARE_ARM';\n"
                             '      }'),
                            ("      this.state.robotStatus = 'ARM_REJECTED_DISARMING';\n"
                             "      this.state.gameStatus = 'WAITING_FOR_HARDWARE_ARM';",
                             "      this.state.robotStatus = 'ARM_REJECTED_DISARMING';\n"
                             "      if (this.state.gameStatus !== 'FINISHED') this.state.gameStatus = "
                             "'WAITING_FOR_HARDWARE_ARM';"),
                            ('      data.armed === true && !this.robotDisarmPending && this.getRobotClient()',
                             "      data.armed === true && this.state.gameStatus !== 'FINISHED' && "
                             '!this.robotDisarmPending && this.getRobotClient()'),
                            ("    this.state.robotStatus = 'ARM_FAILED';\n"
                             "    this.state.gameStatus = 'WAITING_FOR_HARDWARE_ARM';",
                             "    this.state.robotStatus = 'ARM_FAILED';\n"
                             "    if (this.state.gameStatus !== 'FINISHED') this.state.gameStatus = "
                             "'WAITING_FOR_HARDWARE_ARM';"),
                            ('    // Two-stage ARM: the robot client opens RTDE control only after this request,\n'
                             '    // then acknowledges ROBOT_ARMED. Game play cannot start before the ACK.',
                             '    // Two-stage ARM: the local bridge reserves the device pair, then acknowledges\n'
                             '    // ROBOT_ARMED. This grants task admission, not RTDE motion or a route.'),
                            ("    this.broadcast({ type: 'HARDWARE_DISARMING', message: 'Đang chờ robot đóng kênh RTDE "
                             "Control.' });",
                             "    this.broadcast({ type: 'HARDWARE_DISARMING', message: 'Đang chờ xác nhận thu hồi "
                             "quyền phiên game; không phải lệnh dừng chuyển động.' });")],
 'PROJECT_STATE.md': [('HEAD GitHub quan sát `58f9265e4b7cf7885e24a1f165d72edca5ccbd9b` (`update : t03_3`)',
                       'HEAD GitHub quan sát `44db6325ba346a685d3f7ea495364de27bb3c3e2` (HF01 trên main)'),
                      ('bước 3 có trên main, chưa nghiệm thu đầy đủ; HF01 candidate xử lý blocker R16.',
                       'bước 3 có trên main, chưa nghiệm thu đầy đủ; HF01 đã nghiệm thu xem trước (E17); T03.04 '
                       'candidate.')],
 'ROADMAP.md': [('T03.03 trên main, còn lỗi R16 chặn nghiệm thu; HF01 (phạm vi định danh T04) ưu tiên P0.',
                 'T03.03 trên main; HF01 đã khôi phục lập tuyến xem trước (E17); T03.04 đang review.'),
                ('Đang làm (bước 3 review)', 'Đang làm (bước 4 review)'),
                ('Đang làm (HF01 định danh candidate)', 'Đang làm (HF01 định danh đạt preview)')],
 'SYSTEM_DESCRIPTION.md': [('- Nền quan sát: `main`, `58f9265e4b7cf7885e24a1f165d72edca5ccbd9b` (update : t03_3, '
                            '05/12/2026). GitHub đã có T03.03; HF01 dựa trên commit này, không dùng ZIP V7. Commit T02 '
                            'đối chiếu: `27206b46c60dab9e6e8c384290ec768c32951b1a`.',
                            '- Nền quan sát: `main`, `44db6325ba346a685d3f7ea495364de27bb3c3e2` (HF01 trên main, '
                            '05/12/2026); T03.04 dựa trên commit này, không dùng ZIP V7. Commit T02 đối chiếu: '
                            '`27206b46c60dab9e6e8c384290ec768c32951b1a`.'),
                           ('T03.03 có trên main, chưa nghiệm thu toàn T03; lỗi R16 chặn preview. HF01 candidate; xem '
                            'mục 14.',
                            'T03.03 có trên main, chưa nghiệm thu toàn T03; HF01 đã nghiệm thu preview E17, T03.04 '
                            'candidate; xem mục 15.')]}

APPENDS = {'AGENTS.md': '## D13 — Quyền điều phối theo phiên game (T03.04)\n'
              'Game Server chỉ quản lý luật/lượt/match và yêu cầu gắp–đặt, không sở hữu driver RTDE/Modbus hoặc route '
              'authority. Match hardware xin quyền độc quyền cặp UR3e + SUSGRIP qua ARM/ACK hiện có; match simulation '
              'không xin quyền thiết bị thật. Python ResourceManager là nguồn trạng thái game armed/active; mỗi bridge '
              'có một token nội bộ, không gửi qua mạng. Kết nối vật lý, quyền game và quyền thực thi tuyến là ba trách '
              'nhiệm riêng. Một cycle được xác nhận cục bộ, task/revision/snapshot hợp lệ và có authority độc lập mới '
              'được thực thi. Kết thúc match thông thường yêu cầu DISARM và chờ ACK; cancel/mất WS thu hồi quyền cấp '
              'task mới nhưng không nhả reservation khi cycle còn đang thực thi. Không coi ACK là robot dừng an toàn, '
              'không tự ngắt gripper, retry hoặc Home. Guard gripper.uncertain/blocks_arm, stationary, TCP, '
              'confirmed/publishing và authority vẫn giữ. Đọc trạng thái vẫn được phép theo khóa hiện có. Camera lock '
              'tách riêng tại T08; B02 (chặn arm độc lập khi kết nối gripper thật) chưa thay, cần đánh giá tại '
              'T06/T07/T09. In-process only; không kiểm soát process ngoài hoặc Pendant. Chưa có recovery latch tổng '
              'quát xuyên process, không tuyên bố trạng thái vật lý an toàn chỉ vì software reservation đã nhả. D12 '
              'vẫn ưu tiên chu trình gắp–đặt độc lập.',
 'ROADMAP.md': '## T03.04 — Phạm vi đóng C03\n'
               'T03.04 trên nền `44db6325ba346a685d3f7ea495364de27bb3c3e2`: `resource_manager.py` thêm GameState '
               'immutable và token local; game admission under work_lock, revoke/finish dùng khóa trạng thái ngắn. '
               '`supervised_game.py` đọc armed/active từ manager, bỏ stale socket, cleanup pending khi mất gửi, giữ '
               'active khi hủy, đảm bảo cleanup khi reset_vision lỗi. `app.py` truyền cùng manager cho '
               'GripperSession/HardwareCycle/Bridge. `hardware_cycle.py` kiểm tra quyền trước preflight và mỗi phase, '
               'chuyển token nội bộ xuống `gripper_session.py`; connect/disconnect/move thủ công từ chối khi game '
               'reserved. Không đổi route, driver, cấu hình/hiệu chuẩn, HF01 strict load hoặc điều kiện motion. '
               '`server/game_manager.js` kết thúc ván hardware thông thường dùng DISARM handshake, giữ FINISHED khi '
               'ACK/readiness/ARM đến muộn; không gửi motion. Chưa hoàn tất G04, R04/R05/B02/B05; camera vẫn '
               'work_lock, chưa nghiệm thu phần cứng hoặc tích hợp full server/UI.\n'
               'E17: người dùng gửi log HF01 `preview_ready` E4→E5→Home, 7 chặng, historical_geometry_preview_only, '
               'không có motion/gripper command. HF01 đạt chức năng xem trước với dữ liệu hiện tại; không nghiệm thu '
               'T03.03 toàn bộ, G03/T04 hoặc T12. R16 giải quyết trong phạm vi preview; strict profile và route '
               'authority vẫn là blocker thật.\n'
               'E18: 53/53 Python T03 cô lập (35 cũ + 18 mới), 8/8 Node trên 3 method '
               'finishGame/disarmHardware/handleRobotDisarmed trích từ GitHub. 4 module Python đầy đủ khớp blob nền, '
               'sửa bằng anchor; 6 callback app trích nguồn HEAD chạy test cũ. Test không gọi thiết bị; phụ thuộc được '
               'stub/fake, Node không chạy server thật. Terminal GitHub DNS không clone được, connector đọc được; chưa '
               'full regression, full JS/UI/app integration, Windows hoặc robot. Workbook T02 STALE. Không tự '
               'commit/push.',
 'PROJECT_STATE.md': '## T03.04 — candidate\n'
                     'T03.04 trên nền `44db6325ba346a685d3f7ea495364de27bb3c3e2`: `resource_manager.py` thêm GameState '
                     'immutable và token local; game admission under work_lock, revoke/finish dùng khóa trạng thái '
                     'ngắn. `supervised_game.py` đọc armed/active từ manager, bỏ stale socket, cleanup pending khi mất '
                     'gửi, giữ active khi hủy, đảm bảo cleanup khi reset_vision lỗi. `app.py` truyền cùng manager cho '
                     'GripperSession/HardwareCycle/Bridge. `hardware_cycle.py` kiểm tra quyền trước preflight và mỗi '
                     'phase, chuyển token nội bộ xuống `gripper_session.py`; connect/disconnect/move thủ công từ chối '
                     'khi game reserved. Không đổi route, driver, cấu hình/hiệu chuẩn, HF01 strict load hoặc điều kiện '
                     'motion. `server/game_manager.js` kết thúc ván hardware thông thường dùng DISARM handshake, giữ '
                     'FINISHED khi ACK/readiness/ARM đến muộn; không gửi motion. Chưa hoàn tất G04, R04/R05/B02/B05; '
                     'camera vẫn work_lock, chưa nghiệm thu phần cứng hoặc tích hợp full server/UI.\n'
                     '\n'
                     'E17: người dùng gửi log HF01 `preview_ready` E4→E5→Home, 7 chặng, '
                     'historical_geometry_preview_only, không có motion/gripper command. HF01 đạt chức năng xem trước '
                     'với dữ liệu hiện tại; không nghiệm thu T03.03 toàn bộ, G03/T04 hoặc T12. R16 giải quyết trong '
                     'phạm vi preview; strict profile và route authority vẫn là blocker thật.\n'
                     'E18: 53/53 Python T03 cô lập (35 cũ + 18 mới), 8/8 Node trên 3 method '
                     'finishGame/disarmHardware/handleRobotDisarmed trích từ GitHub. 4 module Python đầy đủ khớp blob '
                     'nền, sửa bằng anchor; 6 callback app trích nguồn HEAD chạy test cũ. Test không gọi thiết bị; phụ '
                     'thuộc được stub/fake, Node không chạy server thật. Terminal GitHub DNS không clone được, '
                     'connector đọc được; chưa full regression, full JS/UI/app integration, Windows hoặc robot. '
                     'Workbook T02 STALE. Không tự commit/push.\n'
                     '\n'
                     '## D13 — Quyền điều phối theo phiên game (T03.04)\n'
                     'Game Server chỉ quản lý luật/lượt/match và yêu cầu gắp–đặt, không sở hữu driver RTDE/Modbus hoặc '
                     'route authority. Match hardware xin quyền độc quyền cặp UR3e + SUSGRIP qua ARM/ACK hiện có; '
                     'match simulation không xin quyền thiết bị thật. Python ResourceManager là nguồn trạng thái game '
                     'armed/active; mỗi bridge có một token nội bộ, không gửi qua mạng. Kết nối vật lý, quyền game và '
                     'quyền thực thi tuyến là ba trách nhiệm riêng. Một cycle được xác nhận cục bộ, '
                     'task/revision/snapshot hợp lệ và có authority độc lập mới được thực thi. Kết thúc match thông '
                     'thường yêu cầu DISARM và chờ ACK; cancel/mất WS thu hồi quyền cấp task mới nhưng không nhả '
                     'reservation khi cycle còn đang thực thi. Không coi ACK là robot dừng an toàn, không tự ngắt '
                     'gripper, retry hoặc Home. Guard gripper.uncertain/blocks_arm, stationary, TCP, '
                     'confirmed/publishing và authority vẫn giữ. Đọc trạng thái vẫn được phép theo khóa hiện có. '
                     'Camera lock tách riêng tại T08; B02 (chặn arm độc lập khi kết nối gripper thật) chưa thay, cần '
                     'đánh giá tại T06/T07/T09. In-process only; không kiểm soát process ngoài hoặc Pendant. Chưa có '
                     'recovery latch tổng quát xuyên process, không tuyên bố trạng thái vật lý an toàn chỉ vì software '
                     'reservation đã nhả. D12 vẫn ưu tiên chu trình gắp–đặt độc lập.',
 'ARCHITECTURE.md': '## T03.04 — C02/C03/C10/C11\n'
                    'T03.04 trên nền `44db6325ba346a685d3f7ea495364de27bb3c3e2`: `resource_manager.py` thêm GameState '
                    'immutable và token local; game admission under work_lock, revoke/finish dùng khóa trạng thái '
                    'ngắn. `supervised_game.py` đọc armed/active từ manager, bỏ stale socket, cleanup pending khi mất '
                    'gửi, giữ active khi hủy, đảm bảo cleanup khi reset_vision lỗi. `app.py` truyền cùng manager cho '
                    'GripperSession/HardwareCycle/Bridge. `hardware_cycle.py` kiểm tra quyền trước preflight và mỗi '
                    'phase, chuyển token nội bộ xuống `gripper_session.py`; connect/disconnect/move thủ công từ chối '
                    'khi game reserved. Không đổi route, driver, cấu hình/hiệu chuẩn, HF01 strict load hoặc điều kiện '
                    'motion. `server/game_manager.js` kết thúc ván hardware thông thường dùng DISARM handshake, giữ '
                    'FINISHED khi ACK/readiness/ARM đến muộn; không gửi motion. Chưa hoàn tất G04, R04/R05/B02/B05; '
                    'camera vẫn work_lock, chưa nghiệm thu phần cứng hoặc tích hợp full server/UI.\n'
                    '\n'
                    '## D13 — Quyền điều phối theo phiên game (T03.04)\n'
                    'Game Server chỉ quản lý luật/lượt/match và yêu cầu gắp–đặt, không sở hữu driver RTDE/Modbus hoặc '
                    'route authority. Match hardware xin quyền độc quyền cặp UR3e + SUSGRIP qua ARM/ACK hiện có; match '
                    'simulation không xin quyền thiết bị thật. Python ResourceManager là nguồn trạng thái game '
                    'armed/active; mỗi bridge có một token nội bộ, không gửi qua mạng. Kết nối vật lý, quyền game và '
                    'quyền thực thi tuyến là ba trách nhiệm riêng. Một cycle được xác nhận cục bộ, '
                    'task/revision/snapshot hợp lệ và có authority độc lập mới được thực thi. Kết thúc match thông '
                    'thường yêu cầu DISARM và chờ ACK; cancel/mất WS thu hồi quyền cấp task mới nhưng không nhả '
                    'reservation khi cycle còn đang thực thi. Không coi ACK là robot dừng an toàn, không tự ngắt '
                    'gripper, retry hoặc Home. Guard gripper.uncertain/blocks_arm, stationary, TCP, '
                    'confirmed/publishing và authority vẫn giữ. Đọc trạng thái vẫn được phép theo khóa hiện có. Camera '
                    'lock tách riêng tại T08; B02 (chặn arm độc lập khi kết nối gripper thật) chưa thay, cần đánh giá '
                    'tại T06/T07/T09. In-process only; không kiểm soát process ngoài hoặc Pendant. Chưa có recovery '
                    'latch tổng quát xuyên process, không tuyên bố trạng thái vật lý an toàn chỉ vì software '
                    'reservation đã nhả. D12 vẫn ưu tiên chu trình gắp–đặt độc lập.',
 'SYSTEM_DESCRIPTION.md': '## 15. Delta T03.04 (candidate)\n'
                          'T03.04 trên nền `44db6325ba346a685d3f7ea495364de27bb3c3e2`: `resource_manager.py` thêm '
                          'GameState immutable và token local; game admission under work_lock, revoke/finish dùng khóa '
                          'trạng thái ngắn. `supervised_game.py` đọc armed/active từ manager, bỏ stale socket, cleanup '
                          'pending khi mất gửi, giữ active khi hủy, đảm bảo cleanup khi reset_vision lỗi. `app.py` '
                          'truyền cùng manager cho GripperSession/HardwareCycle/Bridge. `hardware_cycle.py` kiểm tra '
                          'quyền trước preflight và mỗi phase, chuyển token nội bộ xuống `gripper_session.py`; '
                          'connect/disconnect/move thủ công từ chối khi game reserved. Không đổi route, driver, cấu '
                          'hình/hiệu chuẩn, HF01 strict load hoặc điều kiện motion. `server/game_manager.js` kết thúc '
                          'ván hardware thông thường dùng DISARM handshake, giữ FINISHED khi ACK/readiness/ARM đến '
                          'muộn; không gửi motion. Chưa hoàn tất G04, R04/R05/B02/B05; camera vẫn work_lock, chưa '
                          'nghiệm thu phần cứng hoặc tích hợp full server/UI.\n'
                          '\n'
                          '## D13 — Quyền điều phối theo phiên game (T03.04)\n'
                          'Game Server chỉ quản lý luật/lượt/match và yêu cầu gắp–đặt, không sở hữu driver RTDE/Modbus '
                          'hoặc route authority. Match hardware xin quyền độc quyền cặp UR3e + SUSGRIP qua ARM/ACK '
                          'hiện có; match simulation không xin quyền thiết bị thật. Python ResourceManager là nguồn '
                          'trạng thái game armed/active; mỗi bridge có một token nội bộ, không gửi qua mạng. Kết nối '
                          'vật lý, quyền game và quyền thực thi tuyến là ba trách nhiệm riêng. Một cycle được xác nhận '
                          'cục bộ, task/revision/snapshot hợp lệ và có authority độc lập mới được thực thi. Kết thúc '
                          'match thông thường yêu cầu DISARM và chờ ACK; cancel/mất WS thu hồi quyền cấp task mới '
                          'nhưng không nhả reservation khi cycle còn đang thực thi. Không coi ACK là robot dừng an '
                          'toàn, không tự ngắt gripper, retry hoặc Home. Guard gripper.uncertain/blocks_arm, '
                          'stationary, TCP, confirmed/publishing và authority vẫn giữ. Đọc trạng thái vẫn được phép '
                          'theo khóa hiện có. Camera lock tách riêng tại T08; B02 (chặn arm độc lập khi kết nối '
                          'gripper thật) chưa thay, cần đánh giá tại T06/T07/T09. In-process only; không kiểm soát '
                          'process ngoài hoặc Pendant. Chưa có recovery latch tổng quát xuyên process, không tuyên bố '
                          'trạng thái vật lý an toàn chỉ vì software reservation đã nhả. D12 vẫn ưu tiên chu trình '
                          'gắp–đặt độc lập.\n'
                          '\n'
                          'Luồng: server ARM -> bridge blockers + work_lock -> ResourceManager.arm_game -> '
                          'ROBOT_ARMED; local xác nhận task -> begin_game_cycle -> HardwareCycle -> driver/gripper; '
                          'FINISHED -> DISARM -> revoke_game (active vẫn giữ nếu đang chạy) -> ACK khi không còn lời '
                          'gọi cycle. Manual cycle dùng game_owner=None và không được vào nếu reserved; read-only '
                          'status vẫn đọc theo khóa hiện tại. Không thay đổi setup/startup, hình học, dữ liệu đo, '
                          'calibration identity hoặc WebSocket schema.\n'
                          '\n'
                          'E17: người dùng gửi log HF01 `preview_ready` E4→E5→Home, 7 chặng, '
                          'historical_geometry_preview_only, không có motion/gripper command. HF01 đạt chức năng xem '
                          'trước với dữ liệu hiện tại; không nghiệm thu T03.03 toàn bộ, G03/T04 hoặc T12. R16 giải '
                          'quyết trong phạm vi preview; strict profile và route authority vẫn là blocker thật.\n'
                          'E18: 53/53 Python T03 cô lập (35 cũ + 18 mới), 8/8 Node trên 3 method '
                          'finishGame/disarmHardware/handleRobotDisarmed trích từ GitHub. 4 module Python đầy đủ khớp '
                          'blob nền, sửa bằng anchor; 6 callback app trích nguồn HEAD chạy test cũ. Test không gọi '
                          'thiết bị; phụ thuộc được stub/fake, Node không chạy server thật. Terminal GitHub DNS không '
                          'clone được, connector đọc được; chưa full regression, full JS/UI/app integration, Windows '
                          'hoặc robot. Workbook T02 STALE. Không tự commit/push.',
 'docs/tracking/decisions.md': '## D13 — Quyền điều phối theo phiên game (T03.04)\n'
                               'Game Server chỉ quản lý luật/lượt/match và yêu cầu gắp–đặt, không sở hữu driver '
                               'RTDE/Modbus hoặc route authority. Match hardware xin quyền độc quyền cặp UR3e + '
                               'SUSGRIP qua ARM/ACK hiện có; match simulation không xin quyền thiết bị thật. Python '
                               'ResourceManager là nguồn trạng thái game armed/active; mỗi bridge có một token nội bộ, '
                               'không gửi qua mạng. Kết nối vật lý, quyền game và quyền thực thi tuyến là ba trách '
                               'nhiệm riêng. Một cycle được xác nhận cục bộ, task/revision/snapshot hợp lệ và có '
                               'authority độc lập mới được thực thi. Kết thúc match thông thường yêu cầu DISARM và chờ '
                               'ACK; cancel/mất WS thu hồi quyền cấp task mới nhưng không nhả reservation khi cycle '
                               'còn đang thực thi. Không coi ACK là robot dừng an toàn, không tự ngắt gripper, retry '
                               'hoặc Home. Guard gripper.uncertain/blocks_arm, stationary, TCP, confirmed/publishing '
                               'và authority vẫn giữ. Đọc trạng thái vẫn được phép theo khóa hiện có. Camera lock tách '
                               'riêng tại T08; B02 (chặn arm độc lập khi kết nối gripper thật) chưa thay, cần đánh giá '
                               'tại T06/T07/T09. In-process only; không kiểm soát process ngoài hoặc Pendant. Chưa có '
                               'recovery latch tổng quát xuyên process, không tuyên bố trạng thái vật lý an toàn chỉ '
                               'vì software reservation đã nhả. D12 vẫn ưu tiên chu trình gắp–đặt độc lập.',
 'docs/tracking/D10_motion_gate_policy.md': '## T03.04\n'
                                            'D13: quyền sở hữu game/active là bất biến phần mềm, không phải yêu cầu '
                                            'firmware hay interlock. Giữ xác nhận vật lý, blocks_arm, uncertain, '
                                            'stationary, publishing và authority; không thay ngưỡng. Không thêm cờ UI. '
                                            'B02 chưa giải quyết, T08 camera lock còn mở.',
 'docs/tracking/development_assets.md': '## Candidate T03.04\n'
                                        '- `T03_04_Development_Assets_review.zip`, SHA-256 '
                                        '`66e42727967bb968f399bb50fc16f3400ff57c626e6a2c719ffa434866bc0918`; giữ 51 '
                                        'file trong manifest HF01, bổ sung hai test file (Python + JS) và cập nhật '
                                        'README. E18 53 Python + 8 JS cô lập; không full suite. Không đưa test vào '
                                        'production.',
 'docs/tracking/issues.md': '## HF01 và T03.04\n'
                            'R16: đạt preview E17; không tự migrate strict profile. R17 (P0, candidate): game '
                            'reservation phân tán ở bridge, stale WS/pending, kết thúc match chưa tự yêu cầu DISARM. '
                            'T03.04 chuyển reservation về ResourceManager và dùng handshake có sẵn; E18 mock. '
                            'R04/R05/R01 còn mở.',
 'docs/tracking/acceptance.md': 'G03/HF01: E17 preview đạt, chưa nghiệm thu G03/T04. G04/T03.04: E18 kiểm quyền '
                                'game/manual qua manager, cancel khi active, stale socket và match end ACK. Chưa full '
                                'integration/cross-process/camera độc lập; T12 chặn.',
 'docs/tracking/journal.md': '## E17/E18 — HF01 và T03.04\n'
                             'E17: người dùng gửi log HF01 `preview_ready` E4→E5→Home, 7 chặng, '
                             'historical_geometry_preview_only, không có motion/gripper command. HF01 đạt chức năng '
                             'xem trước với dữ liệu hiện tại; không nghiệm thu T03.03 toàn bộ, G03/T04 hoặc T12. R16 '
                             'giải quyết trong phạm vi preview; strict profile và route authority vẫn là blocker '
                             'thật.\n'
                             'E18: 53/53 Python T03 cô lập (35 cũ + 18 mới), 8/8 Node trên 3 method '
                             'finishGame/disarmHardware/handleRobotDisarmed trích từ GitHub. 4 module Python đầy đủ '
                             'khớp blob nền, sửa bằng anchor; 6 callback app trích nguồn HEAD chạy test cũ. Test không '
                             'gọi thiết bị; phụ thuộc được stub/fake, Node không chạy server thật. Terminal GitHub DNS '
                             'không clone được, connector đọc được; chưa full regression, full JS/UI/app integration, '
                             'Windows hoặc robot. Workbook T02 STALE. Không tự commit/push.\n'
                             'Xem history/T03_04/.',
 'docs/tracking/README.md': 'T03.04: dùng update.bat/_update duy nhất; HF01 preview đã được báo đạt, T03.04 chờ nghiệm '
                            'thu. Workbook T02 STALE. Test Python và Node ở ZIP riêng, không chạy startup.',
 'CHANGELOG.md': '## 2026-12-05 — T03.04 review\n'
                 'T03.04 trên nền `44db6325ba346a685d3f7ea495364de27bb3c3e2`: `resource_manager.py` thêm GameState '
                 'immutable và token local; game admission under work_lock, revoke/finish dùng khóa trạng thái ngắn. '
                 '`supervised_game.py` đọc armed/active từ manager, bỏ stale socket, cleanup pending khi mất gửi, giữ '
                 'active khi hủy, đảm bảo cleanup khi reset_vision lỗi. `app.py` truyền cùng manager cho '
                 'GripperSession/HardwareCycle/Bridge. `hardware_cycle.py` kiểm tra quyền trước preflight và mỗi '
                 'phase, chuyển token nội bộ xuống `gripper_session.py`; connect/disconnect/move thủ công từ chối khi '
                 'game reserved. Không đổi route, driver, cấu hình/hiệu chuẩn, HF01 strict load hoặc điều kiện motion. '
                 '`server/game_manager.js` kết thúc ván hardware thông thường dùng DISARM handshake, giữ FINISHED khi '
                 'ACK/readiness/ARM đến muộn; không gửi motion. Chưa hoàn tất G04, R04/R05/B02/B05; camera vẫn '
                 'work_lock, chưa nghiệm thu phần cứng hoặc tích hợp full server/UI.\n'
                 '\n'
                 'E17: người dùng gửi log HF01 `preview_ready` E4→E5→Home, 7 chặng, historical_geometry_preview_only, '
                 'không có motion/gripper command. HF01 đạt chức năng xem trước với dữ liệu hiện tại; không nghiệm thu '
                 'T03.03 toàn bộ, G03/T04 hoặc T12. R16 giải quyết trong phạm vi preview; strict profile và route '
                 'authority vẫn là blocker thật.\n'
                 'E18: 53/53 Python T03 cô lập (35 cũ + 18 mới), 8/8 Node trên 3 method '
                 'finishGame/disarmHardware/handleRobotDisarmed trích từ GitHub. 4 module Python đầy đủ khớp blob nền, '
                 'sửa bằng anchor; 6 callback app trích nguồn HEAD chạy test cũ. Test không gọi thiết bị; phụ thuộc '
                 'được stub/fake, Node không chạy server thật. Terminal GitHub DNS không clone được, connector đọc '
                 'được; chưa full regression, full JS/UI/app integration, Windows hoặc robot. Workbook T02 STALE. '
                 'Không tự commit/push.'}

def once(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError('Expected unique source anchor: ' + old[:100])
    return text.replace(old, new, 1)


def blob_sha(data):
    return hashlib.sha1(('blob %d\0' % len(data)).encode() + data).hexdigest()


def checked(root, path, expected):
    target = safe_path(root, path)
    if not target.is_file():
        raise RuntimeError('Missing baseline file: ' + path)
    raw = target.read_bytes()
    data = raw if blob_sha(raw) == expected else raw.replace(b'\r\n', b'\n')
    if blob_sha(data) != expected:
        raise RuntimeError('Local file differs from verified GitHub baseline: ' + path)
    return data


def plan(root):
    if (root / '.git').exists():
        def git(*args):
            return subprocess.check_output(['git', '-C', str(root), *args]).decode().strip()
        if Path(git('rev-parse', '--show-toplevel')).resolve() != root:
            raise RuntimeError('Not the repository root')
        print('Local HEAD: ' + git('rev-parse', 'HEAD'))
    print('Expected GitHub base: ' + BASE + '; verifying affected and integration blobs, not the whole tree.')
    for path, expected in CHECK_ONLY_BLOBS.items():
        checked(root, path, expected)
    planned = {}
    for path, expected in EXPECTED_BLOBS.items():
        original = checked(root, path, expected)
        s = original.decode('utf-8')
        for old,new in EDITS.get(path, []):
            s = once(s,old,new)
        if path in APPENDS:
            s = s.rstrip() + '\n\n' + APPENDS[path].strip() + '\n'
        data = s.encode('utf-8')
        if path.endswith('.py'):
            ast.parse(s, filename=path)
        planned[path] = data
    for rel, source in [('docs/tracking/history/T03_04/README.md','report.md'),
                        ('docs/tracking/history/T03_04/test_result.log','test_result.log')]:
        if safe_path(root,rel).exists():
            raise RuntimeError('New path already exists: ' + rel)
        data = (HERE / source).read_bytes()
        if rel.endswith('.py'):
            ast.parse(data.decode('utf-8'), filename=rel)
        planned[rel] = data
    return planned


def safe_path(root, rel):
    p = root / rel
    if not p.resolve().is_relative_to(root.resolve()):
        raise RuntimeError('Path escapes project: ' + rel)
    for q in [p, *p.parents]:
        if q == root:
            break
        if q.is_symlink() or (hasattr(q, 'is_junction') and q.is_junction()):
            raise RuntimeError('Linked path refused: ' + rel)
    return p


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.update-')
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def apply(root, planned, backup):
    backup.mkdir(parents=True, exist_ok=False)
    records = {}
    for rel, data in planned.items():
        target = safe_path(root, rel)
        old = target.read_bytes() if target.exists() else None
        if old is not None:
            if rel not in EXPECTED_BLOBS or (blob_sha(old) != EXPECTED_BLOBS[rel] and blob_sha(old.replace(b'\r\n',b'\n')) != EXPECTED_BLOBS[rel]):
                raise RuntimeError('File changed during preflight: ' + rel)
            atomic_write(backup/'original'/rel, old)
        elif rel in EXPECTED_BLOBS:
            raise RuntimeError('File disappeared during preflight: '+rel)
        records[rel] = {'old': None if old is None else sha(old), 'new': sha(data)}
    manifest = {'root':str(root), 'base':BASE, 'files':records}
    atomic_write(backup/'manifest.json', json.dumps(manifest, indent=2).encode())
    done=[]
    try:
        for rel, data in planned.items():
            target = safe_path(root,rel)
            current = sha(target.read_bytes()) if target.exists() else None
            if current != records[rel]['old']:
                raise RuntimeError('File changed before write: '+rel)
            atomic_write(target,data); done.append(rel)
    except Exception:
        for rel in reversed(done):
            target=safe_path(root,rel)
            if sha(target.read_bytes()) != records[rel]['new']:
                raise RuntimeError('Concurrent edit during recovery; preserve backup: '+str(backup))
            if records[rel]['old'] is None: target.unlink()
            else: atomic_write(target,(backup/'original'/rel).read_bytes())
        raise
    print('UPDATE OK. Backup: '+str(backup))


def rollback(root, backup):
    manifest=json.loads((backup/'manifest.json').read_text(encoding='utf-8'))
    if manifest['root'] != str(root) or manifest['base'] != BASE:
        raise RuntimeError('Backup does not match project/version')
    for rel, rec in manifest['files'].items():
        target=safe_path(root,rel)
        if not target.is_file() or sha(target.read_bytes()) != rec['new']:
            raise RuntimeError('File changed after update; rollback refused: '+rel)
        if rec['old'] is not None and sha((backup/'original'/rel).read_bytes()) != rec['old']:
            raise RuntimeError('Backup damaged: '+rel)
    for rel, rec in reversed(list(manifest['files'].items())):
        target=safe_path(root,rel)
        if rec['old'] is None: target.unlink()
        else: atomic_write(target,(backup/'original'/rel).read_bytes())
    print('ROLLBACK OK. Backup retained: '+str(backup))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--rollback',action='store_true')
    args=parser.parse_args()
    root=HERE.parent.resolve()
    backup=root.parent/(root.name+'__backup_T03_04')
    if args.rollback:
        rollback(root,backup); return
    if backup.exists():
        raise RuntimeError('Backup already exists. Keep it; review or move it before repeating update: '+str(backup))
    planned=plan(root)
    print('CHECK OK. Files to update:')
    for rel in planned: print('  '+rel)
    print('Stop app/server and ensure no device is executing. This updater does not control equipment.')
    if input('Type UPDATE to confirm closed application and apply: ').strip()!='UPDATE':
        print('Cancelled. No files changed.'); return
    apply(root,planned,backup)
    print('No Git commit/push or tests/device commands were executed.')

if __name__=='__main__':
    main()

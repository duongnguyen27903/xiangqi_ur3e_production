"""T10.12: partition vision, telemetry and physical task coordination."""
from pathlib import Path
import hashlib,json,os,subprocess,sys,tempfile
BASE='5e1f5e2bf8c16720374233b8e6e53be07a106df9'
PINS={
 'robot_controller/resource_manager.py':'e66ac3e988e69f552524a1788ba5dc0d725fab3d',
 'robot_controller/gripper_session.py':'8952f658fe232e0d40bead044a482f343e35d790',
 'robot_controller/ur3e_driver.py':'ea2fe2feb648d0f0647b86a3022f6993a4f7d58f',
 'robot_controller/hardware_cycle.py':'cc13c526abd8376398ec4974049465ede9555b6c',
 'robot_controller/supervised_game.py':'20d61b967f93111d46382cf88ed48dfb47ec35ca',
 'robot_controller/system_status.py':'25c618f4a43d862c3357bc18d0b8caec14e7cf47',
 'robot_controller/live_telemetry.py':'a39a9b999d24831bcd3f19b5cce3ec7fb8986195',
 'vision/service.py':'7fedafb2148b2fffab1ba9066a594619fce86e15',
 'app.py':'420905c0b33e5b8ffa37c460f779c27aedb4ec33',
 'AGENTS.md':'0ee72a2036583f8154f2df98e64bd418c0b807da',
 'ROADMAP.md':'1dbc9b13aefbf3d1fad56405e2df55d290157789',
 'PROJECT_STATE.md':'416521a139f608f82061070340e381482c0982e9',
 'ARCHITECTURE.md':'99a6a89849f9d437cf9ce7dce0b5e5756eef9eb5',
 'SYSTEM_DESCRIPTION.md':'a5c23afff7992fc427ab48caf474ddb95aa0f470',
 'CHANGELOG.md':'bef1f19a38869d106fdaa546bf7f7b8a79698694',
 'docs/tracking/decisions.md':'463e1a8d1aa259840de0c78926a8804205f43eae',
 'docs/tracking/D10_motion_gate_policy.md':'73d69a962800f1bb0525f57343e76716cdb660fb',
 'docs/tracking/development_assets.md':'50a0957a37f648e7894e2c17281dffbd59899dcc',
}
READ_PINS={
 'robot_controller/pick_place.py':'78a7fe663d6d5a948edce1cc20ba518361136473',
 'vision/fixed_camera.py':'1f4464e3c927f450794038920f93a18edb201d61',
 'vision/base_registration.py':'ce7c16259637569a9023872c9d7630339d8e1304',
 'robot_controller/cycle_preflight.py':'0953ae6b1b135ec475fbe1c7ea496324477cb181',
 'robot_controller/adaptive_board_test.py':'8b5d8a923232d11b7ea58f4c76d29df94b7eb2e2',
 'robot_controller/adaptive_corner_test.py':'edebf8bdc0a16fe83bc795e4e29b3a3688d4caa6',
 'robot_controller/registration_hover.py':'0cd1678f601efc99b956afde98ee422f5752459c',
 'robot_controller/board_test.py':'ef5b403984bae2a1b29ed4d3adc4b8783046b79e',
 'robot_controller/reachability.py':'58742b992c71bef3a08d5d4b7192090b625c4871',
 'server/game_manager.js':'bae7cff227c379094504d4ffc1d5e310048272f5',
}
HISTORY='docs/tracking/history/T10_12/README.md'
NOTE='## T10.12 — Scoped task, vision and device state (candidate; 06/12/2026)\n- Base main `5e1f5e2bf8c16720374233b8e6e53be07a106df9` (T10.11); last accepted whole ticket T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`. C02/C03/C08/C10/C11, D10/B02/B05/B07, D13. Remove the application-wide `work_lock` runtime contract. ResourceManager is now gripper-state-only; no Game Bridge/HardwareCycle dependency. App composes distinct PhysicalTaskLock and vision_lock. Device command locks and gripper-local serial I/O lock remain. No caller ownership, motion queue, retry, or new configuration.\n- PhysicalTaskLock retains exclusion for physical writes, RTDE control/native queries, task/plan mutations and commissioning mutations; it is not independent concurrent physical motion authority. Reviewed physical transaction retains local serial exclusion; cached gripper state remains available during this transaction. Read-only grip inspection uses local serial I/O only, never the task lock. SystemStatus reads independent providers, exposes partial/busy status, and Game Bridge skips transient readiness publication during physical work or incomplete snapshots. Existing device identity, stationary, cancellation, physical route evidence, fault/stop and confirmation behavior retained. No geometry, TCP, Home, speed, config, teaching data or hardware protocol change.\n- Raw acquisition and diagnostic inference use vision-data exclusion, not the physical task lock. Only idle observations newer than the last physical-task release may update registered observations or enqueue board evidence. Short observation-state guard protects commits; YOLO runs outside that guard. A task beginning/ending during inference invalidates that frame; first idle frame of a new epoch resets previous consensus. Calibration mutation uses task then vision lock. Manual-cycle snapshots retain explicit task and vision synchronization. No new motion permission or independent simultaneous device writes; R01/T12 remain open; reviewed manual route evidence still required; game run remains blocked. Excel STALE.\n- 51/51 focused offline tests pass: 22 feedback/coordination regressions, 8 partition/I/O/status, 5 task/observation epoch, 9 camera helper/consensus, 1 Game Bridge readiness, 6 updater. Five full modules checked against exact HEAD blobs and compiled/imported using injected adapters. App and hardware_cycle anchors checked against current GitHub; full compile is enforced at local preflight before writing, not a full app execution. All reviewed tracked runtime Python/JS callers searched; preflight refuses remaining runtime work_lock references. No full matching Development Assets, Windows, full Gradio/ONNX/YOLO runtime or real hardware acceptance. Direct Git clone DNS failed; current source verified via GitHub connector. No auto commit/push or stability claim.'


def rep(s,old,new,n=1):
    if s.count(old)!=n: raise ValueError('Unexpected anchor count '+str(s.count(old))+': '+repr(old[:120]))
    return s.replace(old,new)


def section(s,start,end,new):
    if s.count(start)!=1: raise ValueError('Missing or duplicate section '+start)
    a=s.index(start); b=s.index(end,a+len(start)); return s[:a]+new+s[b:]


def unindent_body(s,start,end,wrapper):
    a=s.index(start); b=s.index(end,a+len(start)); block=s[a:b]
    x=block.index(wrapper); prefix=block[:x]; body=block[x+len(wrapper):]
    if any(line.strip() and not line.startswith('            ') for line in body.splitlines()):
        raise ValueError('Unexpected nested body: '+start)
    return s[:a]+prefix+''.join(line[4:] if line.startswith('    ') else line for line in body.splitlines(keepends=True))+s[b:]

TASK_LOCK='''class PhysicalTaskLock:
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


'''

SYSTEM_STATUS='''"""Read-only independent providers; not a motion permit or a shared I/O lock."""


class SystemStatus:
    def __init__(self, arm_status, gripper_status, admission_status):
        self.arm_status = arm_status
        self.gripper_status = gripper_status
        self.admission_status = admission_status

    def collect(self):
        try:
            arm = self.arm_status()
        except Exception as exc:
            arm = {'connected': False, 'ready': False, 'error': str(exc)}
        try:
            grip = self.gripper_status()
        except Exception as exc:
            grip = {'connected': False, 'ready': False, 'error': str(exc)}
        try:
            admission = self.admission_status()
        except Exception as exc:
            admission = {'reasons': ['Application admission: '+str(exc)]}
        reasons = list(admission['reasons'])
        if not arm['ready']:
            reasons.append('UR3e: '+arm.get('error', arm.get('note', 'Chưa sẵn sàng.')))
        if not grip['ready']:
            reasons.append(grip.get('error', grip.get('note', 'SUSGRIP chưa sẵn sàng.')))
        busy = bool(arm.get('busy') or grip.get('busy') or admission.get('busy'))
        if busy:
            reasons.append('Đang có tác vụ hoặc dữ liệu trạng thái đang được cập nhật.')
        reasons = list(dict.fromkeys(reasons))
        ready = bool(not busy and not reasons and arm['ready'] and grip['ready'])
        return {'ready': ready, 'connected': arm['connected'], 'robot_ip': arm.get('robot_ip'),
                'busy': busy, 'reasons': reasons, 'status': {'arm': arm, 'gripper': grip, 'admission': admission},
                'capabilities': {'rtde_motion_control': arm['ready'],
                                 'gripper_control': grip['ready'], 'pick_place': ready}}
'''

COMMIT_FRAME='''def commit_game_frame(frame, board, received_ms, received_monotonic, enabled):
    """Only idle, fresh observations may affect game consensus or publication.

    Native inference runs outside the task-state guard. If a physical task begins
    during YOLO, discard the result even if that task has already ended.
    Called with vision_lock held.
    """
    global last_consensus_epoch
    with task_lock.observation(received_monotonic) as epoch:
        if epoch is None:
            return False
        if last_consensus_epoch != epoch:
            reset_game_vision()
            last_consensus_epoch = epoch
        if not enabled or not 0 <= int(time.time()*1000)-received_ms <= 5000:
            reset_game_vision()
            return False
        strict = full_consensus.observe(board, received_ms)
        stable_result = stabilizer.observe(board)
        verify_due = strict and received_ms-full_consensus.last_sent >= 2000
        if not verify_due:
            if stable_result is not None and not strict:
                publisher.publish({"type":"BOARD_SNAPSHOT","source":"ivcam","sequence":received_ms,"timestamp":received_ms,"stable":True,"hardwareVerified":False,"knownCells":stable_result["known_cells"],"confidence":stable_result["confidence"],"board":stable_result["board"]})
            return True
    ok,note = verify_yolo_board(frame,board)
    with task_lock.observation(received_monotonic) as epoch:
        if epoch is None:
            return False
        if not 0 <= int(time.time()*1000)-received_ms <= 5000:
            reset_game_vision()
            return False
        full_consensus.last_sent = received_ms
        full_consensus.yolo_note = note
        full_consensus.yolo_timestamp = received_ms if ok else 0
        publisher.publish({"type":"BOARD_SNAPSHOT","source":"ivcam","sequence":received_ms,"timestamp":received_ms,"stable":True,"hardwareVerified":True,"yoloVerified":bool(ok),"knownCells":90,"board":board})
        return True


'''

DETECT_FRAME='''def detect_frame(frame, publish_game=False):
    observation = vision_service.observe(frame)
    # Raw acquisition and diagnostic inference are independent of physical tasks.
    if not vision_lock.acquire(blocking=False):
        return frame, None, [], "<p>Ảnh trực tiếp; bộ nhận dạng đang bận.</p>", vision_service.status(), publisher.status_text()
    try:
        received_ms = observation.received_ms if observation is not None else int(time.time()*1000)
        stamp = observation.received_monotonic if observation is not None else time.monotonic()
        if time.monotonic()-stamp > 2:
            with task_lock.observation(stamp) as epoch:
                if epoch is not None: reset_game_vision()
            return frame, None, [], "<p>Ảnh cũ; bỏ qua.</p>", vision_service.status(), publisher.status_text()
        return _detect_frame(frame, publish_game, received_ms, received_monotonic=stamp)
    finally:
        vision_lock.release()


'''


def transform(rel,s):
    if rel=='robot_controller/resource_manager.py':
        s=rep(s,'"""Shared I/O lock and SUSGRIP command acknowledgement, not game ownership."""','"""Device state and scoped physical-task exclusion; no application-wide lock."""\nimport time')
        s=rep(s,'@dataclass(frozen=True)\nclass GripperState:',TASK_LOCK+'@dataclass(frozen=True)\nclass GripperState:')
        s=rep(s,'''    """One shared I/O lock and one gripper connection record; no game state."""
    def __init__(self, *, work_lock=None):
        self.work_lock = RLock() if work_lock is None else work_lock''','''    """One gripper connection/acknowledgement record; no shared device lock."""
    def __init__(self):''')
    elif rel=='robot_controller/ur3e_driver.py':
        s=rep(s,'from threading import Lock, RLock','from threading import Lock')
        s=rep(s,'from robot_controller.resource_manager import try_work','from robot_controller.resource_manager import PhysicalTaskLock, try_work')
        s=s.replace('work_lock','task_lock')
        s=rep(s,'self.task_lock = RLock() if task_lock is None else task_lock','self.task_lock = PhysicalTaskLock() if task_lock is None else task_lock')
    elif rel=='robot_controller/gripper_session.py':
        s=rep(s,'from threading import Event, Lock, Thread','from threading import Event, Lock, RLock, Thread')
        s=rep(s,'from robot_controller.resource_manager import ResourceManager, try_work','from robot_controller.resource_manager import ResourceManager, PhysicalTaskLock, try_work')
        s=rep(s,'*, resources=None):','*, resources=None, task_lock=None):')
        s=rep(s,'self.lock = self.resources.work_lock','self.task_lock = PhysicalTaskLock() if task_lock is None else task_lock\n        self.lock = RLock()  # local serial I/O and connection state')
        s=rep(s,"with try_work(self.lock), try_work(self._operation_lock, 'BUSY: SUSGRIP operation already running'):","with try_work(self.task_lock), try_work(self._operation_lock, 'BUSY: SUSGRIP operation already running'), try_work(self.lock, 'BUSY: SUSGRIP serial I/O'):")
        s=rep(s,'    def inspect(self):\n        with self.lock:',"    def inspect(self):\n        with try_work(self.lock, 'BUSY: SUSGRIP serial I/O'):")
        s=rep(s,'        if not self.lock.acquire(blocking=False):\n            return\n        try:\n            if self._auto_stop.is_set():', '''        if not self.task_lock.acquire(blocking=False):
            return
        if not self.lock.acquire(blocking=False):
            self.task_lock.release()
            return
        try:
            if self._auto_stop.is_set():''')
        s=rep(s,'        finally:\n            self.lock.release()\n\n    def _auto_connect_loop','        finally:\n            self.lock.release()\n            self.task_lock.release()\n\n    def _auto_connect_loop')
        s=unindent_body(s,'    def session_status(self):','    def connection_status(self):','        with self.lock:\n')
        # Status metadata is a best-effort snapshot, never an authorization. Avoid
        # holding the serial lock to display cache during an accepted cycle.
        a=s.index('    def session_status(self):'); b=s.index('    def connection_status(self):',a)
        block=s[a:b]
        block=rep(block, '        state = self.resources.gripper_state()\n', '        state = self.resources.gripper_state()\n        startup_error = self.startup_error\n        initialized = self.driver is not None\n')
        block=rep(block, "'driver_initialized': self.driver is not None", "'driver_initialized': initialized")
        block=rep(block, "'startup_error': self.startup_error", "'startup_error': startup_error")
        block=rep(block, "if not config or config[0] != 'hardware' or self.driver is None:", "if not config or config[0] != 'hardware' or not initialized:")
        block=rep(block, "('SUSGRIP: '+self.startup_error if self.startup_error else", "('SUSGRIP: '+startup_error if startup_error else")
        block=block.replace('not self.startup_error:', 'not startup_error:')
        s=s[:a]+block+s[b:]
        s=rep(s,"        with self.lock:\n            session = self.session_status()\n            result = {'connected': False, 'ready': False, 'session': session}",'''        if not self.lock.acquire(blocking=False):
            return {'connected': False, 'ready': False, 'busy': True,
                    'session': self.session_status(), 'connection_verified': False,
                    'note': 'SUSGRIP: đang bận I/O; chưa có xác nhận kết nối mới.'}
        try:
            session = self.session_status()
            result = {'connected': False, 'ready': False, 'session': session, 'busy': session['busy']}''')
        s=rep(s,"result['ready'] = bool(not session['uncertain'] and not session['command_pending']", "result['ready'] = bool(not session['busy'] and not session['uncertain'] and not session['command_pending']")
        s=rep(s,'            return result\n\n    def move(', '            return result\n        finally:\n            self.lock.release()\n\n    def move(')
        s=rep(s,'        self._auto_stop.set()\n        with self.lock:\n            if self.driver is not None:', '        self._auto_stop.set()\n        with self.task_lock, self.lock:\n            if self.driver is not None:')
    elif rel=='robot_controller/hardware_cycle.py':
        s=s.replace('work_lock','task_lock')
        s=rep(s,'*, resources=None, snapshot_provider=None):','*, snapshot_provider=None):')
        s=rep(s,'        self.resources = resources\n','')
        s=rep(s,'''        if resources is not None and (resources.task_lock is not task_lock or
                                      pick_place.grip.resources is not resources):
            raise ValueError('HardwareCycle and gripper must share ResourceManager')''','''        if pick_place.driver.task_lock is not task_lock or pick_place.grip.task_lock is not task_lock:
            raise ValueError('Physical task callers must use the same workcell exclusion')''')
        s=unindent_body(s,'    def admission_report(self):','    def discard_prepared(self):','        with self.task_lock:\n')
        s=rep(s,'        with try_work(self.task_lock), self.pp.grip.lock:\n            self._prepared = None', '        with try_work(self.task_lock):\n            self._prepared = None')
        s=rep(s,'# remain excluded by task_lock and the gripper session lock.', '# cannot interleave physical writes; this accepted cycle holds the local serial lock.')
    elif rel=='robot_controller/supervised_game.py':
        s=s.replace('work_lock','task_lock')
        s=rep(s,'from robot_controller.resource_manager import ResourceManager\n','')
        s=rep(s,'*, resources=None, invalidate_manual=None,','*, invalidate_manual=None,')
        s=section(s,"        configured = getattr(cycle, 'resources', None)\n",'        self._armed = False\n','')
        s=rep(s,'        report = self.status_provider()\n        if report is None:', '        if self.cycle.task_lock.active:\n            return\n        report = self.status_provider()\n        if report is None or report.get(\'busy\') or self.cycle.task_lock.active:')
    elif rel=='robot_controller/system_status.py':
        s=SYSTEM_STATUS
    elif rel=='robot_controller/live_telemetry.py':
        s=rep(s, 'independent of RTDE Control and work_lock.', 'independent of RTDE Control and physical task admission.')
    elif rel=='vision/service.py':
        s=rep(s, '''Raw acquisition does not acquire the device work lock. A busy device yields
raw preview only; registered recognition remains serialized with calibration.''', '''Raw acquisition and diagnostic inference do not hold physical-task exclusion.
Only fresh idle observations may update registered game evidence; calibration
remains synchronized at its own data boundary.''')
    elif rel=='app.py':
        s=s.replace('work_lock','task_lock')
        s=rep(s,'from robot_controller.resource_manager import ResourceManager','from robot_controller.resource_manager import PhysicalTaskLock\nfrom contextlib import contextmanager, nullcontext')
        s=rep(s,'device_resources = ResourceManager()\ntask_lock = device_resources.task_lock','task_lock = PhysicalTaskLock()  # only physical tasks and commissioning mutations\nvision_lock = threading.RLock()  # camera/model/registered observations')
        s=section(s,'def reject_busy_command(fn):\n','vision_service = VisionService()', '''@contextmanager
def command_scope():
    if not task_lock.acquire(blocking=False):
        raise gr.Error('BUSY: tác vụ vật lý đang chạy. Lệnh chưa được nhận; gọi lại khi rảnh.')
    try:
        yield
    finally:
        task_lock.release()


def reject_busy_command(fn):
    @wraps(fn)
    def call(*args, **kwargs):
        with command_scope():
            return fn(*args, **kwargs)
    return call

''')
        s=rep(s,'gripper=GripperSession(check_arm_stationary, resources=device_resources)','gripper=GripperSession(check_arm_stationary, task_lock=task_lock)')
        s=rep(s,'PickPlaceService(pick_place,task_lock,resources=device_resources,','PickPlaceService(pick_place,task_lock,')
        s=rep(s,'full_consensus = FullBoardConsensus(STABLE_FRAMES)','full_consensus = FullBoardConsensus(STABLE_FRAMES)\nlast_consensus_epoch = None')
        s=rep(s,'''def reset_game_vision():
    stabilizer.reset()
    full_consensus.reset()
    publisher.clear()''','''def reset_game_vision():
    with vision_lock:
        stabilizer.reset()
        full_consensus.reset()
        publisher.clear()''')
        s=rep(s,'''system_status = SystemStatus(task_lock, robot_driver.connection_status,
                             gripper.connection_status, hardware_cycle.admission_report)''','''def read_admission_status():
    if not vision_lock.acquire(blocking=False):
        return {'reasons':['Camera/hiệu chuẩn đang cập nhật; chưa có kết luận mới.'], 'busy':True}
    try:
        report = hardware_cycle.admission_report()
        report['busy'] = task_lock.active
        return report
    finally:
        vision_lock.release()


system_status = SystemStatus(robot_driver.connection_status,
                             gripper.connection_status, read_admission_status)''')
        s=rep(s,'                                   resources=device_resources, invalidate_manual=invalidate_manual_plans,','                                   invalidate_manual=invalidate_manual_plans,')
        s=section(s,'def detect_frame(frame, publish_game=False):\n','def _detect_frame(',COMMIT_FRAME+DETECT_FRAME)
        s=rep(s,'        fixed.raw=None; fixed.invalidate(); reset_game_vision()','''        fixed.raw=None
        with task_lock.observation(received_monotonic) as epoch:
            if epoch is not None:
                fixed.invalidate(); reset_game_vision()''')
        s=rep(s,'''        try:
            live = fixed.observe(frame, points, raw_scores, received_monotonic=received_monotonic)
            geometry_observed = True
            live_error = None
        except ValueError as exc:
            live = None
            live_error = str(exc)''','''        try:
            with task_lock.observation(received_monotonic) as epoch:
                if epoch is not None:
                    live = fixed.observe(frame, points, raw_scores, received_monotonic=received_monotonic)
                    geometry_observed = True
                    live_error = None
                else:
                    # Diagnostic perspective only; do not alter registered evidence.
                    live = matrix(points, frame.shape)
                    live_error = 'Tác vụ vật lý đang chạy hoặc ảnh thuộc tác vụ trước.'
        except ValueError as exc:
            live = None
            live_error = str(exc)''')
        s=rep(s,'            try:\n                fixed.locked()\n                lock_ok = True','            try:\n                if not geometry_observed:\n                    raise ValueError(live_error or "Chỉ xem trước; chưa có ảnh xác minh mới.")\n                fixed.locked()\n                lock_ok = True')
        s=section(s,'        if publish_game:\n            strict = full_consensus.observe(board, received_ms)\n','        table = [[LABEL_TO_CHINESE', '''        publish_game = commit_game_frame(frame, board, received_ms, received_monotonic, publish_game)
''')
        s=rep(s,'        if not geometry_observed: fixed.invalidate()\n        reset_game_vision()','''        with task_lock.observation(received_monotonic) as epoch:
            if epoch is not None:
                if not geometry_observed: fixed.invalidate()
                reset_game_vision()''')
        # Camera and registration data read paths use only the vision lock.
        import re
        for name in ('raw_snapshot','export_board','inspect_cell','inspect_yolo','show_locked_a0','registration_status','export_reference','reference_move','read_grasp','read_teach_defaults','grid_preview','grid_progress','reach_view'):
            pat=r'(def '+name+r'\([^\n]*\):\n(?:    global yolo\n)?)    with task_lock:'
            s,n=re.subn(pat,r'\1    with vision_lock:',s)
            if n!=1: raise ValueError('Unexpected read path '+name)
        s=rep(s,'        with task_lock: return registration.game_move(state)','        with vision_lock: return registration.game_move(state)')
        s=section(s,'def dashboard_camera_status():\n','def dashboard_tab(','''def dashboard_camera_status():
    if not vision_lock.acquire(blocking=False):
        return vision_service.status()
    try:
        return camera_health(fixed)
    finally:
        vision_lock.release()


''')
        # Mutating calibration/teaching must exclude physical tasks and concurrent vision access.
        for name in ('lock_board','capture_pose','record_board_pixel','record_top','bind_reference','confirm_hover','teach_grasp','reuse_saved_grasp'):
            pat=r'(def '+name+r'\([^\n]*\):\n)    with task_lock:'
            s,n=re.subn(pat,r'\1    with task_lock, vision_lock:',s)
            if n!=1: raise ValueError('Unexpected mutation path '+name)
        s=rep(s,'    """Revalidate latest raw acquisition under cycle lock; no game publish."""\n    with task_lock:', '    """Revalidate latest raw acquisition under task + vision locks; no game publish."""\n    with task_lock, vision_lock:')
        s=rep(s,'# task_lock prevents a concurrent re-lock while inference runs.','# vision_lock prevents a concurrent re-lock while inference runs.')
        s=rep(s,'@reject_busy_command\ndef grip_action(action,*args):\n    with task_lock:','def grip_action(action,*args):\n    with (nullcontext() if action==\'read\' else command_scope()):')
        s=rep(s,'                if gripper.driver is None:\n                    return initial_gripper_status()', '''                if gripper.driver is None:
                    session = gripper.session_status()
                    return session['blocker'] or 'Chưa kết nối', None, '--', {'session':session}''')
    elif rel.endswith('.md'):
        return s.rstrip()+'\n\n'+NOTE+'\n'
    else:
        raise ValueError(rel)
    if 'work_lock' in s: raise ValueError('Residual legacy work_lock in '+rel)
    return s

def git_blob(raw):
    return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()


def verify(raw,expected):
    if expected is None or (git_blob(raw)!=expected and git_blob(raw.replace(b'\r\n',b'\n'))!=expected):
        raise ValueError('Git blob differs: expected '+str(expected)+', actual '+git_blob(raw))


def atomic(path,raw):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(dir=path.parent,prefix='.t1011-')
    try:
        with os.fdopen(fd,'wb') as f: f.write(raw)
        os.replace(name,path)
    finally:
        if os.path.exists(name): os.unlink(name)


def audit_runtime(root, changes):
    """Fail before writing if any tracked Python/JS runtime still references work_lock."""
    import re
    tracked=subprocess.check_output(['git','ls-files','-z'],cwd=root).decode('utf-8',errors='surrogateescape').split('\0')
    for rel in tracked:
        if not rel.endswith(('.py','.js')) or rel.startswith(('docs/','_update/')):
            continue
        raw=changes[rel] if rel in changes else (root/rel).read_bytes()
        if re.search(rb'\bwork_lock\b',raw):
            raise ValueError('Residual legacy runtime reference: '+rel)


def preflight(root):
    head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()
    if head!=BASE: raise ValueError('Wrong HEAD: '+head+'; expected '+BASE)
    dirty=subprocess.check_output(['git','status','--porcelain','--untracked-files=no'],cwd=root,text=True)
    if dirty: print('Tracked local changes (pinned targets must match; unrelated files retained):\n'+dirty)
    for rel,expected in {**PINS,**READ_PINS}.items():
        try: verify((root/rel).read_bytes(),expected)
        except Exception as e: raise ValueError(rel+': '+str(e)) from e
    if (root/HISTORY).exists(): raise ValueError('History path already exists: '+HISTORY)
    originals={rel:(root/rel).read_bytes() for rel in PINS}
    changes={}
    for rel,raw in originals.items():
        new=transform(rel,raw.decode('utf-8').replace('\r\n','\n'))
        if rel.endswith('.py'): compile(new,rel,'exec')
        if b'\r\n' in raw: new=new.replace('\n','\r\n')
        changes[rel]=new.encode('utf-8')
    changes[HISTORY]=('# T10.12 candidate\n\n'+NOTE+'\n').encode('utf-8')
    audit_runtime(root,changes)
    return originals,changes


def apply(root,backup):
    originals,changes=preflight(root)
    if backup.exists(): raise ValueError('Backup already exists: '+str(backup))
    backup.mkdir(parents=True)
    for rel,raw in originals.items(): atomic(backup/'original'/rel,raw)
    manifest={rel:{'before':git_blob(originals[rel]) if rel in originals else None,'after':git_blob(raw)} for rel,raw in changes.items()}
    atomic(backup/'manifest.json',json.dumps(manifest,indent=2).encode())
    written=[]
    try:
        for rel,raw in changes.items(): atomic(root/rel,raw); written.append(rel)
    except BaseException:
        for rel in reversed(written):
            if rel in originals: atomic(root/rel,originals[rel])
            else: (root/rel).unlink()
        raise
    print('Applied scoped task/vision/device locks. Physical task exclusion and route guards retained. Backup:',backup)


def rollback(root,backup):
    m=json.loads((backup/'manifest.json').read_text())
    if set(m)!=set(PINS)|{HISTORY}: raise ValueError('Unexpected backup manifest paths')
    current={}; originals={}
    for rel,v in m.items():
        current[rel]=(root/rel).read_bytes()
        if git_blob(current[rel])!=v['after']: raise ValueError('Changed since update: '+rel)
        if v['before'] is not None:
            originals[rel]=(backup/'original'/rel).read_bytes()
            if git_blob(originals[rel])!=v['before']: raise ValueError('Invalid backup: '+rel)
    done=[]
    try:
        for rel in m:
            if rel in originals: atomic(root/rel,originals[rel])
            else: (root/rel).unlink()
            done.append(rel)
    except BaseException:
        for rel in reversed(done): atomic(root/rel,current[rel])
        raise
    print('Rollback complete; backup retained:',backup)


if __name__=='__main__':
    root=Path(__file__).resolve().parents[1]
    backup=root/'_update'/'backup_T10_12'
    try:
        args=sys.argv[1:]
        if args==['--check']: preflight(root); print('Preflight OK; no project file changed.')
        elif args==['--rollback']: rollback(root,backup)
        elif not args: apply(root,backup)
        else: raise ValueError('Use --check, --rollback, or no argument')
    except Exception as e:
        print('STOP:',e,file=sys.stderr);sys.exit(1)

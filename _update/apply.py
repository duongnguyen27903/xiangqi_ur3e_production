"""T10.10: nonqueued command admission and device-local busy state."""
from pathlib import Path
import hashlib,json,os,subprocess,sys,tempfile
BASE='d81e1126b73fd93c2bc9f0457ec727a945ea6526'
PINS={
 'robot_controller/resource_manager.py':'b49d2bacb0b4648d9459278afbe261eab9ec5e1d',
 'robot_controller/gripper_session.py':'1849226d6b75d3173a6c7e845d0d80f62d3e094a',
 'robot_controller/ur3e_driver.py':'6b7e745740733885f3d69bfbb2ebd56f991e43a1',
 'robot_controller/supervised_game.py':'1d9ad211c735fd1744ed53978abe6f691b6b5fbd',
 'robot_controller/hardware_cycle.py':'1eb966a1d54cac30bd79cea5103c95ae47599c4b',
 'app.py':'3815d1d971f2a0c92e89d9196bae3c42bee0e463',
 'AGENTS.md':'bcafefc8c9e73bed1f900b9ae08a404c11db2ac7',
 'ROADMAP.md':'09336fd6120b1938262e685229a06a03b855dc35',
 'PROJECT_STATE.md':'3ba8f90e2c9714c66c9fc74317b99ea9c63f69e0',
 'ARCHITECTURE.md':'5992bdca63ec5f7e619d798ae89a83af0fb53407',
 'SYSTEM_DESCRIPTION.md':'2b9a4b699dc9b9ba4bc2c0672565c5108e268b71',
 'CHANGELOG.md':'bc569fec776b40418730c32e7210f9cc30a745e0',
 'docs/tracking/decisions.md':'b6f155c3c8efe0482e6c8d1eba94b79a3b24a2de',
 'docs/tracking/D10_motion_gate_policy.md':'b4696fd1f723db383be9bfa92e9143d22ab2c899',
 'docs/tracking/development_assets.md':'cc8968e804b761517155e7cec3f6db5c7af471db',
}
READ_PINS={
 'robot_controller/cycle_preflight.py':'0953ae6b1b135ec475fbe1c7ea496324477cb181',
 'robot_controller/pick_place.py':'719f5bdfc8f623086811308d37047e25081bd6df',
 'robot_controller/motion_cycle.py':'85dbd2fa795cb6dc1a76da56d457da0d9e2152e1',
 'robot_controller/safety_service.py':'fd8dd3ea4cab6d3c9ff20ea0b346c79e1af2c22f',
 'robot_controller/registration_hover.py':'0cd1678f601efc99b956afde98ee422f5752459c',
 'robot_controller/system_status.py':'25c618f4a43d862c3357bc18d0b8caec14e7cf47',
 'server/game_manager.js':'bae7cff227c379094504d4ffc1d5e310048272f5',
 'requirements.txt':'4f8cc8c78aeb70819dc5c2fd43c25259457c985f',
}
HISTORY='docs/tracking/history/T10_10/README.md'
NOTE='''## T10.10 — Nonqueued admission and device-local busy state (partial candidate; 06/12/2026)
- Base GitHub main `d81e1126b73fd93c2bc9f0457ec727a945ea6526` (T10.09); last accepted whole ticket T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`. C02/C03/C08/C10/C11, D10/B02/B05, D13. Separate actual arm-control and gripper-operation busy indicators from shared coordinated-work admission. Each device rejects reentrant commands using its own non-reentrant operation lock. Gripper connection/acknowledgement state can be read as an immutable cached snapshot without acquiring the coordinated-work lock. Never replay or queue a rejected command.
- HardwareCycle prepare/run/reviewed executor and supervised bridge execute reject busy entry rather than wait. App command callbacks reject occupied work lock before mutation, and selected hardware/RTDE-planning button events bypass Gradio queue; success-only first continuation avoids resetting other plans on busy exceptions. Gradio's default same-event trigger policy remains. Game pending task is protocol evidence, not a hardware command queue; unchanged explicit local confirmation, cancellation and freshness checks. No automatic retry of motion; existing read-only initial connection retries preserved.
- Physical coordination lock remains for writes and planning, including both devices attached to one workcell and the complete reviewed pick/place transaction. B02, stationary/STOPPED, device/route validation, uncertain and fault handling remain unchanged. Local busy false is not motion permission; independent simultaneous physical execution and removal of connected-gripper B02 are NOT delivered or physically established. No changes to motion/TCP/Home/calibration/configuration, no new modules, no automatic game execution. R01/T12 remain open; T10.07 manual route evidence still required. Excel STALE.
- 42/42 focused offline tests pass (32 regression cases, 8 new nonqueued/device state cases and 2 app wrapper tests). Exact current GitHub blobs verified for four reconstructed modules; app and hardware_cycle anchors verified against current source and full compile at apply; no complete matching Development Assets, no full Windows/runtime/UI/hardware validation. GitHub connector used; terminal clone unavailable. No commit/push or stability claim.'''

def rep(s,old,new,n=1):
    if s.count(old)!=n: raise ValueError('Unexpected anchor count '+str(s.count(old))+': '+repr(old[:120]))
    return s.replace(old,new)


def transform(rel,s):
    if rel=='robot_controller/resource_manager.py':
        s=rep(s,'from threading import RLock','from threading import Lock, RLock\nfrom contextlib import contextmanager')
        s=rep(s,'@dataclass(frozen=True)\nclass GripperState:','''@contextmanager
def try_work(lock, message='BUSY: coordinated operation in progress; no command queued'):
    """Nonwaiting admission; the caller must explicitly submit a new request."""
    if not lock.acquire(blocking=False):
        raise RuntimeError(message)
    try:
        yield
    finally:
        lock.release()


@dataclass(frozen=True)
class GripperState:''')
        s=rep(s,'        self._gripper_registered = False','        self._state_lock = Lock()\n        self._gripper_registered = False')
        s=rep(s,'        with self.work_lock:\n','        with self.work_lock, self._state_lock:\n',7)
        s=rep(s,'    def gripper_state(self):\n        with self.work_lock, self._state_lock:', '    def gripper_state(self):\n        with self._state_lock:')
        return s
    if rel=='robot_controller/ur3e_driver.py':
        s=rep(s,'from threading import RLock','from threading import Lock, RLock\nfrom robot_controller.resource_manager import try_work')
        s=rep(s,'        self.work_lock = RLock() if work_lock is None else work_lock','        self.work_lock = RLock() if work_lock is None else work_lock\n        self._control_lock = Lock()')
        s=rep(s,'    def direct_config_status(self):','    @property\n    def busy(self):\n        """Local RTDE control operation, not readiness or motion permission."""\n        return self._control_lock.locked()\n\n    def direct_config_status(self):')
        s=rep(s,'''        if not self.work_lock.acquire(blocking=False):
            raise RuntimeError('BUSY: device operation already running')
        try:''','''        if self.busy:
            raise RuntimeError('BUSY: UR3e control operation already running')
        with try_work(self.work_lock), try_work(self._control_lock, 'BUSY: UR3e control operation already running'):''')
        s=rep(s,'        finally:\n            self.work_lock.release()\n','')
        s=rep(s,"'rtde_state_ok': False, 'remote_control': None, 'program_state': None}","'rtde_state_ok': False, 'remote_control': None, 'program_state': None, 'busy': self.busy}")
        s=rep(s,"        result['ready'] = bool(not errors", "        result['busy'] = self.busy\n        result['ready'] = bool(not result['busy'] and not errors")
        return s
    if rel=='robot_controller/gripper_session.py':
        s=rep(s,'from threading import Event, Thread','from threading import Event, Lock, Thread\nfrom contextlib import contextmanager')
        s=rep(s,'from robot_controller.resource_manager import ResourceManager','from robot_controller.resource_manager import ResourceManager, try_work')
        s=rep(s,'        self.lock = self.resources.work_lock','        self.lock = self.resources.work_lock\n        self._operation_lock = Lock()')
        s=rep(s,'    @property\n    def config(self):','''    @property
    def busy(self):
        """Local SUSGRIP operation, not a claim about arm movement."""
        return self._operation_lock.locked()

    @contextmanager
    def _operation(self):
        if self.busy:
            raise RuntimeError('BUSY: SUSGRIP operation already running')
        with try_work(self.lock), try_work(self._operation_lock, 'BUSY: SUSGRIP operation already running'):
            yield

    @property
    def config(self):''')
        s=rep(s,'    def connect(self, mode, port, slave, baud, *, _automatic=False):\n        with self.lock:', '    def connect(self, mode, port, slave, baud, *, _automatic=False):\n        with self._operation():')
        s=rep(s,'    def disconnect(self, confirmed_empty=False):\n        with self.lock:', '    def disconnect(self, confirmed_empty=False):\n        with self._operation():')
        s=rep(s,'''        # Direct callers do not queue a stale command behind another thread's task.
        if not self.lock.acquire(blocking=False):
            raise RuntimeError('BUSY: device operation already running')
        try:''','''        # Reject busy entry before inspecting or sending a command; never queue.
        with self._operation():''')
        s=rep(s,'        finally:\n            self.lock.release()\n\n    def disconnect','\n    def disconnect')
        s=rep(s,"'uncertain': state.uncertain, 'command_pending': state.command_pending,","'uncertain': state.uncertain, 'command_pending': state.command_pending, 'busy': self.busy,")
        return s
    if rel=='robot_controller/hardware_cycle.py':
        s=rep(s,'from robot_controller.safety_service import SafetyService','from robot_controller.safety_service import SafetyService\nfrom robot_controller.resource_manager import try_work')
        s=rep(s,'        with self.work_lock, self.pp.grip.lock:', '        with try_work(self.work_lock), self.pp.grip.lock:',2)
        s=rep(s,'        with self.work_lock:\n            try:\n                SafetyService.check_request', '        with try_work(self.work_lock):\n            try:\n                SafetyService.check_request')
        return s
    if rel=='robot_controller/supervised_game.py':
        s=rep(s,'        with self.cycle.work_lock:\n            with self.lock:','''        if not self.cycle.work_lock.acquire(blocking=False):
            return 'BUSY: tác vụ phối hợp đang chạy; chưa thực thi yêu cầu, hãy gọi lại sau.', {'busy': True}, False, ''
        try:
            with self.lock:''')
        s=rep(s,"            return self.last, report, False, ''", "            return self.last, report, False, ''\n        finally:\n            self.cycle.work_lock.release()")
        return s
    if rel=='app.py':
        s=rep(s,'from pathlib import Path','from pathlib import Path\nfrom functools import wraps')
        s=rep(s,'work_lock = device_resources.work_lock','''work_lock = device_resources.work_lock


def reject_busy_command(fn):
    """Do not let a stale hardware request wait behind another operation."""
    @wraps(fn)
    def call(*args, **kwargs):
        if not work_lock.acquire(blocking=False):
            raise gr.Error('BUSY: tác vụ phối hợp đang chạy. Lệnh chưa được nhận; gọi lại khi rảnh.')
        try:
            return fn(*args, **kwargs)
        finally:
            work_lock.release()
    return call
''')
        for n in ('corner_plan','corner_execute','grid_run','grid_cycle','grid_execute','reach_scan','grip_action','release_arm_access','execute_manual_cycle','preview_precision'):
            s=rep(s,'def '+n+'(', '@reject_busy_command\ndef '+n+'(')
        # Match exact click registration, including the existing output binding.
        clicks=[
            'hdirect.click(corner_plan,[pa0,hz,hspeed,hjs,publish_game],houtputs)',
            'hexecute.click(corner_execute,[htoken,hdirect_ok,publish_game],[hsummary,hresult,hdirect_ok,htoken,hexecute,pbtn])',
            'go.click(grid_run,[gcell,gz,gs,gjs,publish_game],plan_outputs)',
            'gh.click(grid_home,[gcell,gz,gs,gjs,publish_game],plan_outputs)',
            'gcycle.click(grid_cycle,[gcell,gdest,gz,gs,gjs,publish_game],plan_outputs)',
            'gexecute.click(grid_execute,[gtoken,gok,publish_game],execute_outputs)',
            "grip_connect.click(lambda *a:grip_action('connect',*a),[grip_mode,grip_port,grip_id,grip_baud],grip_outputs)",
            "grip_read.click(lambda:grip_action('read'),None,grip_outputs)",
            "grip_disconnect.click(lambda x:grip_action('disconnect',x),grip_empty,grip_outputs)",
            'release_arm.click(release_arm_access,release_empty,[release_note,*grip_outputs,release_empty,grip_empty,grip_ok,arm_access])',
            "btn.click(lambda *a:grip_action('move',*a),[target,grip_ok,grip_os,grip_speed,grip_of,grip_force,publish_game,grip_mode,grip_port,grip_id,grip_baud],grip_outputs)",
            'precision_btn.click(preview_precision,[precision_cell,precision_z,precision_opening,precision_diameter,precision_camera,publish_game],[precision_status,precision_json])',
            'pp_btn.click(execute_manual_cycle,[pp_src,pp_dst,pp_ok,publish_game],pp_outputs,api_name=False)',
            'rscan.click(reach_scan,[rheight,rcell,publish_game],rout)',
        ]
        for click in clicks:
            new=click[:-1]+',queue=False)'
            if click+'.then(' in s:
                s=rep(s,click+'.then(',new+'.success(')
            else:
                s=rep(s,click,new)
        s=rep(s,'p_move_event.then(reset_grid','p_move_event.success(reset_grid')
        s=rep(s,'pp_event.then(reset_grid','pp_event.success(reset_grid')
        return s
    if rel not in PINS or not rel.endswith('.md'): raise ValueError('Unexpected target '+rel)
    return s.rstrip('\n')+'\n\n'+NOTE+'\n'

def git_blob(raw):
    return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()


def verify(raw,expected):
    if expected is None or (git_blob(raw)!=expected and git_blob(raw.replace(b'\r\n',b'\n'))!=expected):
        raise ValueError('Git blob differs: expected '+str(expected)+', actual '+git_blob(raw))


def atomic(path,raw):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(dir=path.parent,prefix='.t1010-')
    try:
        with os.fdopen(fd,'wb') as f: f.write(raw)
        os.replace(name,path)
    finally:
        if os.path.exists(name): os.unlink(name)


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
    changes[HISTORY]=('# T10.10 candidate\n\n'+NOTE+'\n').encode('utf-8')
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
    print('Applied nonqueued command admission. Existing physical coordination and route guards retained. Backup:',backup)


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
    backup=root/'_update'/'backup_T10_10'
    try:
        args=sys.argv[1:]
        if args==['--check']: preflight(root); print('Preflight OK; no project file changed.')
        elif args==['--rollback']: rollback(root,backup)
        elif not args: apply(root,backup)
        else: raise ValueError('Use --check, --rollback, or no argument')
    except Exception as e:
        print('STOP:',e,file=sys.stderr);sys.exit(1)

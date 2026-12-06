"""T10.13: independent driver synchronization; retain task-level physical sequencing."""
from pathlib import Path
import ast, hashlib, json, os, re, subprocess, sys, tempfile
BASE='4d4ddba834966a2de0e95f15930dd5a18a922acc'
PINS={
 'robot_controller/resource_manager.py':'faeecce97e91c9ebff04f306da7cb9b7c8cdeaea',
 'robot_controller/ur3e_driver.py':'fce4f822043618f713c73e9e43d5f82a64dbbe64',
 'robot_controller/gripper_session.py':'de3a317b8d3f28d628e417ff704aaf51fd7a5e59',
 'robot_controller/hardware_cycle.py':'725d252b77c260bb987243383ef9dfc81fa6b6fc',
 'app.py':'7c1b5a670c04fb93eb2303856e4d1d72b3e00617',
 'AGENTS.md':'a3126b2dae341cc49dd97386c4edd790f8da998d',
 'ROADMAP.md':'1b6d3dbfe09800f045527e0ca14ffa70c99ceca1',
 'PROJECT_STATE.md':'b42f2e5e2fa1f1a68ce97d787416827496b37fc1',
 'ARCHITECTURE.md':'dd61369645b97597259c8c1084d9cde84ab88c70',
 'SYSTEM_DESCRIPTION.md':'ae4a659cc2131c0e4aed9d6aa973a5259944cf8a',
 'CHANGELOG.md':'677b00dc0b29cb97459eb46adee9abf5cde4c04f',
 'docs/tracking/decisions.md':'b3403f3a5664878edfccfa0b86d453ae94fbc46a',
 'docs/tracking/D10_motion_gate_policy.md':'3a9b607399369ce475f8fc9508ef61410fc95954',
 'docs/tracking/development_assets.md':'9e44e1b5302978bbd8949695e579e86f7c637072',
}
READ_PINS={
 'robot_controller/supervised_game.py':'28ae71d796285abbb38cf281b42f8e4424564b80',
 'robot_controller/system_status.py':'a6baf433f6e1fed0089780eaa9fb03c493e42acd',
 'robot_controller/pick_place.py':'78a7fe663d6d5a948edce1cc20ba518361136473',
 'robot_controller/adaptive_board_test.py':'8b5d8a923232d11b7ea58f4c76d29df94b7eb2e2',
 'robot_controller/adaptive_corner_test.py':'edebf8bdc0a16fe83bc795e4e29b3a3688d4caa6',
 'robot_controller/registration_hover.py':'0cd1678f601efc99b956afde98ee422f5752459c',
 'robot_controller/reachability.py':'58742b992c71bef3a08d5d4b7192090b625c4871',
 'robot_controller/precision_preview.py':'5e6aa3eb1657db9f991aabbc17b294485c414cf0',
 'robot_controller/board_test.py':'ef5b403984bae2a1b29ed4d3adc4b8783046b79e',
 'robot_controller/cycle_preflight.py':'0953ae6b1b135ec475fbe1c7ea496324477cb181',
 'robot_controller/robot_client.py':'7a8ba457c26dda8236cd255c0cfba222dfddaeea',
 'robot_controller/ur3e_rtde_adapter.py':'2aafe3cf87db261172e5086453c8feedcfe7e172',
 'susgrip_control/controller.py':'e217b8e6a8f08374978ca657f2402d1cd7e06f27',
 'server/game_manager.js':'bae7cff227c379094504d4ffc1d5e310048272f5',
}
HISTORY='docs/tracking/history/T10_13/README.md'
NOTE='## T10.13 — Driver-local synchronization (candidate; 06/12/2026)\n- Base main `4d4ddba834966a2de0e95f15930dd5a18a922acc` (T10.12); last accepted whole ticket T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`. C02/C03/C08/C10/C11, D10/B02/B05/B07, D13. UR3eDriver and GripperSession no longer accept, allocate or acquire a shared physical task lock. UR3e only acquires its own control lock; SUSGRIP uses its own operation and serial locks plus its acknowledgement record. No source owner, command queue or retry of writes. Initial read-only SUSGRIP connection remains independent. UR3e no longer imports the resource manager.\n- PhysicalTaskLock moves into hardware_cycle.py. The application still coordinates accepted physical tasks and commissioning mutations, and retains the reviewed cycle serial exclusion, stationary/STOPPED check, device feedback, route review, cancellation and camera evidence epoch. These are task boundaries, not driver dependencies. Low-level driver independence is not approval to issue concurrent raw physical commands outside the coordinated production entrypoints. No new hardware command entrypoint, no simultaneous physical-motion authorization, no route promotion. No speed, Home, TCP, calibration or firmware setting change. Game run remains blocked; R01/T12 open. Excel STALE.\n- 47/47 focused offline tests pass (27 feedback/device/admission, 8 partition, 5 task epoch, 1 bridge readiness, 6 updater). Five current full blobs verified; app and hardware_cycle edit anchors and known caller boundaries verified against GitHub; complete compile and boundary audit at local preflight. Camera inference code unchanged, not re-executed.. Direct terminal clone DNS unavailable; exact current blobs verified from GitHub connector. Full matching Development Assets missing; focused offline supplement only. No Windows/Gradio/full hardware runtime acceptance. Existing historical _update overlays not removed; no auto commit/push or stable claim.'
TASK_CLASS='class PhysicalTaskLock:\n    """Exclusive physical/commissioning task, independent of vision and serial reads.\n\n    Reentrant for a synchronous caller\'s nested steps. Camera evidence may commit\n    only if acquired after the last task and no task is active. The short state\n    lock is never held during inference or I/O to physical devices.\n    """\n    def __init__(self):\n        self._mutex = RLock()\n        self._state = Lock()\n        self._depth = 0\n        self._last_release = float(\'-inf\')\n\n    def acquire(self, blocking=True):\n        if not self._mutex.acquire(blocking=blocking):\n            return False\n        with self._state:\n            self._depth += 1\n        return True\n\n    def release(self):\n        with self._state:\n            self._mutex.release()\n            self._depth -= 1\n            if self._depth == 0:\n                self._last_release = time.monotonic()\n\n    def __enter__(self):\n        self.acquire()\n        return self\n\n    def __exit__(self, *_):\n        self.release()\n\n    @property\n    def active(self):\n        with self._state:\n            return self._depth != 0\n\n    @contextmanager\n    def observation(self, received_monotonic):\n        # The caller holds its vision-data lock. No inference in this scope.\n        with self._state:\n            yield self._last_release if self._depth == 0 and received_monotonic > self._last_release else None\n\n\n'


def rep(s,old,new,n=1):
    if s.count(old)!=n: raise ValueError('Unexpected anchor count '+str(s.count(old))+': '+repr(old[:100]))
    return s.replace(old,new)


def transform(rel,s):
    if rel=='robot_controller/resource_manager.py':
        s=rep(s,'"""Device state and scoped physical-task exclusion; no application-wide lock."""\nimport time','"""SUSGRIP acknowledgement state and stateless nonwaiting lock helper."""')
        s=rep(s,'from threading import Lock, RLock','from threading import Lock')
        s=rep(s,TASK_CLASS,'')
    elif rel=='robot_controller/ur3e_driver.py':
        s=rep(s,'from robot_controller.resource_manager import PhysicalTaskLock, try_work\n','')
        s=rep(s,'def __init__(self, root, *, task_lock=None):','def __init__(self, root):')
        s=rep(s,'        self.task_lock = PhysicalTaskLock() if task_lock is None else task_lock\n','')
        s=rep(s,"        if self.busy:\n            raise RuntimeError('BUSY: UR3e control operation already running')\n        with try_work(self.task_lock), try_work(self._control_lock, 'BUSY: UR3e control operation already running'):","        if not self._control_lock.acquire(blocking=False):\n            raise RuntimeError('BUSY: UR3e control operation already running')\n        try:")
        s=rep(s,'                finally: ctl.disconnect()\n\n\n    @staticmethod','                finally: ctl.disconnect()\n        finally:\n            self._control_lock.release()\n\n\n    @staticmethod')
        s=rep(s,'    def control(self,ip):\n','    def control(self,ip):\n        """Local controller access; callers in the workcell must coordinate physical tasks."""\n')
    elif rel=='robot_controller/gripper_session.py':
        s=rep(s,'from robot_controller.resource_manager import ResourceManager, PhysicalTaskLock, try_work','from robot_controller.resource_manager import ResourceManager, try_work')
        s=rep(s,'*, resources=None, task_lock=None):','*, resources=None):')
        s=rep(s,'        self.task_lock = PhysicalTaskLock() if task_lock is None else task_lock\n','')
        s=rep(s,'with try_work(self.task_lock), try_work(self._operation_lock,','with try_work(self._operation_lock,')
        s=rep(s,'        if not self.task_lock.acquire(blocking=False):\n            return\n        if not self.lock.acquire(blocking=False):\n            self.task_lock.release()\n            return','        if not self.lock.acquire(blocking=False):\n            return')
        s=rep(s,'            self.task_lock.release()\n','')
        s=rep(s,'        with self.task_lock, self.lock:\n','        with self.lock:\n')
        s=rep(s,'"""Independent supervised gripper commissioning. No UR motion or auto recovery."""','"""Local SUSGRIP operations and acknowledgement. Physical callers coordinate their tasks."""')
    elif rel=='robot_controller/hardware_cycle.py':
        s=rep(s,'from copy import deepcopy\n','from copy import deepcopy\nfrom threading import Lock, RLock\nfrom contextlib import contextmanager\n')
        s=rep(s,'class PickPlaceService:',TASK_CLASS+'class PickPlaceService:')
        s=rep(s,"        if pick_place.driver.task_lock is not task_lock or pick_place.grip.task_lock is not task_lock:\n            raise ValueError('Physical task callers must use the same workcell exclusion')\n",'')
        s=rep(s,'    def __init__(self, pick_place, task_lock, *, snapshot_provider=None):\n','    def __init__(self, pick_place, task_lock, *, snapshot_provider=None):\n        # This is an application task coordinator, never a driver dependency.\n')
    elif rel=='app.py':
        s=rep(s,'from robot_controller.resource_manager import PhysicalTaskLock\n','')
        s=rep(s,'from robot_controller.hardware_cycle import PickPlaceService','from robot_controller.hardware_cycle import PickPlaceService, PhysicalTaskLock')
        s=rep(s,'robot_driver = UR3eDriver(ROOT, task_lock=task_lock)','robot_driver = UR3eDriver(ROOT)')
        s=rep(s,'gripper=GripperSession(check_arm_stationary, task_lock=task_lock)','gripper=GripperSession(check_arm_stationary)')
        s=rep(s,'atexit.register(gripper.close)\n',"""def close_gripper_at_exit():
    # Preserve task/connection lifetime on process exit, without a driver-level shared lock.
    with task_lock:
        gripper.close()

atexit.register(close_gripper_at_exit)
""")
        s=rep(s,'task_lock = PhysicalTaskLock()  # only physical tasks and commissioning mutations','task_lock = PhysicalTaskLock()  # caller-side physical tasks/commissioning only; never passed to a driver')
    elif rel.endswith('.md'):
        return s.rstrip()+'\n\n'+NOTE+'\n'
    else: raise ValueError(rel)
    if rel.endswith(('ur3e_driver.py','gripper_session.py','resource_manager.py')) and re.search(r'\b(?:task_lock|work_lock|PhysicalTaskLock)\b',s):
        raise ValueError('Residual shared task dependency: '+rel)
    return s


def audit_boundary(app,cycle,bridge):
    """Fail closed if known production physical entrypoints lose their coordinator."""
    tree=ast.parse(app); funcs={n.name:n for n in tree.body if isinstance(n,ast.FunctionDef)}
    for name in ('corner_plan','corner_execute','grid_run','grid_cycle','reach_scan','execute_manual_cycle','preview_precision'):
        n=funcs[name]
        if not any(isinstance(d,ast.Name) and d.id=='reject_busy_command' for d in n.decorator_list):
            raise ValueError('Missing nonwaiting task admission: '+name)
    for name in ('lock_board','capture_pose','record_board_pixel','record_top','bind_reference','confirm_hover','teach_grasp','reuse_saved_grasp'):
        if not any(isinstance(n,ast.With) and any(isinstance(i.context_expr,ast.Name) and i.context_expr.id=='task_lock' for i in n.items) for n in ast.walk(funcs[name])):
            raise ValueError('Missing commissioning exclusion: '+name)
    if "with (nullcontext() if action=='read' else command_scope()):" not in app:
        raise ValueError('Missing gripper command scope')
    if 'with task_lock:\n        gripper.close()' not in app or 'with try_work(self.task_lock), self.pp.grip.lock:' not in cycle:
        raise ValueError('Missing shutdown/reviewed cycle exclusion')
    if 'def observation(self, received_monotonic):' not in cycle or 'task_lock.observation(' not in app:
        raise ValueError('Missing evidence epoch check')
    if 'self.cycle.task_lock.acquire(blocking=False)' not in bridge:
        raise ValueError('Missing Game Bridge task admission')
    for node in ast.walk(tree):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id in ('UR3eDriver','GripperSession'):
            if any(k.arg in ('task_lock','work_lock') for k in node.keywords):
                raise ValueError('Shared lock passed to driver')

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
    changes[HISTORY]=('# T10.13 candidate\n\n'+NOTE+'\n').encode('utf-8')
    audit_runtime(root,changes)
    audit_boundary(changes['app.py'].decode().replace('\r\n','\n'), changes['robot_controller/hardware_cycle.py'].decode().replace('\r\n','\n'), (root/'robot_controller/supervised_game.py').read_text(encoding='utf-8'))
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
    print('Applied independent driver synchronization; task-level exclusion retained. Backup:',backup)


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
    backup=root/'_update'/'backup_T10_13'
    try:
        args=sys.argv[1:]
        if args==['--check']: preflight(root); print('Preflight OK; no project file changed.')
        elif args==['--rollback']: rollback(root,backup)
        elif not args: apply(root,backup)
        else: raise ValueError('Use --check, --rollback, or no argument')
    except Exception as e:
        print('STOP:',e,file=sys.stderr);sys.exit(1)

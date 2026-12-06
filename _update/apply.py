"""T10.16 candidate: separate device state from task-specific stationarity checks."""
from pathlib import Path
import ast, hashlib, json, os, re, subprocess, sys, tempfile
BASE='55b0a7f91364d7e6fa0d5bdbc9c09d1a1aed2b1d'
PINS={'app.py': '2db27285ddae0d781b812275f9c8fd875e9f68c1', 'robot_controller/gripper_session.py': 'b61c9c70ec4a6b3a6096ff2fcf2f6d3a7d21b8a2', 'robot_controller/ur3e_driver.py': '65a301cac7269e889a790fcaca66f55a930b8430', 'robot_controller/hardware_cycle.py': '36360355d787859a0504d4f9c2bbf12c3f0c9a14', 'robot_controller/pick_place.py': '78a7fe663d6d5a948edce1cc20ba518361136473', 'robot_controller/live_grasp_evidence.py': '5428a8393daee8d43514f769658a1611a2783f91', 'AGENTS.md': '6d0dda6f1f545976c938c9d826a28bd1a760b736', 'ROADMAP.md': 'eea81dc920389e0d8d82f02c8c0623acb926325a', 'PROJECT_STATE.md': 'be80d97ef7ff55648fb168bd71cb77f03bd544b1', 'ARCHITECTURE.md': '5153c5cb4064012c304aa48dd525905de3ce8431', 'SYSTEM_DESCRIPTION.md': '09c6c2c1965c58245cf20aa1345e5b9260e35eb2', 'docs/tracking/decisions.md': 'b4c8fd8b4ccbc5e83bfe6a7d1707f18d46e1e42c', 'docs/tracking/D10_motion_gate_policy.md': 'bd7f4718c98d17c5c22661385827adb1d6d7e8c4', 'docs/tracking/development_assets.md': 'e07b5333e8df1b721c50a9b174a3e8efec9d1b01', 'CHANGELOG.md': 'd8e4efa2972a124bb88a8022351229372b9a39a1'}
READ_PINS={'robot_controller/supervised_game.py': '28ae71d796285abbb38cf281b42f8e4424564b80', 'robot_controller/cycle_preflight.py': '0953ae6b1b135ec475fbe1c7ea496324477cb181', 'susgrip_control/controller.py': 'e217b8e6a8f08374978ca657f2402d1cd7e06f27'}
HISTORY="docs/tracking/history/T10_16/README.md"
NOTE = "## T10.16 — Device-local responsibility and per-task preflight (partial candidate; 06/12/2026)\n- Base main `55b0a7f91364d7e6fa0d5bdbc9c09d1a1aed2b1d` (T10.15); last accepted whole ticket T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`. C02/C03/C08/C10/C11, D10/B02/B05/B07/D13. The user explicitly requires operational independence, not just separated files or read-only status. Device BUSY is local; no shared driver lock, ownership, motion queue or automatic command replay. The task/cycle owns the order of valid commands and task-specific physical compatibility.\n- `GripperSession` no longer stores an arm/stationary callback. UR3eDriver exposes its own existing read-only STOPPED/stationary check; hardware move/disconnect require an explicit task preflight, and all known production callers preserve the original check at the same admission point. `app.py`, `hardware_cycle.py`, `pick_place.py` and `live_grasp_evidence.py` use the appropriate device/task responsibility. No new execution permission, no removed fault, uncertainty, feedback, cancellation, route, empty-tool or supervision guard. No change to speed, TCP, Home, calibration or firmware protocol.\n- HardwareCycle no longer holds the gripper serial lock across the entire cycle. It requests synchronized serial feedback through `GripperSession.inspect(wait_for_io=True)` only at feedback checkpoints; default reads and motion admissions remain nonwaiting. Read contention may cause local motion admission to reject; no queued or automatically retried motion. The cycle-wide task exclusion and app `command_scope`/game reservation protection remain for physical operations and commissioning. In particular manual open/close while an arm task is active may still yield WORKCELL_BUSY; arbitrary simultaneous physical motion has not been established or enabled. The requested end-to-end independence is NOT complete. R01/T12 open; game run remains blocked. Excel STALE.\n- 30/30 focused offline tests pass: 22 device/feedback/admission, 3 arm stationary-query, 5 updater checks. Full current gripper and arm blobs verified and transformed/compiled with injected adapters. The other four source files' edit anchors verified against current GitHub; their full compilation and tracked Python/JS legacy-reference audit are enforced at local preflight, not claimed as complete runtime testing. All 78 tracked non-staging Python paths searched for the affected gripper references (textual review). GitHub connector accessed current HEAD; terminal clone failed DNS. Matching full Development Assets unavailable; separate focused supplement only. No Windows/Gradio/full runtime or real hardware validation; no commit/push or stable claim. Historical staging overlays retained."

def rep(s,old,new,n=1):
    if s.count(old)!=n:
        raise ValueError('Unexpected anchor count '+str(s.count(old))+': '+repr(old[:100]))
    return s.replace(old,new)


def transform(rel,s):
    if rel.endswith('.md'):
        if rel == 'AGENTS.md':
            rule = ('## Nguyên tắc bắt buộc: độc lập vận hành thiết bị\n\n'
                    '- UR3e và SUSGRIP tự quản lý trạng thái, I/O và lệnh của mình; BUSY chỉ mô tả tác vụ nội bộ thiết bị. Không khóa chéo theo kết nối hoặc quyền sở hữu game; không xếp hàng hoặc tự thực thi lại lệnh.\n'
                    '- HardwareCycle và caller tác vụ quyết định thứ tự thao tác và điều kiện vật lý phù hợp, không đưa logic game hoặc trạng thái thiết bị khác vào đối tượng quản lý thiết bị. Tách file/class hoặc đọc trạng thái độc lập chưa đủ để nghiệm thu độc lập vận hành.\n'
                    '- Giữ D10: kiểm tra lỗi, phản hồi, stop, tính phù hợp của tuyến và phối hợp vật lý đã xác minh. Không đồng nhất READY với quyền thực thi chuyển động đồng thời chưa được đánh giá. Không đánh dấu hoàn thành trước nghiệm thu thực tế.\n\n')
            s=rep(s,'## Cách triển khai\n',rule+'## Cách triển khai\n')
        return s.rstrip()+'\n\n'+NOTE+'\n'
    if rel=='robot_controller/gripper_session.py':
        s=rep(s,'    def __init__(self, stationary, factory=GripperController):\n        self.stationary = stationary\n','    def __init__(self, factory=GripperController):\n')
        # Keep the existing physical checks inside local operation admission, but the
        # task supplies the check explicitly; the device has no arm reference or policy.
        s=rep(s,'    def move(self, target, *, confirmed, speed=None, force=None, publishing=False, cancelled=lambda: False):','    def move(self, target, *, task_preflight, confirmed, speed=None, force=None, publishing=False, cancelled=lambda: False):')
        s=rep(s,'    def disconnect(self, confirmed_empty=False):','    def disconnect(self, confirmed_empty=False, *, task_preflight):')
        s=rep(s,'                self.stationary()','                if not callable(task_preflight):\n                    raise RuntimeError(\'Physical task preflight required\')\n                task_preflight()',2)
        s=rep(s,"    def inspect(self):\n        with _try_work(self.lock, 'BUSY: SUSGRIP serial I/O'):", "    def inspect(self, *, wait_for_io=False):\n        # A synchronous task may wait for the current bounded serial read.\n        # Device commands remain nonwaiting; no motion is queued here.\n        with (self.lock if wait_for_io else _try_work(self.lock, 'BUSY: SUSGRIP serial I/O')):")
    elif rel=='robot_controller/ur3e_driver.py':
        s=rep(s,'    @contextmanager\n    def receive(self,ip):', '''    def require_stationary(self):
        """Read-only UR3e state check used by tasks requiring stationary feedback."""
        ip = self.direct_config_status()['robot_ip']
        if not dashboard(ip, 'programState').upper().startswith('STOPPED'):
            raise RuntimeError('Dừng chương trình UR3e trước khi thực hiện tác vụ yêu cầu đứng yên.')
        with self.receive(ip) as rr:
            state(rr, True)

    @contextmanager
    def receive(self,ip):''')
    elif rel=='app.py':
        s=rep(s,"""def check_arm_stationary():
    ip=robot_driver.direct_config_status()['robot_ip']
    if not arm_motion.dashboard(ip,'programState').upper().startswith('STOPPED'):
        raise RuntimeError('Dừng chương trình UR3e trước khi thử tay gắp.')
    with robot_driver.receive(ip) as rr:
        arm_motion.state(rr,True)

gripper=GripperSession(check_arm_stationary)""",'gripper=GripperSession()')
        s=rep(s,"info=gripper.disconnect(*args)","info=gripper.disconnect(*args,task_preflight=robot_driver.require_stationary)")
        s=rep(s,"info=gripper.move(target,confirmed=confirmed,", "info=gripper.move(target,task_preflight=robot_driver.require_stationary,confirmed=confirmed,")
    elif rel=='robot_controller/hardware_cycle.py':
        s=rep(s,'        with _try_work(self.task_lock), self.pp.grip.lock:', '        with _try_work(self.task_lock):')
        # Replace cycle-wide serial reservation with bounded, local feedback access.
        # Physical writes remain admitted by the existing task coordinator; no new
        # conflicting commands or routes are enabled.
        s=rep(s,'grip.inspect()', 'grip.inspect(wait_for_io=True)',6)
        s=rep(s,'                # cannot interleave physical writes; this accepted cycle holds the local serial lock.', '                # cannot interleave physical writes; serial I/O is local to each read or move.')
        s=rep(s,'                    info = grip.move(target, confirmed=confirmed, publishing=publishing, cancelled=cancelled)', '                    info = grip.move(target, task_preflight=self.pp.driver.require_stationary, confirmed=confirmed, publishing=publishing, cancelled=cancelled)')
    elif rel=='robot_controller/pick_place.py':
        s=rep(s,'        self.grip.stationary()','        self.driver.require_stationary()')
    elif rel=='robot_controller/live_grasp_evidence.py':
        s=rep(s,'    gripper.stationary()','    driver.require_stationary()')
    else:
        raise ValueError(rel)
    return s
def git_blob(raw):
    return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()


def verify(raw,expected):
    if expected is None or (git_blob(raw)!=expected and git_blob(raw.replace(b'\r\n',b'\n'))!=expected):
        raise ValueError('Git blob differs: expected '+str(expected)+', actual '+git_blob(raw))


def atomic(path,raw):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(dir=path.parent,prefix='.t1016-')
    try:
        with os.fdopen(fd,'wb') as f: f.write(raw)
        os.replace(name,path)
    finally:
        if os.path.exists(name): os.unlink(name)



def audit_runtime(root, changes):
    tracked=subprocess.check_output(['git','ls-files','-z'],cwd=root).decode('utf-8',errors='surrogateescape').split('\0')
    for rel in tracked:
        if not rel.endswith(('.py','.js')) or rel.startswith(('docs/','_update/')):
            continue
        raw=changes[rel] if rel in changes else (root/rel).read_bytes()
        if raw is not None and re.search(rb'\b(?:ResourceManager|resource_manager|work_lock)\b|\.stationary\s*\(|GripperSession\s*\(\s*check_arm_stationary',raw):
            raise ValueError('Residual runtime reference: '+rel)
        if raw is not None and rel.endswith('.py'):
            tree=ast.parse(raw.decode('utf-8-sig'),filename=rel)
            for node in ast.walk(tree):
                if not isinstance(node,ast.Call): continue
                fn=node.func
                if isinstance(fn,ast.Name) and fn.id=='GripperSession' and node.args:
                    raise ValueError('Review legacy positional GripperSession construction: '+rel)
                if (isinstance(fn,ast.Attribute) and fn.attr in ('move','disconnect')
                        and isinstance(fn.value,ast.Name) and fn.value.id in ('gripper','grip')
                        and not any(k.arg=='task_preflight' for k in node.keywords)):
                    raise ValueError('Missing explicit task preflight: '+rel)


def preflight(root):
    head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()
    if head!=BASE: raise ValueError('Wrong HEAD: '+head+'; expected '+BASE)
    dirty=subprocess.check_output(['git','status','--porcelain','--untracked-files=no'],cwd=root,text=True)
    if dirty: print('Tracked local changes (pinned targets must match):\n'+dirty)
    for rel,expected in {**PINS,**READ_PINS}.items():
        try: verify((root/rel).read_bytes(),expected)
        except Exception as e: raise ValueError(rel+': '+str(e)) from e
    if (root/HISTORY).exists(): raise ValueError('History path already exists: '+HISTORY)
    originals={rel:(root/rel).read_bytes() for rel in PINS}
    changes={}
    for rel,raw in originals.items():
        new=transform(rel,raw.decode('utf-8').replace('\r\n','\n'))
        if new is None: changes[rel]=None; continue
        if rel.endswith('.py'): compile(new,rel,'exec')
        if b'\r\n' in raw: new=new.replace('\n','\r\n')
        changes[rel]=new.encode('utf-8')
    changes[HISTORY]=('# T10.16 candidate\n\n'+NOTE+'\n').encode('utf-8')
    audit_runtime(root,changes)
    return originals,changes

def put(path,raw):
    if raw is None: path.unlink(missing_ok=True)
    else: atomic(path,raw)

def sha(raw): return None if raw is None else git_blob(raw)

def apply(root,backup):
    originals,changes=preflight(root)
    if backup.exists(): raise ValueError('Backup already exists: '+str(backup))
    backup.mkdir(parents=True)
    for rel,raw in originals.items(): atomic(backup/'original'/rel,raw)
    manifest={rel:{'before':sha(originals.get(rel)),'after':sha(raw)} for rel,raw in changes.items()}
    atomic(backup/'manifest.json',json.dumps(manifest,indent=2).encode())
    written=[]
    try:
        for rel,raw in changes.items(): put(root/rel,raw);written.append(rel)
    except BaseException:
        for rel in reversed(written): put(root/rel,originals.get(rel))
        raise
    print('Applied device/task responsibility separation (candidate). Backup:',backup)

def rollback(root,backup):
    m=json.loads((backup/'manifest.json').read_text())
    if set(m)!=set(PINS)|{HISTORY}: raise ValueError('Unexpected backup manifest paths')
    current={}; originals={}
    for rel,v in m.items():
        p=root/rel; current[rel]=p.read_bytes() if p.exists() else None
        if sha(current[rel])!=v['after']: raise ValueError('Changed since update: '+rel)
        if v['before'] is not None:
            originals[rel]=(backup/'original'/rel).read_bytes()
            if sha(originals[rel])!=v['before']: raise ValueError('Invalid backup: '+rel)
    done=[]
    try:
        for rel in m: put(root/rel,originals.get(rel));done.append(rel)
    except BaseException:
        for rel in reversed(done): put(root/rel,current[rel])
        raise
    print('Rollback complete; backup retained:',backup)

if __name__=='__main__':
    root=Path(__file__).resolve().parents[1]
    backup=root/'_update'/'backup_T10_16'
    try:
        args=sys.argv[1:]
        if args==['--check']: preflight(root); print('Preflight OK; no project file changed.')
        elif args==['--rollback']: rollback(root,backup)
        elif not args: apply(root,backup)
        else: raise ValueError('Use --check, --rollback, or no argument')
    except Exception as e:
        print('STOP:',e,file=sys.stderr);sys.exit(1)

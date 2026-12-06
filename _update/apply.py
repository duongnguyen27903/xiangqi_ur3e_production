"""T10.17: narrow generic task admission, retaining actual route protection."""
from pathlib import Path
import ast, hashlib, json, os, re, subprocess, sys, tempfile
BASE='6805c5bf49e5db193d1112707d2df1634b26d034'
PINS={'app.py': '30b211187ec905f6f9bbc941f8d137d057a8af64', 'robot_controller/gripper_session.py': '3eade361a35c7e5770c7dc5aeb0b52896837ceed', 'AGENTS.md': '3235f50796b732b1acda914264f207c9f7b4232d', 'ROADMAP.md': '08c69542dddd684a2e7212041fe58f3748d09546', 'PROJECT_STATE.md': 'bbe342491f2f600bcbef622d0e0da77c5138eb7a', 'ARCHITECTURE.md': '583005f412868bee25d904d1be742941474b46b9', 'SYSTEM_DESCRIPTION.md': '40a8aa8beac7c03cc3655018760a68c5e23e5484', 'docs/tracking/decisions.md': 'ae6d833d823237b2c6b46e273f72b55114539357', 'docs/tracking/D10_motion_gate_policy.md': '2cc89db29fbb2f9a310f70c0be930705914691f9', 'docs/tracking/development_assets.md': '7ed760501bdeeee5578849670e53044c96d16abd', 'CHANGELOG.md': 'e44f5434d2332b49e0c5db64eb5251a79e5af137'}
READ_PINS={'robot_controller/hardware_cycle.py': 'ed6ca60dfaf0b6c86dc702b9818dc7304a7619cd', 'robot_controller/ur3e_driver.py': '00ba8d17c81aa0e9a908fa31b3eec61bd6a3630f', 'robot_controller/supervised_game.py': '28ae71d796285abbb38cf281b42f8e4424564b80', 'robot_controller/reachability.py': '58742b992c71bef3a08d5d4b7192090b625c4871', 'robot_controller/cycle_preflight.py': '0953ae6b1b135ec475fbe1c7ea496324477cb181', 'robot_controller/live_grasp_evidence.py': 'e8c29df92dc3593f025ff179c83e8da57c932e24'}
HISTORY="docs/tracking/history/T10_17/README.md"
NOTE="## T10.17 — Narrow generic task admission (partial candidate; 06/12/2026)\n- Base main `6805c5bf49e5db193d1112707d2df1634b26d034` (T10.16); last accepted whole ticket T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`. C02/C03/C08/C10/C11, D10/B02/B05/B07/D13. User defines a single command coordinator during the automatic cycle; no second controller or operator intervenes. HardwareCycle already calls synchronous steps in order. No need for a shared lock merely to enforce that order. Retain device-local admission, failure/feedback and cancellation behavior.\n- Delete generic app command_scope and reject_busy_command wrappers; existing physical/native-controller task entry points explicitly use existing nonwaiting admission, rather than a double nested generic wrapper. Simulation move/disconnect and missing-session disconnect no longer acquire the physical task lock or game reservation. Validate the observed session configuration again under the gripper's existing local operation lock before any device access; never route an actual hardware command through the nonphysical path after a session switch. Grip move returns its display changes in the same callback; UI plan invalidation is display-only and only follows actual physical plan invalidation. No unconditional reset callback re-enters the physical lock. Reachability note recording uses the existing vision/data lock, not physical admission; no new global lock or module.\n- IMPORTANT: PhysicalTaskLock itself remains for physical route exclusion, commissioning, and camera observation epochs. Actual hardware gripper move/disconnect still retain the previously established task preflight and physical-task exclusion, and therefore can still be rejected while the arm route is active. Actual independently simultaneous actuation is NOT enabled or validated. No changes to UR3e motion, real gripper feedback, geometry, route requirements, TCP, Home, speed, firmware, calibration or game protocol. R01/T12 open; game run remains blocked; Excel STALE.\n- 25/25 focused offline tests passed on final rerun. Exact current GripperSession full blob was verified against GitHub HEAD and compiled with fake hardware. Current app anchors were checked against GitHub; callback and transformation tests use extracted/new callback code and a synthetic fixture, not full Gradio startup. Full app compile and tracked Python/JS audit run in the user-side --check. Terminal clone failed DNS; full matching Development Assets unavailable; separate focused supplement only. No hardware/Windows/full runtime verification, no commit/push or stable claim.\n"

ROUTE_CONFLICT = 'ROUTE_CONFLICT: tuyến vật lý/hiệu chuẩn đang sử dụng điều kiện hiện tại; chưa nhận tác vụ.'

def rep(s,old,new,n=1):
    if s.count(old)!=n:
        raise ValueError('Unexpected anchor count '+str(s.count(old))+': '+repr(old[:100]))
    return s.replace(old,new)

OLD_SCOPE = """@contextmanager
def command_scope():
    if not task_lock.acquire(blocking=False):
        raise gr.Error('WORKCELL_BUSY: Ô làm việc đang thực hiện tác vụ vật lý. Chưa nhận lệnh mới; không phải trạng thái bận của riêng thiết bị.')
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

"""
NEW_GRIP = """def grip_action(action,*args):
    # A snapshot selects the physical path; GripperSession rechecks it under
    # its own local operation lock before any device write or disconnect.
    session_config = gripper.config
    physical_action = (action in ('move', 'disconnect') and
                       ((session_config is not None and session_config[0] != 'simulation')
                        or gripper.uncertain))
    plan_invalidated = False
    try:
        # Real physical tasks retain the reviewed route/environment contract.
        # Simulation, read-only connection and absent-session shutdown do not.
        with (_try_work(task_lock, ROUTE_CONFLICT) if physical_action else nullcontext()):
            if physical_action and game_bridge.reserved():
                raise RuntimeError('Game có tác vụ đang chờ hoặc đang chạy; không chen lệnh tay gắp thủ công.')
            if action=='connect':
                info=gripper.connect(*args)
            elif action=='read':
                if gripper.driver is None:
                    session = gripper.session_status()
                    return session['blocker'] or 'Chưa kết nối', None, '--', {'session':session}
                info=gripper.inspect()
            elif action=='disconnect':
                info=gripper.disconnect(*args,task_preflight=robot_driver.require_stationary,
                                        expected_config=session_config)
            elif action=='move':
                target,confirmed,override_speed,speed,override_force,force,publishing,mode,port,slave,baud=args
                if session_config != (mode,str(port).strip(),slave,baud):
                    raise RuntimeError('Cấu hình trên giao diện khác phiên đã kết nối. Đọc trạng thái hoặc ngắt phiên rồi kết nối lại.')
                if physical_action:
                    board_test.clear();corner_test.clear();hover.last_reached=None
                    plan_invalidated = True
                info=gripper.move(target,task_preflight=robot_driver.require_stationary,confirmed=confirmed,speed=speed if override_speed else None,force=force if override_force else None,publishing=publishing,expected_config=session_config)
                evidence=feedback_after_move(pick_place,info,target)
                if evidence is not None:info['grasp_evidence']=evidence
            else: raise ValueError('Unknown gripper action')
            info['plan_invalidated'] = plan_invalidated
            status=info.get('status',{}); connection=info.get('connection')
            if not connection:
                note = 'Đã dừng tự kết nối.' if info.get('outcome') == 'auto_connect_paused' else 'Đã ngắt kết nối (không phải lệnh dừng).'
                return note,None,'--',info
            label='THẬT' if connection[0]=='hardware' else 'MÔ PHỎNG'
            firmware='.'.join(map(str,info['firmware'][:3]))
            note=f"{label} | {connection[1]} / ID {connection[2]} | FW {firmware} | {info.get('outcome') or 'Đã đọc'}"
            note+=' | Sẵn sàng' if status.get('ready') else ' | Chưa sẵn sàng'
            note+=f" | Phạm vi danh định: {info['limits_mm'][0]}–{info['limits_mm'][1]} mm"
            if info.get('outcome') in ('contact','full_force'):note+=' | Tiếp xúc/lực đạt, chưa xác nhận giữ đúng quân.'
            if 'grasp_evidence' in info:note+=' | '+info['grasp_evidence']['classification']
            return note,status.get('position_mm'),status.get('object_state','--'),info
    except Exception as e:
        return 'Lỗi: '+str(e)+' | Không tự thử lại lệnh chuyển động. Nếu lệnh đã gửi, không suy ra đã dừng.',None,'--',{'error':str(e),'grasp_verified':False,'plan_invalidated':plan_invalidated}


def grip_plan_ui(info):
    # Server plans were already invalidated inside the physical command scope.
    # Update only display outputs; do not reset state or re-enter task admission.
    if isinstance(info,dict) and info.get('plan_invalidated') is True:
        return (*grid_plan_output({}), *corner_output({}))
    return tuple(gr.skip() for _ in range(18))


def grip_move_ui(*args):
    result = grip_action('move', *args)
    return (*result, *grip_plan_ui(result[3]))


"""

def transform(rel,s):
    if rel.endswith('.md'):
        if rel=='AGENTS.md':
            anchor='## Nguyên tắc bắt buộc: độc lập vận hành thiết bị\n\n'
            s=rep(s,anchor,anchor+'- Mô hình vận hành cố định do người dùng xác định: khi HardwareCycle chạy, chỉ chu trình phát lệnh tuần tự; không có người hoặc chương trình thứ hai chen lệnh. Không dùng khóa chung chỉ để đảm bảo thứ tự lời gọi đồng bộ. Kiểm tra tương thích vật lý và nhất quán dữ liệu là trách nhiệm riêng, không phải BUSY của thiết bị.\n')
        return s.rstrip()+'\n\n'+NOTE.rstrip()+'\n'
    if rel=='robot_controller/gripper_session.py':
        s=rep(s,'cancelled=lambda: False):\n        # Reject busy entry', 'cancelled=lambda: False, expected_config=...):\n        # Reject busy entry')
        s=rep(s,'    def disconnect(self, confirmed_empty=False, *, task_preflight):','    def disconnect(self, confirmed_empty=False, *, task_preflight, expected_config=...):')
        for anchor in ('            if cancelled():\n                raise RuntimeError(\'Command cancelled before start\')', '            if self.driver is None and self.config is None and not self.uncertain and not self._state_snapshot().command_pending:'):
            s=rep(s,anchor,"            if expected_config is not ... and self.config != expected_config:\n                raise RuntimeError('SUSGRIP session changed before command; submit a new request')\n"+anchor)
        return s
    if rel!='app.py':raise ValueError(rel)
    s=rep(s,'from functools import wraps\n','')
    s=rep(s,'from contextlib import contextmanager, nullcontext','from contextlib import nullcontext')
    s=rep(s,'from robot_controller.hardware_cycle import PickPlaceService, PhysicalTaskLock','from robot_controller.hardware_cycle import PickPlaceService, PhysicalTaskLock, _try_work')
    s=rep(s,OLD_SCOPE, 'ROUTE_CONFLICT = '+repr(ROUTE_CONFLICT)+'\n\n')
    # Existing physical/native controller call paths, previously double-admitted.
    names=('corner_plan','corner_execute','grid_run','grid_cycle','grid_execute','reach_scan','execute_manual_cycle','preview_precision')
    for name in names:
        pattern=r'@reject_busy_command\ndef '+name+r'\([^\n]*\):\n    with task_lock:'
        s,n=re.subn(pattern,lambda m:m.group(0).replace('@reject_busy_command\n','').replace('with task_lock:', 'with _try_work(task_lock, ROUTE_CONFLICT):'),s)
        if n!=1:raise ValueError('Missing explicit physical entry '+name)
    # Note-only operation, serialized with existing data mutations. This does
    # not touch robot motion, survey result generation or authority.
    s=rep(s,'def reach_mark(height,cell,note):\n    with task_lock:', 'def reach_mark(height,cell,note):\n    with vision_lock:')
    a=s.index('def grip_action(action,*args):\n'); b=s.index('def initial_gripper_status():\n',a)
    old=s[a:b]
    for anchor in ("physical_action = action not in ('connect', 'read')",'command_scope()','task_preflight=robot_driver.require_stationary','board_test.clear();corner_test.clear();hover.last_reached=None'):
        if anchor not in old:raise ValueError('Grip callback mismatch: '+anchor)
    s=s[:a]+NEW_GRIP+s[b:]
    s=rep(s,"btn.click(lambda *a:grip_action('move',*a),", "btn.click(grip_move_ui,")
    s=rep(s,"grip_outputs,queue=False).success(reset_grid,None,plan_outputs).then(reset_corner,None,houtputs)","grip_outputs+plan_outputs+houtputs,queue=False)")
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
        if not rel.endswith(('.py','.js')) or rel.startswith(('docs/','_update/')):continue
        raw=changes[rel] if rel in changes else (root/rel).read_bytes()
        if re.search(rb'\b(?:command_scope|reject_busy_command|WORKCELL_BUSY)\b',raw):
            raise ValueError('Residual generic task wrapper or message: '+rel)
        if rel.endswith('.py'):ast.parse(raw.decode('utf-8-sig'),filename=rel)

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
    changes[HISTORY]=('# T10.17 candidate\n\n'+NOTE+'\n').encode('utf-8')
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
    print('Applied narrow generic task admission (partial candidate). Backup:',backup)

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
    backup=root/'_update'/'backup_T10_17'
    try:
        args=sys.argv[1:]
        if args==['--check']: preflight(root); print('Preflight OK; no project file changed.')
        elif args==['--rollback']: rollback(root,backup)
        elif not args: apply(root,backup)
        else: raise ValueError('Use --check, --rollback, or no argument')
    except Exception as e:
        print('STOP:',e,file=sys.stderr);sys.exit(1)

"""T10.18 candidate updater; no hardware activity. Verify pinned GitHub blobs."""
from pathlib import Path
import ast, hashlib, json, os, subprocess, sys, tempfile
from edits import transform_code

BASE='96e105bbfaa761d03c6e0dde72c21db7098a583c'
STABLE='27206b46c60dab9e6e8c384290ec768c32951b1a'
PINS={
    'app.py':'b8e27d3cc1a5f7c7402ff941e7480a30497b5029',
    'robot_controller/work_height.py':'b77fe8d4bd22377337da59a7245e3cd76c5e35b9',
    'robot_controller/pick_place.py':'63cbb08fe65350e084d0db978b19dabcfbb99910',
    'robot_controller/cycle_preflight.py':'0953ae6b1b135ec475fbe1c7ea496324477cb181',
    'AGENTS.md':'1301167009598b0c8017954c46bbddfa2429a1c7',
    'ROADMAP.md':'993d01f59dc99365bfd9898cce2e3bb3382bf1a8',
    'PROJECT_STATE.md':'70c11437f90c2930c1ceb8473f17a76d10b98e5f',
    'ARCHITECTURE.md':'3793aa2b10b73c7033fff1fd0ac6f128def7ca0f',
    'SYSTEM_DESCRIPTION.md':'0e8367b5b8e9ef847d164cb9ac4391f49ec2cf1e',
    'docs/tracking/decisions.md':'e928304a19ad9974f4b4f7128290576a108c358f',
    'docs/tracking/D10_motion_gate_policy.md':'82a37277ecf6768701efdbfbbf84e47a74e2a946',
    'docs/tracking/development_assets.md':'0acb3b446e572c864a6d701f0e0aa2dd5f4d6b78',
    'CHANGELOG.md':'769d9deb0bbc2dc923fc44a13029fcdc73141f33',
}
READ_PINS={
    'robot_controller/hardware_cycle.py':'ed6ca60dfaf0b6c86dc702b9818dc7304a7619cd',
    'robot_controller/ur3e_driver.py':'00ba8d17c81aa0e9a908fa31b3eec61bd6a3630f',
    'robot_controller/gripper_session.py':'8dfca3acd8ec171e96fc608c15e36b7aae802e6b',
    'robot_controller/motion_cycle.py':'85dbd2fa795cb6dc1a76da56d457da0d9e2152e1',
    'robot_controller/adaptive_motion.py':'0b1822bc242231244cb265d5c4979c66ba29ffb8',
    'robot_controller/motion_settings.py':'b8200e6ec09e7482859388e350efcd3a17ccf2c8',
    'robot_controller/route_plan.py':'c51f7ea21b68c7d0d818d9b058e2af725cc0e8d5',
    'robot_controller/grasp_verification.py':'ae6d4a33341a63b398b2369d089c44151b43dc1c',
    'robot_controller/safety_service.py':'fd8dd3ea4cab6d3c9ff20ea0b346c79e1af2c22f',
    'robot_controller/supervised_game.py':'28ae71d796285abbb38cf281b42f8e4424564b80',
    'ui/dashboard.css':'cb5b6e11b83478039a87e9a5588dc1d34ad5441c',
}
NEW='robot_controller/fixed_pick_place_cycle.py'
HISTORY='docs/tracking/history/T10_18/README.md'
NOTE='''## T10.18 — Fixed Base Z separate sequential cycle (candidate; 06/12/2026)
- Base main `96e105bbfaa761d03c6e0dde72c21db7098a583c`; last accepted whole ticket T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`. C02/C03/C08/C10/C11, D10/B05/B07/D13. User requests fixed absolute TCP Base Z 5.75 mm for both grasp and release and a new real-operation tab. New `FixedPickPlaceCycle` implements its own synchronous sequencing using separate UR3eDriver and GripperSession; no import of HardwareCycle, no call of its run/execute_manual/_execute_reviewed, no new connection owner. Reuses existing native path planner, RTDE leg execution and gripper protocol/feedback. The optional preview button exports an unapproved candidate; execution does not require that button, a prior preview token, or a cached preview. The fixed-Z mode does not change the old taught-pose mode, stored teaching, global reporting datum, Home, speed, TCP, force or calibration. Both fixed-mode endpoints are 5.75 mm; release offset zero. The fixed-mode external physical review record has distinct filename and bound policy; existing D10 route/scene/device/stop/feedback checks are preserved. Missing physical review blocks actual commands; no approval is synthesized. Existing app-level task exclusion remains while the old callbacks coexist; this ticket does not deliver arbitrary simultaneous actuation or remove PhysicalTaskLock. Game run still blocked; R01/T12 open; Excel STALE.
- 15/15 focused offline tests passed (direct execution without prior preview, sequence/fault/cancel/admission, fixed-Z constant edit and UI callback checks). Tests use injected device/profile/route adapters and exact edit anchor review, not real hardware. Full matching Development Assets missing; separate focused supplement only. GitHub connector read HEAD; terminal clone failed DNS. Full changed-file compile and pinned caller verification are enforced at local --check; no full Gradio/Windows or physical acceptance, no commit/push, no stable claim.
'''

def blob(raw):
    if raw is None: return None
    return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()

def verify(raw, expected):
    if blob(raw)!=expected and blob(raw.replace(b'\r\n',b'\n'))!=expected:
        raise ValueError('Blob differs; expected '+expected+', got '+str(blob(raw)))

def atomic(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd,name=tempfile.mkstemp(dir=path.parent,prefix='.t1018-')
    try:
        with os.fdopen(fd,'wb') as f: f.write(raw)
        os.replace(name,path)
    finally:
        if os.path.exists(name): os.unlink(name)

def put(path,raw):
    if raw is None: path.unlink(missing_ok=True)
    else: atomic(path,raw)

def transform(rel,s):
    if rel.endswith('.md'):
        if rel=='AGENTS.md':
            anchor='## Nguyên tắc bắt buộc: độc lập vận hành thiết bị\n\n'
            if s.count(anchor)!=1: raise ValueError('AGENTS anchor mismatch')
            s=s.replace(anchor,anchor+'- Đường kiểm tra/chẩn đoán tùy chọn, không bắt buộc bấm trước nút chạy; không dùng kết quả xem trước thay quyền chuyển động thật. Giữ D10 cho tuyến thực, phản hồi và lỗi thiết bị.\n')
        return s.rstrip()+'\n\n'+NOTE
    return transform_code(rel,s)

def preflight(root):
    head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()
    if head!=BASE: raise ValueError('Wrong HEAD: '+head+'; expected '+BASE)
    dirty=subprocess.check_output(['git','status','--porcelain','--untracked-files=no'],cwd=root,text=True)
    if dirty: print('Tracked local changes; all pinned inputs must match:\n'+dirty)
    for rel,expected in {**PINS,**READ_PINS}.items():
        try: verify((root/rel).read_bytes(),expected)
        except Exception as exc: raise ValueError(rel+': '+str(exc)) from exc
    for rel in (NEW,HISTORY):
        if (root/rel).exists(): raise ValueError('New path already exists: '+rel)
    originals={rel:(root/rel).read_bytes() for rel in PINS}
    changes={}
    for rel,raw in originals.items():
        s=transform(rel,raw.decode('utf-8').replace('\r\n','\n'))
        if rel.endswith('.py'): compile(s,rel,'exec')
        if b'\r\n' in raw: s=s.replace('\n','\r\n')
        changes[rel]=s.encode('utf-8')
    changes[NEW]=(Path(__file__).parent/'overlay'/NEW).read_bytes()
    changes[HISTORY]=('# T10.18 candidate\n\n'+NOTE).encode('utf-8')
    tree=ast.parse(changes[NEW].decode('utf-8'),filename=NEW)
    for node in ast.walk(tree):
        if isinstance(node,ast.ImportFrom) and (node.module or '').endswith('hardware_cycle'): raise ValueError('Legacy executor dependency')
        if isinstance(node,ast.Attribute) and node.attr in ('_execute_reviewed','execute_manual'): raise ValueError('Legacy execution call')
    compile(tree,NEW,'exec')
    return originals,changes

def apply(root,backup):
    originals,changes=preflight(root)
    if backup.exists(): raise ValueError('Backup exists: '+str(backup))
    backup.mkdir(parents=True)
    for rel,raw in originals.items(): atomic(backup/'original'/rel,raw)
    manifest={rel:{'before':blob(originals.get(rel)),'after':blob(raw)} for rel,raw in changes.items()}
    atomic(backup/'manifest.json',json.dumps(manifest,indent=2).encode())
    done=[]
    try:
        for rel,raw in changes.items(): put(root/rel,raw);done.append(rel)
    except BaseException:
        for rel in reversed(done): put(root/rel,originals.get(rel))
        raise
    print('T10.18 candidate applied; no hardware commands. Backup:',backup)

def rollback(root,backup):
    manifest=json.loads((backup/'manifest.json').read_text())
    if set(manifest)!=set(PINS)|{NEW,HISTORY}: raise ValueError('Unexpected manifest')
    current={}; originals={}
    for rel,v in manifest.items():
        p=root/rel; current[rel]=p.read_bytes() if p.exists() else None
        if blob(current[rel])!=v['after']: raise ValueError('Changed since update: '+rel)
        if v['before'] is not None:
            originals[rel]=(backup/'original'/rel).read_bytes()
            if blob(originals[rel])!=v['before']: raise ValueError('Backup invalid: '+rel)
    done=[]
    try:
        for rel in manifest: put(root/rel,originals.get(rel));done.append(rel)
    except BaseException:
        for rel in reversed(done): put(root/rel,current[rel])
        raise
    print('Rollback complete; backup retained:',backup)

if __name__=='__main__':
    root=Path(__file__).resolve().parents[1]
    backup=root/'_update'/'backup_T10_18'
    try:
        args=sys.argv[1:]
        if args==['--check']: preflight(root);print('Preflight OK; no project file changed.')
        elif args==['--rollback']: rollback(root,backup)
        elif not args: apply(root,backup)
        else: raise ValueError('Use --check, --rollback, or no argument')
    except Exception as exc: print('STOP:',exc,file=sys.stderr);sys.exit(1)

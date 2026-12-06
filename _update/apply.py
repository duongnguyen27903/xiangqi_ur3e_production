"""T10.19 updater; no hardware activity. Pinned GitHub base and backup/rollback."""
from pathlib import Path
import ast, hashlib, json, os, subprocess, sys, tempfile
from edits import transform_app
BASE='bd179c33bc7ec015b736dd3d1d740b3fc99362e4'
STABLE='27206b46c60dab9e6e8c384290ec768c32951b1a'
CYCLE='robot_controller/fixed_pick_place_cycle.py'
PINS={
    'app.py':'93e4a7a4486836c53bc248849679c405a3f62271',
    CYCLE:'b411fd578202a5a31c953b1c8a4db5c1ab2ca55a',
    'AGENTS.md':'7de2f945e1f9cbecdf6da643abde63d562162e6c',
    'ROADMAP.md':'bd0c72dd8863c7e63b18857c069a369eaf6b168f',
    'PROJECT_STATE.md':'fc7c24321c0eafb8a4d034473ac1e6479191eedc',
    'ARCHITECTURE.md':'c37b182788fc80e9cb0cc3bf3472c59544f670fd',
    'SYSTEM_DESCRIPTION.md':'5f9e36b07c791b1aa8794fb361c0bc29f7b6c1d0',
    'docs/tracking/decisions.md':'c43139d765650d5b3a24da333e91c5b6dbf76041',
    'docs/tracking/D10_motion_gate_policy.md':'4fd16cdd44fc899af6c51e687c08056690c0f34b',
    'docs/tracking/development_assets.md':'e6912661a3cc47a6f83e9e3f7c6ce3c45398d2bc',
    'CHANGELOG.md':'aa3573f35e43ac91b2b388fd8cb0d36b16546bf5',
}
READ_PINS={
    'robot_controller/ur3e_driver.py':'00ba8d17c81aa0e9a908fa31b3eec61bd6a3630f',
    'robot_controller/gripper_session.py':'8dfca3acd8ec171e96fc608c15e36b7aae802e6b',
    'robot_controller/motion_cycle.py':'85dbd2fa795cb6dc1a76da56d457da0d9e2152e1',
    'robot_controller/adaptive_motion.py':'0b1822bc242231244cb265d5c4979c66ba29ffb8',
    'robot_controller/motion_settings.py':'b8200e6ec09e7482859388e350efcd3a17ccf2c8',
    'robot_controller/pose_math.py':'5527d58b14c0b4d77cd7060c0c30fe93ad318b95',
    'robot_controller/route_plan.py':'c51f7ea21b68c7d0d818d9b058e2af725cc0e8d5',
    'robot_controller/planning_context.py':'9075f85b4f465b67ac839dead49811e29f57f1cf',
    'robot_controller/proxy_geometry.py':'947d7d412452b38323e1d71ca27498ad628b7848',
    'robot_controller/work_height.py':'c955ea1e30ad479dbc9dadf778facfbc966b6c88',
    'project_config.py':'0b352f6698570c595c24e57bd3325af721495e6d',
    'vision/base_registration.py':'ce7c16259637569a9023872c9d7630339d8e1304',
    'calibration_identity.py':'c1304fc2271c60d492ac3a3317eb1c8da9e55d56',
    'calibration_store.py':'52bd5ad4b030486d6aa9aee66257725e692b99f7',
}
HISTORY='docs/tracking/history/T10_19/README.md'
NOTE_PATH=Path(__file__).with_name('NOTE.md')
def blob(raw):
    if raw is None: return None
    return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()

def verify(raw, expected):
    if blob(raw)!=expected and blob(raw.replace(b'\r\n',b'\n'))!=expected:
        raise ValueError('Blob differs; expected '+expected+', got '+str(blob(raw)))

def atomic(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd,name=tempfile.mkstemp(dir=path.parent,prefix='.t1019-')
    try:
        with os.fdopen(fd,'wb') as f: f.write(raw)
        os.replace(name,path)
    finally:
        if os.path.exists(name): os.unlink(name)

def put(path,raw):
    if raw is None: path.unlink(missing_ok=True)
    else: atomic(path,raw)

def transform(rel, s):
    if rel=='app.py': return transform_app(s)
    if rel==CYCLE: return (Path(__file__).parent/'overlay'/CYCLE).read_text(encoding='utf-8')
    if rel=='AGENTS.md':
        anchor='## Nguyên tắc bắt buộc: độc lập vận hành thiết bị\n\n'
        if s.count(anchor)!=1:raise ValueError('AGENTS anchor mismatch')
        s=s.replace(anchor,anchor+'- Chu trình tab 08 viết riêng; không dùng PickPlace, HardwareCycle, cycle_preflight, SafetyService, taught.json hoặc reviewed_routes cũ. Dùng thuật toán đường đi và driver thiết bị, dữ liệu tọa độ bàn. Không tự tạo bằng chứng vật lý.\n')
    return s.rstrip()+'\n\n'+NOTE_PATH.read_text(encoding='utf-8')

def audit_cycle(code):
    tree=ast.parse(code,filename=CYCLE)
    banned={'hardware_cycle','pick_place','cycle_preflight','safety_service','grasp_verification','supervised_game'}
    for node in ast.walk(tree):
        names=([node.module or '']+[x.name for x in node.names]) if isinstance(node,ast.ImportFrom) else [x.name for x in node.names] if isinstance(node,ast.Import) else []
        if any(set(name.split('.'))&banned for name in names):raise ValueError('Legacy workflow dependency')
    for term in ('reviewed_routes','taught.json','PhysicalTaskLock','self.pp'):
        if term in code:raise ValueError('Legacy dependency: '+term)
    compile(tree,CYCLE,'exec')

def preflight(root):
    head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()
    if head!=BASE:raise ValueError('Wrong HEAD: '+head+'; expected '+BASE)
    for rel,expected in {**PINS,**READ_PINS}.items():
        try:verify((root/rel).read_bytes(),expected)
        except Exception as exc:raise ValueError(rel+': '+str(exc)) from exc
    if (root/HISTORY).exists():raise ValueError('History already exists: '+HISTORY)
    originals={rel:(root/rel).read_bytes() for rel in PINS};changes={}
    for rel,raw in originals.items():
        s=transform(rel,raw.decode('utf-8').replace('\r\n','\n'))
        if rel.endswith('.py'):compile(s,rel,'exec')
        if rel==CYCLE:audit_cycle(s)
        if b'\r\n' in raw:s=s.replace('\n','\r\n')
        changes[rel]=s.encode('utf-8')
    changes[HISTORY]=('# T10.19 candidate\n\n'+NOTE_PATH.read_text(encoding='utf-8')).encode('utf-8')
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
    print('T10.19 candidate applied; no hardware commands. Backup:',backup)

def rollback(root,backup):
    manifest=json.loads((backup/'manifest.json').read_text())
    if set(manifest)!=set(PINS)|{HISTORY}: raise ValueError('Unexpected manifest')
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
    backup=root/'_update'/'backup_T10_19'
    try:
        args=sys.argv[1:]
        if args==['--check']: preflight(root);print('Preflight OK; no project file changed.')
        elif args==['--rollback']: rollback(root,backup)
        elif not args: apply(root,backup)
        else: raise ValueError('Use --check, --rollback, or no argument')
    except Exception as exc: print('STOP:',exc,file=sys.stderr);sys.exit(1)

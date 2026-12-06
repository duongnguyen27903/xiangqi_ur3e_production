"""T10.15: read-only gripper connection independent of physical-task scope."""
from pathlib import Path
import ast, hashlib, json, os, re, subprocess, sys, tempfile
BASE='6005bd00c104a3fe3e4bb3d18ad779394514668b'
PINS={'app.py': '638bc525f352218ab3920f96f92b6a85ef6cd910', 'AGENTS.md': 'a29e6da9a767ff7c1690a854bed74b0c55ca1295', 'ROADMAP.md': '745b1e33a3d09233b9efd93585335e1572e6508a', 'PROJECT_STATE.md': '4944c338ebc86f4d060827b517f81e727380de67', 'ARCHITECTURE.md': 'dfc34b58c3f97c91dee31fc4a41f96f01e251a8c', 'SYSTEM_DESCRIPTION.md': '4a765efaa2cfa54c3367f8f6b811516b79b1fc21', 'docs/tracking/decisions.md': '4b3a0af2cffe8fbb5ef804cb0a0a7042733006a7', 'docs/tracking/D10_motion_gate_policy.md': '157133253243954fed4fff3e43829cf02acfc4cc', 'docs/tracking/development_assets.md': '5603c551e0b89d75aea64e91e5dbbe9d49be1a1b', 'CHANGELOG.md': '93d070b7d92816433462107b80885c4c75311ae0'}
READ_PINS={'robot_controller/hardware_cycle.py': '36360355d787859a0504d4f9c2bbf12c3f0c9a14', 'robot_controller/gripper_session.py': 'b61c9c70ec4a6b3a6096ff2fcf2f6d3a7d21b8a2', 'robot_controller/ur3e_driver.py': '65a301cac7269e889a790fcaca66f55a930b8430', 'robot_controller/supervised_game.py': '28ae71d796285abbb38cf281b42f8e4424564b80', 'susgrip_control/controller.py': 'e217b8e6a8f08374978ca657f2402d1cd7e06f27'}
HISTORY="docs/tracking/history/T10_15/README.md"
NOTE='## T10.15 — Independent read-only SUSGRIP connection (candidate; 06/12/2026)\n- Base main `6005bd00c104a3fe3e4bb3d18ad779394514668b` (T10.14); last accepted T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`. C02/C03/C08/C10/C11, D10/B02/B05/B07/D13. Fix screenshot error at app.grip_action: connect/read no longer enter command_scope or game reservation check. Existing SUSGRIP local operation/serial locks and connection/acknowledgement validation still apply. Initial auto-connect unchanged. Move/disconnect retain workcell exclusion, game pending/active guard, stationary/STOPPED and all existing feedback/route checks. Distinguish WORKCELL_BUSY from device BUSY in command_scope. No physical command during a conflicting workcell task; no queue, auto retry, motion changes or new module. Arm RTDE Control/native queries remain coordinated because they open the control program. Camera epoch and cycle unchanged. R01/T12 open; game run remains blocked. Excel STALE.\n- 15/15 focused offline tests passed (13 callback scenarios, 2 updater anchor/blob checks). Tests use the inspected callback excerpt and injected devices/lock; no whole-app execution or physical tests. GitHub connector verified HEAD and source anchors; full app compile and blob pin enforcement at local --check. Terminal clone DNS unavailable. Full matching Development Assets missing; offline supplement only. No auto commit/push or stable claim. Historical _update overlay not removed.'
def rep(s,old,new,n=1):
    if s.count(old)!=n: raise ValueError('Unexpected anchor count '+str(s.count(old))+': '+repr(old[:100]))
    return s.replace(old,new)

def transform(rel,s):
    if rel.endswith('.md'):
        return s.rstrip()+'\n\n'+NOTE+'\n'
    if rel!='app.py': raise ValueError(rel)
    s=rep(s,"raise gr.Error('BUSY: tác vụ vật lý đang chạy. Lệnh chưa được nhận; gọi lại khi rảnh.')", "raise gr.Error('WORKCELL_BUSY: Ô làm việc đang thực hiện tác vụ vật lý. Chưa nhận lệnh mới; không phải trạng thái bận của riêng thiết bị.')")
    s=rep(s,"    with (nullcontext() if action=='read' else command_scope()):\n        try:\n            if action != 'read' and game_bridge.reserved():", "    # Connection only reads device registers; do not acquire a physical-task lock.\n    # Move/disconnect retain workcell exclusion and verified task boundaries.\n    physical_action = action not in ('connect', 'read')\n    with (command_scope() if physical_action else nullcontext()):\n        try:\n            if physical_action and game_bridge.reserved():")
    return s

def git_blob(raw):
    return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()


def verify(raw,expected):
    if expected is None or (git_blob(raw)!=expected and git_blob(raw.replace(b'\r\n',b'\n'))!=expected):
        raise ValueError('Git blob differs: expected '+str(expected)+', actual '+git_blob(raw))


def atomic(path,raw):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(dir=path.parent,prefix='.t1015-')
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
        if raw is not None and re.search(rb'\b(?:ResourceManager|resource_manager|work_lock)\b',raw):
            raise ValueError('Residual runtime reference: '+rel)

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
    changes[HISTORY]=('# T10.15 candidate\n\n'+NOTE+'\n').encode('utf-8')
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
    print('Applied independent read-only SUSGRIP connection. Backup:',backup)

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
    backup=root/'_update'/'backup_T10_15'
    try:
        args=sys.argv[1:]
        if args==['--check']: preflight(root); print('Preflight OK; no project file changed.')
        elif args==['--rollback']: rollback(root,backup)
        elif not args: apply(root,backup)
        else: raise ValueError('Use --check, --rollback, or no argument')
    except Exception as e:
        print('STOP:',e,file=sys.stderr);sys.exit(1)

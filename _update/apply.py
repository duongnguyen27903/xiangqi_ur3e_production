"""T10.14: one SUSGRIP state owner; preserve device feedback and task coordination."""
from pathlib import Path
import ast, hashlib, json, os, re, subprocess, sys, tempfile
BASE='988d02ead4aaca86ca9edbba5af75d817d9bba53'
PINS={'robot_controller/gripper_session.py': 'ba264a273547279e6a778786fb104d96a1e4bb56', 'robot_controller/resource_manager.py': '3a6102e198ec90ca1fd814124b3918e7ba207dc2', 'robot_controller/hardware_cycle.py': '5c759245752a1a964d6d239281e09aafcd0a6f54', 'AGENTS.md': '7d28a480450a8a81e7ebe82ca729e5b75cfc3a4c', 'ROADMAP.md': '7122d92ca763b26e6ecc08069bf1d1f742800663', 'PROJECT_STATE.md': 'e51b72668c3036637d73c2c92d74263c58cdf838', 'ARCHITECTURE.md': '2e00eecad1fce797aac5b4e4c579d90518a0112b', 'SYSTEM_DESCRIPTION.md': '5bca2ad13cedf9308edf9e65b9527ddd1757a2c5', 'CHANGELOG.md': 'b9b94fc1a5b13c6d0bf8b71f14f48e5dd5113118', 'docs/tracking/decisions.md': 'd90b79a45f81244771d2b082f0959aec20bf28a0', 'docs/tracking/D10_motion_gate_policy.md': 'f697173db1cb94aaad7f9d96634f5a8ad1972ff8', 'docs/tracking/development_assets.md': 'a7879e08b6dbd06a6664dc9b6e1a542375b7c2cd'}
READ_PINS={'app.py': '638bc525f352218ab3920f96f92b6a85ef6cd910', 'robot_controller/ur3e_driver.py': '65a301cac7269e889a790fcaca66f55a930b8430', 'robot_controller/supervised_game.py': '28ae71d796285abbb38cf281b42f8e4424564b80', 'susgrip_control/controller.py': 'e217b8e6a8f08374978ca657f2402d1cd7e06f27'}
HISTORY="docs/tracking/history/T10_14/README.md"
REMOVED="robot_controller/resource_manager.py"
NOTE='## T10.14 — Single SUSGRIP state owner (candidate; 06/12/2026)\n- Base main `988d02ead4aaca86ca9edbba5af75d817d9bba53` (T10.13); last accepted T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`. C02/C03/C08/C10/C11; D10/B02/B05/B07/D13. Move immutable GripperState and its acknowledged-command transitions into GripperSession; remove injected resources parameter and redundant per-record registration, delete production resource_manager.py. Keep one private nonwaiting lock helper per existing consuming module; no new module or shared lock. HardwareCycle keeps task-level coordination unchanged. All public feedback and connection/uncertainty behavior retained, no new status enum or UI/config change. Low-level Modbus and UR3e untouched. No route promotion, game run still blocked, R01/T12 open. Excel STALE.\n- 28/28 focused offline tests pass (21 state/device tests, 7 updater tests). Initial local test run exposed a state-field/method name collision; fixed, full focused rerun passed. Three exact current blobs verified; hardware_cycle edit anchors checked on current GitHub; full changed-file compile and tracked Python/JS audit enforced at local preflight.. GitHub connector verified current blobs; terminal clone DNS unavailable. Full matching Development Assets missing; focused offline supplement only. No Windows, full app or hardware validation; no commit/push or stable claim. Historical _update overlays not removed; user can untrack staging separately.'
HELPER='@contextmanager\ndef _try_work(lock, message=\'BUSY: coordinated operation in progress; no command queued\'):\n    """Nonwaiting admission; the caller must explicitly submit a new request."""\n    if not lock.acquire(blocking=False):\n        raise RuntimeError(message)\n    try:\n        yield\n    finally:\n        lock.release()\n\n\n'
STATE='@dataclass(frozen=True)\nclass GripperState:\n    config: Optional[Tuple[str, str, int, int]] = None\n    uncertain: bool = False\n    command_pending: bool = False\n\n\n'
METHODS='    def _state_snapshot(self):\n        with self._state_lock:\n            return self._gripper_state\n\n    def _connected(self, config):\n        with self._state_lock:\n            if self._gripper_state.config is not None:\n                raise RuntimeError(\'Gripper session already connected\')\n            self._gripper_state = replace(self._gripper_state, config=tuple(config))\n\n    def _command_started(self):\n        with self._state_lock:\n            state = self._gripper_state\n            if state.config is None or state.config[0] != \'hardware\' or state.uncertain:\n                raise RuntimeError(\'No verified hardware session available for a new command\')\n            self._gripper_state = replace(state, uncertain=True, command_pending=True)\n\n    def _command_acknowledged(self):\n        with self._state_lock:\n            state = self._gripper_state\n            if not state.command_pending:\n                raise RuntimeError(\'No pending hardware command to acknowledge\')\n            self._gripper_state = replace(state, uncertain=False, command_pending=False)\n\n    def _mark_uncertain(self):\n        """A failed hardware operation is not evidence of a safe release."""\n        with self._state_lock:\n            self._gripper_state = replace(self._gripper_state, uncertain=True, command_pending=False)\n\n    def _disconnected(self, *, verified):\n        with self._state_lock:\n            # Only the existing verified disconnect path clears uncertainty.\n            state = self._gripper_state\n            hardware = state.config is not None and state.config[0] == \'hardware\'\n            self._gripper_state = GripperState(uncertain=(not verified and (state.uncertain or hardware)))\n'
def rep(s,old,new,n=1):
    if s.count(old)!=n: raise ValueError('Unexpected anchor count '+str(s.count(old))+': '+repr(old[:100]))
    return s.replace(old,new)



def transform(rel,s):
    if rel==REMOVED:
        return None
    if rel=='robot_controller/gripper_session.py':
        s=rep(s,'from robot_controller.resource_manager import ResourceManager, try_work\n','from dataclasses import dataclass, replace\nfrom typing import Optional, Tuple\n')
        s=rep(s,'class GripperSession:',HELPER+STATE+'class GripperSession:')
        s=rep(s,'def __init__(self, stationary, factory=GripperController, *, resources=None):','def __init__(self, stationary, factory=GripperController):')
        s=rep(s,'        self.resources = resources if resources is not None else ResourceManager()\n','        self._state_lock = Lock()\n        self._gripper_state = GripperState()\n')
        s=rep(s,'        self.resources.bind_gripper()\n','')
        s=rep(s,'    @property\n    def busy(self):',METHODS+'\n    @property\n    def busy(self):')
        for n,count in [('gripper_state',7),('connected',1),('command_started',1),('command_acknowledged',1),('mark_uncertain',4),('disconnected',2)]:
            s=rep(s,'self.resources.'+n+'(', 'self._'+('state_snapshot' if n=='gripper_state' else n)+'(',count)
        s=rep(s,'with try_work(', 'with _try_work(',3)
        s=rep(s,', try_work(self.lock,', ', _try_work(self.lock,',1)
    elif rel=='robot_controller/hardware_cycle.py':
        s=rep(s,'from robot_controller.resource_manager import try_work\n','')
        s=rep(s,'class PhysicalTaskLock:',HELPER+'class PhysicalTaskLock:')
        s=rep(s,'with try_work(self.task_lock)', 'with _try_work(self.task_lock)',3)
    elif rel.endswith('.md'):
        return s.rstrip()+'\n\n'+NOTE+'\n'
    else: raise ValueError(rel)
    if re.search(r'\b(?:ResourceManager|resource_manager|resources)\b',s):
        raise ValueError('Residual resource manager dependency: '+rel)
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
    changes[HISTORY]=('# T10.14 candidate\n\n'+NOTE+'\n').encode('utf-8')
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
    print('Applied single SUSGRIP state owner; resource_manager.py removed. Backup:',backup)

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
    backup=root/'_update'/'backup_T10_14'
    try:
        args=sys.argv[1:]
        if args==['--check']: preflight(root); print('Preflight OK; no project file changed.')
        elif args==['--rollback']: rollback(root,backup)
        elif not args: apply(root,backup)
        else: raise ValueError('Use --check, --rollback, or no argument')
    except Exception as e:
        print('STOP:',e,file=sys.stderr);sys.exit(1)

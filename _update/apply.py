"""T10.09: separate game protocol state from device commands; preserve physical admission."""
from pathlib import Path
import hashlib,json,os,subprocess,sys,tempfile
BASE='149f45c6df13473b2467efda2c6ec43fb976d24a'
PINS={
 'robot_controller/resource_manager.py':'bac46f4c6c32574519c53bbae95487df1f6a60cb',
 'robot_controller/supervised_game.py':'4f9b4139b7a985609af608fec0ab59731f3022e5',
 'robot_controller/gripper_session.py':'fff2edb22058151e711bee0f29642d64875a67e7',
 'robot_controller/hardware_cycle.py':'52e04a6752be8602ffae56b25bc9b2e493f72072',
 'robot_controller/safety_service.py':'cf51c1af23e74cc830e5db4f11f38948f904b121',
 'robot_controller/ur3e_driver.py':'f23ff264239299ae8ab3ec6182b21c47d750e092',
 'app.py':'74a0674b65db949bd20e89f501a8df12286677ae',
 'AGENTS.md':'daffdc9dfff21c62f695dfaeef1c7c3e4169eb17',
 'ROADMAP.md':'f7ed19812caf095feee176ac31187b8f923d9a62',
 'PROJECT_STATE.md':'1befbde046b4c46b0b7c86f46abbe11fdb49e7bf',
 'ARCHITECTURE.md':'b58643c4d37689c79c31a18c79e774c89a574e6f',
 'SYSTEM_DESCRIPTION.md':'55fc68e1a2d0bcb8321da730c36751a7b53443fa',
 'CHANGELOG.md':'f4722556adbea09dc0c22a6f5602e3500b6b3cdf',
 'docs/tracking/decisions.md':'716549fecab5d93a5887ee3d1ec485478d305f42',
 'docs/tracking/D10_motion_gate_policy.md':'9564ffeca6b312df03c55db22a0ed5d2cce90d9c',
 'docs/tracking/development_assets.md':'4e3162cd627f4f397a5458d37591b17e5001f9ea',
}
READ_PINS={
 'robot_controller/cycle_preflight.py':'0953ae6b1b135ec475fbe1c7ea496324477cb181',
 'robot_controller/pick_place.py':'719f5bdfc8f623086811308d37047e25081bd6df',
 'robot_controller/motion_cycle.py':'85dbd2fa795cb6dc1a76da56d457da0d9e2152e1',
 'robot_controller/game_cycle.py':'3c7e6d922c15cf32f858550e283b315a4d559d5c',
 'robot_controller/registration_hover.py':'0cd1678f601efc99b956afde98ee422f5752459c',
 'robot_controller/system_status.py':'25c618f4a43d862c3357bc18d0b8caec14e7cf47',
 'server/game_manager.js':'bae7cff227c379094504d4ffc1d5e310048272f5',
}
HISTORY='docs/tracking/history/T10_09/README.md'
NOTE='''## T10.09 — Tách quyền game khỏi API thiết bị (partial candidate; 06/12/2026)
- Base main `149f45c6df13473b2467efda2c6ec43fb976d24a` (T10.08); last accepted whole ticket T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`. C02/C03/C08/C10/C11, D10/B02/B05, D13. User requests caller-independent execution when idle. Remove GameState and game owner from ResourceManager; move ARM/active protocol state to SupervisedGameBridge. Gripper state is acknowledgement/configuration, not caller ownership. Retain one registered GripperSession per ResourceManager without an owner token. API `GripperSession.move`, `PickPlaceService.run`/`_execute_reviewed`, `SafetyService` no longer take game_owner. Cancellation is a generic callback. No change to task ID/revision, freshness, ARM handshake, pending/active UI policy, local supervision, cancel on disconnect, physical verification, or game run stub. Game state no longer used for initial read-only auto-connect.
- UR3eDriver.control and GripperSession.move directly use existing shared work_lock, nonblocking entry returns BUSY on another thread's operation; driver receive/read remains independent. Reentrant entry supports existing cycle holding work_lock. App still serializes outer callbacks; this is not an independent-device parallel scheduler or guaranteed nonblocking UI. Driver remote/STOPPED/TCP checks and gripper acknowledgement, uncertain, stationary, device feedback retained. No retry, no fault clear, no startup tests, no new module or physical settings. B02 connected-gripper interlock for independent empty-tool arm/planning paths remains: READY does not establish empty/loaded geometry. Do not promote preview to execution. T10.07 manual path still requires commissioned route evidence; game remains blocked; R01/T12 and B02 open. No physical acceptance. Excel STALE.
- 32/32 focused offline tests pass (14 gripper/registration/acknowledgement tests, 5 arm/control tests, 9 bridge protocol tests and 4 updater tests). Four full modules reconstructed from current GitHub, verified against exact blobs and compiled/imported with injected adapters. Other runtime edit anchors checked against current GitHub; full source compile at apply, not a full running application test. Caller audit covered the relevant runtime files, not a complete repo-wide automated scan (tool call limit). Full matching Development Assets unavailable; focused supplement only. No Windows/full runtime/real hardware acceptance, no commit/push. Updater checks HEAD and relevant blobs, preserves local data, backs up and supports guarded rollback.'''

def rep(s,old,new,n=1):
    if s.count(old)!=n: raise ValueError('Unexpected anchor count '+str(s.count(old))+': '+repr(old[:100]))
    return s.replace(old,new)

def transform(rel,s):
    if rel=='robot_controller/resource_manager.py':
        s=rep(s,s[:s.index('from dataclasses')], '"""Shared I/O lock and SUSGRIP command acknowledgement, not game ownership."""\n')
        a=s.index('@dataclass(frozen=True)\nclass GameState:'); b=s.index('    def gripper_state(self):',a)
        s=s[:a]+'''class ResourceManager:
    """One shared I/O lock and one gripper connection record; no game state."""
    def __init__(self, *, work_lock=None):
        self.work_lock = RLock() if work_lock is None else work_lock
        self._gripper_registered = False
        self._gripper_state = GripperState()

    def bind_gripper(self):
        # Prevent duplicate drivers for the same connection record, not caller authorization.
        with self.work_lock:
            if self._gripper_registered:
                raise RuntimeError('Gripper driver already registered')
            self._gripper_registered = True

'''+s[b:]
        s=rep(s,'    def connected(self, owner, config):','    def connected(self, config):')
        for name in ('command_started','command_acknowledged','mark_uncertain'):
            s=rep(s,f'    def {name}(self, owner):',f'    def {name}(self):')
        s=rep(s,'    def disconnected(self, owner, *, verified):','    def disconnected(self, *, verified):')
        s=rep(s,'            self._require_owner(owner)\n','',5)
        return s
    if rel=='robot_controller/supervised_game.py':
        s=rep(s,'Single-owner, supervised game bridge.','Supervised game protocol bridge.')
        s=rep(s,'        self._game_owner = self.resources.bind_game()','        self._armed = False\n        self._active = False')
        s=rep(s,'        return self.resources.game_state().armed','        with self.lock:\n            return self._armed')
        s=rep(s,'        return self.resources.game_state().active','        with self.lock:\n            return self._active')
        s=rep(s,'        self.resources.revoke_game(self._game_owner)','        self._armed = False')
        s=rep(s,'                            self.resources.arm_game(self._game_owner)','                            self._armed = True')
        s=rep(s,'                self.resources.begin_game_cycle(self._game_owner)','                if self._active:\n                    return \'Task đang chạy.\', {}, False, \'\'\n                self._active = True')
        s=rep(s,',game_owner=self._game_owner','')
        s=rep(s,'                        self.resources.finish_game_cycle(self._game_owner)','                        self._active = False')
        return s
    if rel=='robot_controller/gripper_session.py':
        s=rep(s,'        self._owner = self.resources.bind_gripper()','        self.resources.bind_gripper()')
        s=rep(s,'            self.resources.require_cycle_access()\n','',2)
        s=rep(s,'            if self.resources.game_state().reserved:\n                return\n','')
        s=rep(s,'    def move(self, target, *, confirmed, speed=None, force=None, publishing=False, game_owner=None):\n        with self.lock:\n            self.resources.require_cycle_access(game_owner)', '''    def move(self, target, *, confirmed, speed=None, force=None, publishing=False, cancelled=lambda: False):
        # Direct callers do not queue a stale command behind another thread's task.
        if not self.lock.acquire(blocking=False):
            raise RuntimeError('BUSY: device operation already running')
        try:
            if cancelled():
                raise RuntimeError('Command cancelled before start')''')
        s=rep(s,'            try:\n                if hardware: self.resources.command_started(self._owner)', '''            if cancelled():
                raise RuntimeError('Command cancelled before write')
            try:
                if hardware: self.resources.command_started()''')
        s=rep(s,'self.resources.connected(self._owner, ','self.resources.connected(')
        s=rep(s,'self.resources.command_acknowledged(self._owner)','self.resources.command_acknowledged()')
        s=rep(s,'self.resources.mark_uncertain(self._owner)','self.resources.mark_uncertain()',4)
        s=rep(s,'self.resources.disconnected(self._owner, verified=','self.resources.disconnected(verified=',2)
        s=rep(s,'                raise\n\n    def disconnect(self, confirmed_empty=False):','                raise\n        finally:\n            self.lock.release()\n\n    def disconnect(self, confirmed_empty=False):')
        return s
    if rel=='robot_controller/safety_service.py':
        s=rep(s,"    def check_request(resources, game_owner, cancelled, confirmed, publishing):\n        if resources is not None:\n            resources.require_cycle_access(game_owner)\n        elif game_owner is not None:\n            raise RuntimeError('Game cycle requires a shared ResourceManager')\n        if cancelled(): raise RuntimeError('Game task cancelled before start')", "    def check_request(cancelled, confirmed, publishing):\n        if cancelled(): raise RuntimeError('Task cancelled before start')")
        s=rep(s,'def admit(resources, game_owner, cancelled, confirmed, publishing, review_route):','def admit(cancelled, confirmed, publishing, review_route):')
        return rep(s,'SafetyService.check_request(resources, game_owner, cancelled, confirmed, publishing)','SafetyService.check_request(cancelled, confirmed, publishing)')
    if rel=='robot_controller/hardware_cycle.py':
        s=rep(s,'            if self.resources is not None: self.resources.require_cycle_access()\n','')
        s=rep(s,', game_owner=None, candidate=None',', candidate=None',2)
        s=rep(s,'SafetyService.check_request(self.resources, game_owner, cancelled, confirmed, publishing)','SafetyService.check_request(cancelled, confirmed, publishing)')
        s=rep(s,'SafetyService.admit(self.resources, game_owner, cancelled, confirmed, publishing, review_route)','SafetyService.admit(cancelled, confirmed, publishing, review_route)')
        s=rep(s,"                    if candidate is not None or game_owner is not None:\n                        raise ValueError('Prepared manual route cannot be combined with another route/game')","                    if candidate is not None:\n                        raise ValueError('Prepared route cannot be combined with another route')")
        s=rep(s,"                    if self.resources is not None:\n                        self.resources.require_cycle_access(game_owner)\n                    if cancelled(): raise RuntimeError('Game task cancelled: '+phase)","                    if cancelled(): raise RuntimeError('Task cancelled: '+phase)")
        s=rep(s,"                    if self.resources is None:\n                        info = grip.move(target, confirmed=confirmed, publishing=publishing)\n                    else:\n                        info = grip.move(target, confirmed=confirmed, publishing=publishing, game_owner=game_owner)","                    info = grip.move(target, confirmed=confirmed, publishing=publishing, cancelled=cancelled)")
        s=rep(s,'        """Retain the implemented executor, unwired; requires real review at call time.','        """Execute a reviewed route; requires real review at call time.')
        return s
    if rel=='robot_controller/ur3e_driver.py':
        s=rep(s,'from pathlib import Path','from pathlib import Path\nfrom threading import RLock')
        s=rep(s,'    def __init__(self, root):\n        self.root = Path(root)','    def __init__(self, root, *, work_lock=None):\n        self.root = Path(root)\n        self.work_lock = RLock() if work_lock is None else work_lock')
        a=s.index('    def control(self,ip):\n'); b=s.index('\n\n    @staticmethod',a)
        body=s[a:b].splitlines()[1:]; body=[line for line in body if line.strip()]
        new='    def control(self,ip):\n        if not self.work_lock.acquire(blocking=False):\n            raise RuntimeError(\'BUSY: device operation already running\')\n        try:\n'+'\n'.join('    '+line for line in body)+'\n        finally:\n            self.work_lock.release()\n'
        return s[:a]+new+s[b:]
    if rel=='app.py':
        return rep(s,'robot_driver = UR3eDriver(ROOT)','robot_driver = UR3eDriver(ROOT, work_lock=work_lock)')
    if rel not in PINS or not rel.endswith('.md'): raise ValueError('Unexpected target '+rel)
    return s.rstrip('\n')+'\n\n'+NOTE+'\n'

def git_blob(raw):
    return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()


def verify(raw,expected):
    if expected is None or (git_blob(raw)!=expected and git_blob(raw.replace(b'\r\n',b'\n'))!=expected):
        raise ValueError('Git blob differs: expected '+str(expected)+', actual '+git_blob(raw))


def atomic(path,raw):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(dir=path.parent,prefix='.t1009-')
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
    changes[HISTORY]=('# T10.09 candidate\n\n'+NOTE+'\n').encode('utf-8')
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
    print('Applied source-neutral device APIs. Existing physical guards retained. Backup:',backup)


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
    backup=root/'_update'/'backup_T10_09'
    try:
        args=sys.argv[1:]
        if args==['--check']: preflight(root); print('Preflight OK; no project file changed.')
        elif args==['--rollback']: rollback(root,backup)
        elif not args: apply(root,backup)
        else: raise ValueError('Use --check, --rollback, or no argument')
    except Exception as e:
        print('STOP:',e,file=sys.stderr);sys.exit(1)

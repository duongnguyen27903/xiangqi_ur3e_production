"""T10.08: scope game reservation to a pending/active task, not an idle match."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import tempfile

BASE = '348dd6bb8562acfb5161bfb9ad406c1b9f557349'
PINS = {
    'robot_controller/resource_manager.py': '124358783847ac49a3522a562a32eb21a4573aa2',
    'robot_controller/supervised_game.py': 'e142cbc2cb6501b28091a9ef9d7b078c4f2c28d8',
    'app.py': 'd027a1241728db9a5df6a68055b87f624bc56d13',
    'AGENTS.md': '40d7ee5a29511bf095c801dd0b87985ce0e0a129',
    'ROADMAP.md': '16107ea378223ddfb79a3a71b7be1a2545169304',
    'PROJECT_STATE.md': '13835dec58673903a6e8bd069fe754543ab04899',
    'ARCHITECTURE.md': 'fc7835411e744e78c9bae1dedd1c80f3bb07d5b1',
    'SYSTEM_DESCRIPTION.md': 'a34a614aa29d06bbbc0e298422369724eaf54480',
    'CHANGELOG.md': 'cced15f56d9ad65bcb3c0076203ae19b9875d27e',
    'docs/tracking/decisions.md': '4449c9b64980f0b0f6aba444fce39c993e4f1056',
    'docs/tracking/D10_motion_gate_policy.md': 'c2a1bc4bdc187821ea6570951c6425b5472eb9c7',
    'docs/tracking/development_assets.md': 'de5619df74dd63c4f88f9e2abd4d9d4bc2c1469c',
}
READ_PINS = {
    'robot_controller/gripper_session.py': 'fff2edb22058151e711bee0f29642d64875a67e7',
    'robot_controller/safety_service.py': 'cf51c1af23e74cc830e5db4f11f38948f904b121',
    'robot_controller/hardware_cycle.py': '52e04a6752be8602ffae56b25bc9b2e493f72072',
    'robot_controller/cycle_preflight.py': '0953ae6b1b135ec475fbe1c7ea496324477cb181',
    'robot_controller/pick_place.py': '719f5bdfc8f623086811308d37047e25081bd6df',
    'robot_controller/ur3e_driver.py': 'f23ff264239299ae8ab3ec6182b21c47d750e092',
    'robot_controller/motion_cycle.py': '85dbd2fa795cb6dc1a76da56d457da0d9e2152e1',
    'server/game_manager.js': 'bae7cff227c379094504d4ffc1d5e310048272f5',
}
HISTORY = 'docs/tracking/history/T10_08/README.md'
NOTE = '''## T10.08 — Thu hẹp quyền giữ thiết bị theo tác vụ (candidate; 06/12/2026)
- Base GitHub main `348dd6bb8562acfb5161bfb9ad406c1b9f557349` (T10.07); last accepted whole ticket T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`. User states one operator and Game Server as the production command source; C02/C03/C08/C10, D10/B05, D13: supersede only the idle-match device reservation policy. ARM remains a game protocol permission, not a reservation of an idle device or a connection lease. `GameState.reserved` now means active cycle only; `SupervisedGameBridge.reserved()` also covers an existing pending task. Existing owner tokens remain internal to task admission/cancellation and gripper acknowledgement. Shared work_lock still serializes device I/O and manual operations. UI remains available for actual commissioning; no new command source or automatic task start.
- `app.py`: update messages to describe pending/active tasks rather than requiring DISARM of an idle match. The T10.07 manual-cycle callback checks the existing pending/active game guard before execution. Initial read-only SUSGRIP connection can now occur during an armed idle match, still subject to the existing work_lock, initial-only retry and uncertain/pending guards. Existing task ID/revision and fresh board validation, ARM/ACK, cancellation, publishing, confirmation, start/end/route checks, command feedback and stop behavior retained. A game task arriving during a manual operation cannot start device I/O until work_lock is released; fresh task observations remain mandatory. No changes to physical route authority, B02 connected-gripper interlock for independent arm operations, device drivers, configuration, teaching, camera algorithms, motion speed, TCP or Home. No new execution permission for unverified routes; T10.07 manual path still needs commissioned evidence; game `run()` still blocked, R01/T12 open.
- 24/24 focused offline tests pass: 8 resource state/lock, 9 bridge protocol/state with injected adapters, 2 manual callback on an exact excerpt plus synthetic app anchors, 5 updater tests. Full resource_manager.py and supervised_game.py were reconstructed from current GitHub and verified against exact blobs. Full app.py edit anchors were individually checked against current GitHub; full-file compile occurs at apply, not tested as a running UI. Full matching Development Assets unavailable; separate focused supplement only. Windows/full runtime/real hardware untested. Terminal GitHub DNS failed; source via connector; base blob/HEAD preflight, compile at apply, backup/rollback. No auto commit/push. Excel STALE.'''


def replace_exact(s, old, new, count=1):
    if s.count(old) != count:
        raise ValueError('Unexpected edit anchor count: '+repr(old[:120]))
    return s.replace(old,new)


def transform(rel,s):
    if rel == 'robot_controller/resource_manager.py':
        s=replace_exact(s,'T03 phase 4: reserve the device pair for a game session separately from connection.',
                       'T10.08: reserve device I/O for an active game task, not an armed idle match.')
        s=replace_exact(s,'        return self.armed or self.active','        # ARM is game protocol readiness, not an idle-device reservation.\n        return self.active')
        s=replace_exact(s,'        # Serialize admission with manual operations; caller performs preflight.',
                       '        # Serialize the protocol handshake; do not reserve idle devices.')
        s=replace_exact(s,"raise RuntimeError('DISARM game trước khi thao tác thiết bị thủ công.')",
                       "raise RuntimeError('Chu trình game đang thực thi; không chen lệnh thủ công.')")
        return s
    if rel == 'robot_controller/supervised_game.py':
        s=replace_exact(s,'                # ARM reserves a game session, not RTDEControl. Never queue ARM\n                # behind a long manual operation on the WebSocket receive thread.',
                       '                # ARM permits future game tasks, not idle-device reservation.\n                # Never queue ARM behind a long operation on the WS thread.')
        s=replace_exact(s,'    def reserved(self):\n        with self.lock:\n            return self.resources.game_state().reserved or self.pending is not None',
                       '    def reserved(self):\n        """Pending or active game task, never an idle armed match."""\n        with self.lock:\n            return self.active or self.pending is not None')
        return s
    if rel == 'app.py':
        pairs=[
            ('DISARM game trước khi khóa lại camera.','Game có tác vụ đang chờ hoặc đang chạy; chưa thể khóa lại camera.',1),
            ('DISARM game trước khi đổi hiệu chuẩn.','Game có tác vụ đang chờ hoặc đang chạy; chưa thể đổi hiệu chuẩn.',1),
            ('DISARM game trước khi ghép tọa độ.','Game có tác vụ đang chờ hoặc đang chạy; chưa thể ghép tọa độ.',1),
            ('Tắt gửi trạng thái vào game và DISARM trước khi lập tuyến.','Tắt gửi trạng thái vào game và đợi tác vụ game kết thúc trước khi lập tuyến.',3),
            ('Tắt gửi trạng thái vào game và DISARM trước khi khảo sát.','Tắt gửi trạng thái vào game và đợi tác vụ game kết thúc trước khi khảo sát.',1),
            ('DISARM game trước khi thao tác tay gắp thủ công.','Game có tác vụ đang chờ hoặc đang chạy; không chen lệnh tay gắp thủ công.',1),
            ('DISARM và tắt gửi game trước khi ghi mẫu.','Tắt gửi game và đợi tác vụ game kết thúc trước khi ghi mẫu.',1),
            ('DISARM và tắt gửi game trước khi liên kết lại hồ sơ.','Tắt gửi game và đợi tác vụ game kết thúc trước khi liên kết lại hồ sơ.',1),
            ('Tắt gửi game và DISARM trước khi xem trước.','Tắt gửi game và đợi tác vụ game kết thúc trước khi xem trước.',1),
            ('Tắt gửi trạng thái vào game và lập tuyến mới.','Tắt gửi trạng thái vào game, đợi tác vụ game kết thúc và lập tuyến mới.',2),
        ]
        for old,new,n in pairs: s=replace_exact(s,old,new,n)
        s=replace_exact(s,'            invalidate_manual_plans()\n            result=hardware_cycle.execute_manual',
                         "            if game_bridge.reserved():\n                raise RuntimeError('Game có tác vụ đang chờ hoặc đang chạy; không chen chu trình thủ công.')\n            invalidate_manual_plans()\n            result=hardware_cycle.execute_manual")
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
    fd,name=tempfile.mkstemp(dir=path.parent,prefix='.t1008-')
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
    changes[HISTORY]=('# T10.08 candidate\n\n'+NOTE+'\n').encode('utf-8')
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
    print('Applied task-scoped game reservation. No change to physical motion guards. Backup:',backup)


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
    backup=root/'_update'/'backup_T10_08'
    try:
        args=sys.argv[1:]
        if args==['--check']: preflight(root); print('Preflight OK; no project file changed.')
        elif args==['--rollback']: rollback(root,backup)
        elif not args: apply(root,backup)
        else: raise ValueError('Use --check, --rollback, or no argument')
    except Exception as e:
        print('STOP:',e,file=sys.stderr);sys.exit(1)

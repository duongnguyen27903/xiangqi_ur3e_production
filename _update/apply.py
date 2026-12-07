from pathlib import Path
import argparse, hashlib, json, os, re, subprocess, tempfile

BASE='33ccc46b442162dd105ce14e3723230be9f07fd6'
BLOBS={
 'system/runtime.py':'e37d5cf42c26b9275be545265f5822d1a47e713e',
 'system/system_status.py':'bc4d67e7ecd73c32201498a0a975d454e62d589d',
 'game_bridge/supervised_game.py':'ce4b34a5ca4cb78484187cd260d1781da870c0a5',
 'server/game_manager.js':'4cfa235940e7b92186bd59006321ee9860969425',
 'public/js/dashboard.js':'960daaa0ac477c042eb6aedc05131c07d8bee69e',
 'PROJECT_STATE.md':'d7c65760bac55971d7f3f3460297a4eb53942099',
 'ROADMAP.md':'54739912a27a902043d95a88701da7d8ccae1de3',
 'CHANGELOG.md':'414d249af7368921e1b3992a24f0926d24bfacfb',
 'ARCHITECTURE.md':'6e7fd7ef6fbba06bdd1e0a77c768f5bdfa80040b',
 'SYSTEM_DESCRIPTION.md':'87a04f9eb93784e40268b6002374840ce1132b44',
 'docs/tracking/decisions.md':'feae45f6ec42934b490cdfc56284aa0404e0e7e5',
}
READ_ONLY={
 'game_bridge/game_cycle.py':'7ebdd2b1c3cfe736fed1178bb4afa81df9a43d3d',
 'pick_place/fixed_pick_place_cycle.py':'b1dc8b0161b654fe7d3a3cfaa92e271c7b9339f4',
 'vision/worker.py':'461bbccc16db2a88ad629f84304bc1edbbb259ad',
 'system/task_coordination.py':'0d9b71d82996c7c69acb33375dbcc7e7eb516571',
 'board/base_registration.py':'54cd23bd3afae5e1c66ee9d7baf64f0456dce5ba',
 'server/server.js':'5afc68e478615048cace963f586edcf36ceb03b6',
 'ui/workbench.py':'9330bb47a63845dae0b10260dec7d0e92853dd6b',
}

def one(s,a,b):
    if s.count(a)!=1: raise ValueError(f'Expected unique anchor, got {s.count(a)}: {a[:130]!r}')
    return s.replace(a,b,1)

def span(s,a,b,replacement):
    if s.count(a)!=1 or s.count(b)!=1: raise ValueError('Ambiguous section: '+a)
    start=s.index(a); end=s.index(b,start)
    return s[:start]+replacement+s[end:]

def runtime(s):
    s=one(s,'status_provider=self.system_status.collect, admission_provider=self.read_admission_status','status_provider=self.system_status.collect')
    s=span(s,'        session = self.gripper.session_status()\n','\n    def start(self):', '''        # This is a read-only application sample, not an execution authority.
        # A frame is acquired by D435i; ONNX/YOLO own inference independently.
        # Skip a contended sample rather than declaring the whole system busy.
        # The polling cache retains its original timestamp and expires normally.
        if not self.vision_lock.acquire(blocking=False):
            return None
        try:
            camera = self.registration.camera_status(live_check=False)
            camera['reasons'] = list(dict.fromkeys([*(camera.get('reasons') or []), *self.calibration_errors]))
            try:
                self.raw.fresh()
                self.fixed.locked()
                if self.onnx_worker.status().get('lock_ok') is not True:
                    raise ValueError('Chưa có kiểm tra khóa ONNX mới trên phiên camera hiện tại.')
                camera['live_camera_check'] = True
            except ValueError as exc:
                camera['live_camera_check'] = False
                camera['live_camera_warning'] = str(exc)
                reasons.append(str(exc))
        finally:
            self.vision_lock.release()
        reasons.extend(camera.get('reasons') or [])
        # Gripper connection/session health already comes from its own provider.
        return {'reasons':list(dict.fromkeys(reasons)), 'busy':self.task_lock.active,
                'safety_flags':flags, 'calibration':{'reasons':[],'scope':'board registration reported under camera'},
                'camera':camera}
''')
    return s

def status(s):
    s=one(s,"                if not isinstance(data, dict):", "                if key == 'admission' and data is None:\n                    # Skipped contention is not a new sample, and never refreshes age.\n                    self._stop.wait(self._interval)\n                    continue\n                if not isinstance(data, dict):")
    s=one(s,"return {'reasons':[note], 'busy':True}","return {'reasons':[note], 'busy':None}")
    s=one(s,"Đang có tác vụ hoặc dữ liệu trạng thái đang được cập nhật.","Đang có tác vụ hoặc thiết bị đang bận.")
    return s

def bridge(s):
    s=one(s,'status_provider, admission_provider):','status_provider):')
    s=one(s,"        if not callable(admission_provider):\n            raise TypeError('Application admission provider required')\n        self.admission_provider = admission_provider\n",'')
    s=one(s,"EXECUTOR_UNAVAILABLE = 'Chưa tích hợp bộ thực thi game thật.'", "EXECUTOR_UNAVAILABLE = 'Game Bridge chưa có bộ thực thi gắp đặt nối với chu trình vật lý.'")
    s=one(s,"    def blockers(self):\n        return self.admission_provider()['reasons']",'''    def execution_status(self):
        # This bridge does not yet dispatch physical tasks. One truthful source
        # for the missing integration; do not mistake device READY for capability.
        return {'available': False, 'reason': EXECUTOR_UNAVAILABLE}''')
    s=one(s,"            if self.active or report.get('busy') or self.task_lock.active:\n                return", "            # Do not feed transient in-cycle readiness into game admission.\n            if self.active or self.task_lock.active:\n                return")
    s=one(s,"            executor_available = False", "            execution = self.execution_status()\n            executor_available = execution['available']")
    s=one(s,"'backend':'game server / execution unavailable', 'executor_available':executor_available,", "'backend':'game server / execution unavailable', 'executor_available':executor_available,\n                       'executor_reason':execution['reason'],")
    s=one(s,"[*(report.get('reasons') or []), EXECUTOR_UNAVAILABLE]", "[*(report.get('reasons') or []), execution['reason']]")
    s=span(s,"            elif kind == 'ARM_ROBOT_CONTROLLER':\n","            elif kind == 'STOP_ROBOT_MOTION':",'''            elif kind == 'ARM_ROBOT_CONTROLLER':
                # No game dispatcher: reject without polling devices, acquiring a
                # physical task lock, or pretending to grant session authority.
                with self.lock:
                    if self.ws is not ws: return
                    self.send({'type':'ROBOT_ARM_FAILED','message':self.execution_status()['reason']})
''')
    s=one(s,"reason, message = 'EXECUTOR_UNAVAILABLE', EXECUTOR_UNAVAILABLE", "reason, message = 'EXECUTOR_UNAVAILABLE', self.execution_status()['reason']")
    s=one(s,"                    else:\n                        if not self.armed:\n                            reason, message = 'SESSION_NOT_ARMED', 'Phiên game chưa được cấp quyền.'\n",'')
    return s

def manager(s):
    s=one(s,"capabilities.pick_place === true && capabilities.gripper_control === true", "capabilities.pick_place === true")
    s=one(s,"      executor_available: data.executor_available === true,", "      executor_available: data.executor_available === true,\n      executor_reason: typeof data.executor_reason === 'string' ? data.executor_reason : null,")
    s=one(s,"'Đã ghi nhận nước đi của người chơi. UR3e chưa đủ điều kiện chạy chu trình gắp đặt đã nghiệm thu.'", "'Đã ghi nhận nước đi của người chơi. ' + (this.robotHealth?.executor_reason || 'Chưa nhận được khả năng thực thi gắp đặt từ Game Bridge.')")
    s=one(s,"message: 'Nước đi người chơi đã được đồng bộ. Không gửi robot task vì chưa có capability gắp đặt đã nghiệm thu.'", "message: this.state.lastError")
    s=one(s,"'Chưa có bộ cấp tuyến gắp đặt đã nghiệm thu và phiên phần cứng sẵn sàng.'", "this.robotHealth?.executor_reason || 'Chưa nhận được khả năng thực thi gắp đặt từ Game Bridge.'")
    return s

def dash(s):
    s=one(s,"updateRobotStatus('MOTION_ONLY', data.message || 'Pick & Place chưa được bật');", "updateRobotStatus('TASK_BLOCKED', data.message || 'Chưa nhận được khả năng thực thi gắp đặt');")
    return s

NOTE='''\n\n## Stage 2 — Independent telemetry / game-cycle boundary (candidate)\n- Base main `33ccc46b442162dd105ce14e3723230be9f07fd6`; last whole-ticket accepted T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`. C03/C09/C10/C11/C12; D10/D11; R01/T12 remain open. D435i supplies frames; ONNX/YOLO process them. SystemStatus polls independently and never owns physical commands. Runtime skips a contended application sample (None); SystemStatus preserves the original cached timestamp, expires normally, and distinguishes missing/stale data from device BUSY. Actual failed registration/live lock/config checks remain. Gripper health comes from its own provider rather than duplicate Runtime session inspection.\n- Game Bridge reports capability from one explicit missing-dispatch status, rejects ARM before any redundant device/admission read, validates task identity/board, reports missing dispatcher honestly. ROBOT_READY is withheld during a physical task, not ordinary inference; read-only telemetry continues. Game Server separates capability from gripper current readiness and surfaces executor reason. Dashboard does not claim motion-only ability on rejected task. No new runtime module or approval flag.\n- Intended sequence: confirmed human ONNX move, one robot task with fresh physical evidence and validated route, device feedback through full pick/place/Home, then fresh board verification. Intermediate board frames do not commit moves. Existing snapshot verification and stop/fault handling preserved. FixedPickPlaceCycle._scene is still unavailable, physical route assessment and actual game dispatcher are not implemented; no motion capability enabled. No change to camera inference, YOLO evidence, drivers, motion, calibration, capture, safety flags or physical parameters.\n- Local root ZIP only update.bat and _update/apply.py, exact base/blob check, backup and rollback, syntax checks at apply. GitHub connector inspected source; terminal clone DNS unavailable. 15/15 focused offline checks: full pinned SystemStatus source, Runtime/Bridge fixtures, and updater worktree check; 24 unique edit anchors verified on GitHub. No full integration/Windows/robot testing or acceptance. Excel tracker STALE. No commit/push.\n'''
TRANS={'system/runtime.py':runtime,'system/system_status.py':status,'game_bridge/supervised_game.py':bridge,'server/game_manager.js':manager,'public/js/dashboard.js':dash}

def blob(b): return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def git(root,*args): return subprocess.check_output(['git','-C',str(root),*args])
def atomic(path,b):
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.stage2-')
    try:
        with os.fdopen(fd,'wb') as f: f.write(b)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
def check_worktree(root):
    # Root ZIP intentionally replaces only these two tracked staging files.
    if git(root,'diff','--cached','--name-only','-z'):
        raise ValueError('Staged changes present; stop and review before updating.')
    if git(root,'ls-files','-u','-z'):
        raise ValueError('Unmerged files present; stop and review before updating.')
    entries=git(root,'diff','--no-renames','--name-status','-z').split(b'\0')
    if entries[-1] != b'':
        raise ValueError('Unexpected Git status format.')
    entries=entries[:-1]
    if len(entries)%2:
        raise ValueError('Unexpected Git status format.')
    allowed={b'update.bat', b'_update/apply.py'}
    for status,path in zip(entries[::2],entries[1::2]):
        if status!=b'M' or path not in allowed:
            raise ValueError('Tracked change outside updater: '+os.fsdecode(path))

def prepare(root):
    if git(root,'rev-parse','HEAD').decode().strip()!=BASE: raise ValueError('Wrong HEAD: expected '+BASE)
    check_worktree(root)
    before={}; after={}
    for path,sha in READ_ONLY.items():
        raw=(root/path).read_bytes()
        if blob(raw)!=sha and blob(raw.replace(b'\r\n',b'\n'))!=sha: raise ValueError('Dependency blob mismatch: '+path)
    for path,sha in BLOBS.items():
        p=root/path; raw=p.read_bytes(); norm=raw.replace(b'\r\n',b'\n')
        if blob(norm)!=sha and blob(raw)!=sha: raise ValueError('Blob mismatch: '+path)
        text=norm.decode('utf-8'); result=TRANS[path](text) if path in TRANS else text.rstrip()+NOTE
        out=result.encode(); before[path]=raw; after[path]=out.replace(b'\n',b'\r\n') if b'\r\n' in raw else out
    with tempfile.TemporaryDirectory() as d:
        for path,data in after.items():
            if path.endswith('.py'): compile(data,path,'exec')
            elif path.endswith('.js'):
                p=Path(d)/Path(path).name;p.write_bytes(data);subprocess.run(['node','--check',str(p)],check=True)
    return before,after

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path.cwd());p.add_argument('--check',action='store_true');p.add_argument('--apply',action='store_true');p.add_argument('--rollback',action='store_true');a=p.parse_args();root=a.root.resolve();backup=root.parent/(root.name+'__stage2_backup_33ccc46')
    if sum([a.check,a.apply,a.rollback])!=1: p.error('Choose exactly one of --check --apply --rollback')
    if a.rollback:
        manifest=json.loads((backup/'manifest.json').read_text()); originals={}
        for path,rec in manifest.items():
            if hashlib.sha256((root/path).read_bytes()).hexdigest()!=rec['after']: raise ValueError('Rollback refuses changed file: '+path)
            raw=(backup/path).read_bytes()
            if hashlib.sha256(raw).hexdigest()!=rec['before']: raise ValueError('Backup mismatch: '+path)
            originals[path]=raw
        for path,raw in originals.items(): atomic(root/path,raw)
        print('Rollback complete; backup retained.');return
    before,after=prepare(root)
    print('Pinned HEAD/blob + transformations + Python/Node syntax: PASS')
    if a.check: return
    if backup.exists(): raise ValueError('Backup already exists: '+str(backup))
    backup.mkdir();manifest={}
    for path,raw in before.items():
        b=backup/path;b.parent.mkdir(parents=True,exist_ok=True);b.write_bytes(raw)
        manifest[path]={'before':hashlib.sha256(raw).hexdigest(),'after':hashlib.sha256(after[path]).hexdigest()}
    (backup/'manifest.json').write_text(json.dumps(manifest,indent=2))
    written=[]
    try:
        for path,raw in after.items(): atomic(root/path,raw);written.append(path)
    except BaseException:
        for path in reversed(written): atomic(root/path,before[path])
        raise
    print('Applied candidate; no commit or push. Backup:',backup)
if __name__=='__main__':
    try: main()
    except Exception as exc:
        print('BLOCKED:', exc)
        raise SystemExit(1)

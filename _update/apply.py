from pathlib import Path
import ast, hashlib, json, os, shutil, subprocess, sys, tempfile, time

BASE='c0db1168cfca4cc80408ac518d00e08deea17351'
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
BACKUP=ROOT/'.git'/'t07_08_09_backup'
BLOBS={
'app.py':'986fb842b003e04df93456ef9d78c1a5bb96966a',
'robot_controller/hardware_cycle.py':'78934607120c077c3c07bd9fe765991b8511a7cf',
'robot_controller/supervised_game.py':'269b9e5a0f8ab0a2341cd49776ff6e6f84475b7e',
'robot_controller/piece_spec.py':'b90a17689071cbb570effb25b74d2bfeaca17980',
'robot_controller/precision_model.py':'2cabefb5fea4215aa8c3b3ea5a254480dc52d170',
'ROADMAP.md':'1745a85ac1a6660531618d11c215568bc94494ca',
'PROJECT_STATE.md':'7e1ec5490159329f228c6921e49fde92fa636bfd',
'ARCHITECTURE.md':'cbc8ddc4b96fa3026c2830d6b2319f393f88db28',
'SYSTEM_DESCRIPTION.md':'0a1554333a45079f09d2763813f16724b6c3adfd',
'CHANGELOG.md':'aae988689e3cdf4102ada2b6ee9677fdd09a464d',
'docs/tracking/decisions.md':'c3c602671727ad9ac39ac1244fc41b3b0455fdff',
'docs/tracking/issues.md':'299386b4c28bbf84b378609bbb2ae05bbc1a65c4',
'docs/tracking/acceptance.md':'f89e3c886dcbd51c941d587b626577eee3ecefe0',
'docs/tracking/development_assets.md':'6641a7a78c504d9f70b98d44b309821ab800c9a4',
'docs/tracking/journal.md':'512b56981c3972da82b164f58dd0509bdec957cd',
}
READ_ONLY={
'AGENTS.md':'a4d8a94e54d959dab2ba54656764d143f3f41a68',
'robot_controller/route_plan.py':'26dbd1e30b4e328976510893e9cf3869cb7db588',
'robot_controller/resource_manager.py':'124358783847ac49a3522a562a32eb21a4573aa2',
'robot_controller/gripper_session.py':'13a66429b27553e6825314c971635e9b45e19c7b',
'robot_controller/pick_place.py':'ce52e4d7076a781bded72e005e0640978925e93a',
'robot_controller/motion_cycle.py':'881d8e3bcbab3cbcc51db20a90e95862d69f5083',
'vision/fixed_camera.py':'a59d13073d301751d158ee7698cbbe983f020686',
'vision/base_registration.py':'fa4f0639c7c0faaada132f7a0b53497bcd0f98af',
'calibration_store.py':'52bd5ad4b030486d6aa9aee66257725e692b99f7',
'robot_controller/proxy_geometry.py':'947d7d412452b38323e1d71ca27498ad628b7848',
'config/board_test.yaml':'333bdcdc4baa1515f9bf0b346051199333bed8c0',
'config/project_datum.json':'8ddd025c73eacb3e48b396edd6b6ea35631dbe67',
}
NEW={'robot_controller/safety_service.py':'safety_service.py','vision/service.py':'vision_service.py'}
REPORT='''\n\n## T07–T09 — partial candidate (05/12/2026)\nBase GitHub main `c0db1168cfca4cc80408ac518d00e08deea17351` (T05+T06); last full accepted T02.\n- T07: `robot_controller/safety_service.py` owns admission, device profile and reviewed-route structural/endpoints contract. Existing route provider remains required; no provider supplied, no promotion of preview. No guard removed.\n- T08: `vision/service.py` stores raw camera frames independently of robot work_lock, copy-on-read and monotonic freshness. Busy path returns raw-only preview and suppresses game publishing; registered inference/calibration remain serialized. Not full independent registered recognition; G04/R04 remain open.\n- T09: `hardware_cycle.py` owns `PickPlaceService` (legacy alias `HardwareCycle`); service API has no UI/game/test imports. Storage uses calibration_store.write_mapping. Game bridge optional local invalidation callback replaces obsolete `pp.board.clear()` (T06 no longer injects BoardTest). No automatic retry/Home added. Existing runtime still blocked if independent reviewed route provider absent.\n- Operator update: piece diameter 36 mm (was 37), height 10 mm, TCP 175 mm at fingertips, reference plane 5.75 mm. Diagnostic finger box tip aligned to TCP; existing capsule proxy retained, not a validated envelope or physical motion permission. No configuration, calibration files, or actual motion parameters rewritten. T12/R01 remain blocked.\n- Verification: package has local Git blob checks, anchored transforms, Python compile before writes, backups and rollback. No clone/full regression/Windows/real devices. Additional isolated tests supplied separately; not startup dependencies. Excel STALE. No commit/push.\n'''

def replace(text, old, new):
    if text.count(old)!=1: raise ValueError('Anchor not unique: '+old[:100])
    return text.replace(old,new,1)

def span(text,start,end,new):
    start='\n'+start; end='\n'+end
    if text.count(start)!=1 or text.count(end)!=1: raise ValueError('Span anchor missing: '+start)
    a=text.index(start)+1; b=text.index(end,a+len(start)-1)+1; return text[:a]+new+text[b:]

def transform(path,s):
    if path=='robot_controller/hardware_cycle.py':
        s=replace(s,'from vision.fixed_camera import atomic_json','from calibration_store import write_mapping as atomic_json\nfrom robot_controller.safety_service import SafetyService')
        s=replace(s,'class HardwareCycle:','class PickPlaceService:')
        s=span(s,'                if self.resources is not None:\n                    self.resources.require_cycle_access(game_owner)','                reg, key = self.pp.context()', '                SafetyService.admit(self.resources, game_owner, cancelled, confirmed, publishing, self.authority)\n')
        s=span(s,'                def device_check(info):','                device_check(grip.inspect())','                def device_check(info):\n                    SafetyService.device_check(info, device)\n')
        s=span(s,'                legs = RoutePlan.of(route.legs).execution_legs()','                route_identity = digest([x.data() for x in legs])','                legs = SafetyService.execution_legs(route, pick, place, home)\n')
        return s+'\n\n# Compatibility for existing callers and development tests.\nHardwareCycle = PickPlaceService\n'
    if path=='robot_controller/piece_spec.py':
        return replace(s,'PIECE_DIAMETER_MM = 37.0','PIECE_DIAMETER_MM = 36.0')
    if path=='robot_controller/precision_model.py':
        s=replace(s,'tip 170 mm from flange. The custom attachment and real finger geometry are unknown.','tip 175 mm from flange (operator declaration). Custom attachment and actual envelope remain unvalidated.')
        return replace(s,'[sign*(self.opening/2+.006),0,-.0325]','[sign*(self.opening/2+.006),0,-.0275]')
    if path=='robot_controller/supervised_game.py':
        s=replace(s,'def __init__(self, url, cycle, consensus, reset_vision, *, resources=None):','def __init__(self, url, cycle, consensus, reset_vision, *, resources=None, invalidate_manual=None):')
        s=replace(s,'self.consensus, self.reset_vision = consensus, reset_vision','self.consensus, self.reset_vision = consensus, reset_vision\n        self.invalidate_manual = invalidate_manual')
        return replace(s,'                self.cycle.pp.board.clear()','                if self.invalidate_manual is not None:\n                    self.invalidate_manual()\n                elif getattr(self.cycle.pp, "board", None) is not None:\n                    self.cycle.pp.board.clear()')
    if path=='app.py':
        s=replace(s,'from robot_controller.hardware_cycle import HardwareCycle','from robot_controller.hardware_cycle import PickPlaceService\nfrom vision.service import VisionService')
        s=replace(s,'work_lock = device_resources.work_lock','work_lock = device_resources.work_lock\nvision_service = VisionService()')
        s=replace(s,'hardware_cycle=HardwareCycle(pick_place,work_lock,resources=device_resources)','hardware_cycle=PickPlaceService(pick_place,work_lock,resources=device_resources)')
        s=replace(s,'game_bridge = SupervisedGameBridge(WS_URL, hardware_cycle, full_consensus, reset_game_vision, resources=device_resources)','def invalidate_manual_plans():\n    board_test.clear(); corner_test.clear(); hover.last_reached=None\n\ngame_bridge = SupervisedGameBridge(WS_URL, hardware_cycle, full_consensus, reset_game_vision, resources=device_resources, invalidate_manual=invalidate_manual_plans)')
        s=span(s,'def detect_frame(frame, publish_game=False):','def _detect_frame(frame, publish_game, received_ms=None):','''def detect_frame(frame, publish_game=False):
    observation = vision_service.observe(frame)
    # Never queue pre-motion frames behind a long robot operation. The raw
    # camera continues independently; no registered evidence while busy.
    if not work_lock.acquire(blocking=False):
        return frame, None, [], "<p>Ảnh trực tiếp; thiết bị đang bận, không xác minh bàn.</p>", vision_service.status(), publisher.status_text()
    try:
        received_ms = observation.received_ms if observation is not None else int(time.time()*1000)
        if observation is not None and time.monotonic()-observation.received_monotonic > 2:
            reset_game_vision()
            return frame, None, [], "<p>Ảnh cũ; bỏ qua.</p>", vision_service.status(), publisher.status_text()
        return _detect_frame(frame, publish_game, received_ms)
    finally:
        work_lock.release()


''')
        # Recognition must not publish a stale observation after slow inference.
        s=replace(s,'        if publish_game:\n            strict = full_consensus.observe(board, received_ms)','        publish_game = bool(publish_game and 0 <= int(time.time()*1000)-received_ms <= 5000)\n        if publish_game:\n            strict = full_consensus.observe(board, received_ms)')
        s=replace(s,'                full_consensus.yolo_timestamp=received_ms if ok else 0','                ok = bool(ok and 0 <= int(time.time()*1000)-received_ms <= 5000)\n                if not ok and int(time.time()*1000)-received_ms > 5000:\n                    reset_game_vision()\n                    return overlay,rectified_img,[],"<p>Ảnh đã cũ sau nhận dạng; không gửi game.</p>",vision_service.status(),publisher.status_text()\n                full_consensus.yolo_timestamp=received_ms if ok else 0')
        s=replace(s,'    return camera_health(fixed)','    if not work_lock.acquire(blocking=False):\n        return vision_service.status()\n    try:\n        return camera_health(fixed)\n    finally:\n        work_lock.release()')
        return s
    if path=='ROADMAP.md':
        for t in ('T07','T08','T09'):
            lines=s.splitlines(keepends=True); matches=[i for i,l in enumerate(lines) if l.startswith('| '+t+' |')]; assert len(matches)==1
            i=matches[0];lines[i]=lines[i].replace('| Chưa làm |','| Partial candidate (chưa nghiệm thu) |',1);s=''.join(lines)
    if path=='PROJECT_STATE.md':
        s=replace(s,'HEAD GitHub quan sát `f34c764704753cbfd4ce2757c507b34136f74756` (T04.04–05 trên main)','HEAD GitHub nền `c0db1168cfca4cc80408ac518d00e08deea17351` (T05+T06 trên main)')
        s=replace(s,'T07–T11, T13–T14: chưa làm.','T07–T09: partial candidate; T10–T11, T13–T14: chưa làm.')
    return s.rstrip()+REPORT

def blob(raw):
    return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
def normalized(raw): return raw.replace(b'\r\n',b'\n')
def verify(p,expected):
    if not p.is_file() or p.is_symlink(): raise ValueError('Missing/non-regular file: '+str(p))
    raw=p.read_bytes()
    if expected not in (blob(raw),blob(normalized(raw))): raise ValueError('Base blob mismatch: '+str(p))
    return raw

def atomic(p,data):
    p.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix='.t789_',dir=p.parent)
    try:
        with os.fdopen(fd,'wb') as f: f.write(data)
        os.replace(name,p)
    finally:
        if os.path.exists(name): os.unlink(name)

def git(*args): return subprocess.check_output(['git','-C',str(ROOT),*args],text=True).strip()
def check_root():
    if Path(git('rev-parse','--show-toplevel')).resolve()!=ROOT: raise ValueError('Extract update.bat into exact Git repository root')
    if not (ROOT/'.git').is_dir(): raise ValueError('Normal local Git checkout required')

def make_plan():
    check_root()
    if git('rev-parse','HEAD')!=BASE: raise ValueError('HEAD differs from required base '+BASE)
    for path,sha in READ_ONLY.items(): verify(ROOT/path,sha)
    old={}; new={}
    for path,sha in BLOBS.items():
        raw=verify(ROOT/path,sha);old[path]=raw
        value=transform(path,normalized(raw).decode('utf-8'))
        if path.endswith('.py'): compile(value,path,'exec')
        new[path]=value.encode('utf-8')
    for path,source in NEW.items():
        if (ROOT/path).exists(): raise ValueError('New path already exists: '+path)
        raw=(HERE/source).read_bytes();compile(raw,path,'exec');old[path]=None;new[path]=raw
    return old,new

def rollback():
    check_root(); manifest=json.loads((BACKUP/'manifest.json').read_text(encoding='utf-8'))
    for path,entry in manifest.items():
        p=ROOT/path
        if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=entry['after']: raise ValueError('Rollback refused: local change at '+path)
    for path,entry in manifest.items():
        p=ROOT/path
        if entry['existed']: atomic(p,(BACKUP/'files'/path).read_bytes())
        else: p.unlink()
    shutil.rmtree(BACKUP);print('ROLLBACK OK')

def main():
    if '--rollback' in sys.argv: rollback();return
    old,new=make_plan()
    print('Verified base',BASE,'; compile and anchors OK;',len(new),'changed/new files')
    if '--check' in sys.argv: return
    if BACKUP.exists(): raise ValueError('Existing backup; rollback or archive it first')
    BACKUP.mkdir(parents=True)
    manifest={}
    try:
        for path,raw in old.items():
            if raw is not None: atomic(BACKUP/'files'/path,raw)
            manifest[path]={'existed':raw is not None,'after':hashlib.sha256(new[path]).hexdigest()}
        atomic(BACKUP/'manifest.json',json.dumps(manifest,indent=2).encode())
    except BaseException:
        shutil.rmtree(BACKUP);raise
    done=[]
    try:
        for path,data in new.items():
            atomic(ROOT/path,data);done.append(path);print('Updated',path)
    except BaseException:
        for path in reversed(done):
            if old[path] is None: (ROOT/path).unlink()
            else: atomic(ROOT/path,old[path])
        shutil.rmtree(BACKUP);raise
    print('UPDATE OK; CANDIDATE ONLY; hardware authority remains required. No tests or device commands executed.')
    print('Rollback: update.bat --rollback')

if __name__=='__main__':
    try: main()
    except Exception as e: print('STOP:',e);sys.exit(1)

"""Pinned T10.20 candidate updater; no hardware access, no commit/push."""
from pathlib import Path
import argparse, hashlib, json, os, re, subprocess, sys, tempfile

BASE = '3d815fb77a9566c25a9a50040a5d21d85b39d9c8'
BRANCH = 'cleanup/t10-20-game-server-control'
PINS = {
    'app.py':'580496d1a5679929513f0e9996b05601d346f0af',
    'robot_controller/supervised_game.py':'28ae71d796285abbb38cf281b42f8e4424564b80',
    'robot_controller/game_cycle.py':'3c7e6d922c15cf32f858550e283b315a4d559d5c',
    'robot_controller/gripper_session.py':'8dfca3acd8ec171e96fc608c15e36b7aae802e6b',
    'robot_controller/safety_service.py':'fd8dd3ea4cab6d3c9ff20ea0b346c79e1af2c22f',
    'robot_controller/hardware_cycle.py':'ed6ca60dfaf0b6c86dc702b9818dc7304a7619cd',
    'robot_controller/fixed_pick_place_cycle.py':'e6e145a4f301d4f5519716c0360c371a543afa94',
    'server/game_manager.js':'bae7cff227c379094504d4ffc1d5e310048272f5',
    'public/js/dashboard.js':'e3b4444757095c928e92ee96cac6e4d252e11a54',
    'AGENTS.md':'ce989d0f909dd90c4ead21dfc26553fe893c0d87',
    'docs/tracking/D10_motion_gate_policy.md':'92d4958cb3ba436f4ed43e930616c8943f734d46',
    'ROADMAP.md':'b4addc9cd20ff80e8e74f828880543fa2affa63a',
    'PROJECT_STATE.md':'e6cac61e9d4a37d7b62a5fb1d391d843cfd429b3',
    'CHANGELOG.md':'b9d615769b166bff7358cd0a392f6710ea1cf5b9',
    'ARCHITECTURE.md':'80f7ab5449fbf99f09840b28f1f99a288f5ce405',
    'SYSTEM_DESCRIPTION.md':'3a5a66e98c4beceb438a9fff407ca6709738de63',
    'docs/tracking/decisions.md':'ab0c0950b877f26ed9f9d00035aaaa050b00648c',
    'docs/tracking/issues.md':'7d4403469b13c9163bc36e615c41fb1f18de427b',
    'docs/tracking/journal.md':'c2ec41c781996d3c3a5831e0c0eebc78164caf98',
    'docs/tracking/acceptance.md':'ccf64625919c93e7f8e5064339a11c97a02fcf50',
    'docs/tracking/development_assets.md':'21426db2e42e2aa3ab375f10219dfd2ff60ed272',
}
NOTE = '''
## T10.20 — Game Server control / remove obsolete local task approval (candidate)
- Base main `3d815fb77a9566c25a9a50040a5d21d85b39d9c8`; last accepted whole ticket T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`. User requires Game Server as match coordinator, no per-move human approval in Workbench. Remove the publish checkbox, local pending/describe/execute branch, diagnostic panel belonging to that branch, and publication-dependent manual API arguments. Camera publishes eligible snapshots automatically; retain freshness, observation epoch, ONNX/YOLO and server-side rules. Keep the independent read-only SystemStatus provider for robot readiness. Manual physical/commissioning operations remain excluded during an armed hardware session, and retain their existing independent confirmations, device feedback and physical checks. Keep start-of-session safety approval and explicit fault recovery; protocol acknowledgements are automatic messages, not human approval.
- No real game executor has been validated or connected: `HardwareCycle.run()` is still a blocked entry. Bridge rejects actual game commands without device writes, does not create pending local tasks, and reports pick_place unavailable. Server does not instruct a human to remove captured pieces or use Workbench. Hardware capture unsupported; simulation remains separate. Protocol v2 rejects legacy v1 readiness. No motion changes, no fabricated assessment or approval; do not treat this cleanup as automatic physical gameplay. R01/T12 open, T10 partial, Excel STALE.
- GitHub connector verified HEAD and inspected affected source and callers. Terminal GitHub DNS failed; full tree not downloaded. Pinned updater checks HEAD/blobs, compiles changed Python, runs Node syntax checks and scans tracked production code before applying. 15/15 focused offline tests on the transcribed GitHub bridge prefix plus updater helpers passed; the removed tail was replaced by filler, not executed. Focused checks only; no full matching Development Assets, Windows/Gradio integration or real hardware tests. No auto commit/push or stability claim. Historical staging/docs remain as history. HF01: fix the residual `, publishing` parameter in app.py at pinned line 1192, identified by user preflight; preserve the audit and report the offending line number. 16/16 focused offline checks passed on HF01 (15 existing + one exact-signature fixture regression); full GitHub app text scanned for residual publication tokens after edits, no such token remains. No change to device control, authorization or base. This supersedes earlier D13 per-move local approval instructions, not D10 device/physical checks.
- HF02: Git status formerly used strip(), removing the leading status column of the first unstaged modification. Read porcelain v1 NUL records without trimming; disable rename aggregation; allow only staging/update.bat tracked changes, reject conflicts and other tracked edits in both --check and --apply. No runtime transformation or base changes. See separate focused Git regression tests; no Windows/hardware acceptance.
'''

def blob(data):
    return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()

def decode_pinned(path, data):
    normalized = data.replace(b'\r\n',b'\n')
    if PINS[path] not in (blob(data),blob(normalized)):
        raise ValueError(f'Unexpected blob: {path}; do not overwrite local edits')
    return normalized.decode('utf-8')

def lines_edit(s, edits):
    lines=s.splitlines(keepends=True)
    for a,b,value in sorted(edits,reverse=True):
        if not 1 <= a <= b <= len(lines): raise ValueError(f'Invalid edit range: {a}:{b}')
        lines[a-1:b]=[value+'\n'] if value else []
    return ''.join(lines)

def replace_once(s, old, new):
    if s.count(old)!=1: raise ValueError(f'Expected unique anchor: {old!r}')
    return s.replace(old,new,1)

def app_edit(s):
    e=[
      (306,308,'game_bridge = SupervisedGameBridge(WS_URL, hardware_cycle, status_provider=system_status.collect)'),
      (377,377,'def detect_frame(frame):'),
      (389,389,'        return _detect_frame(frame, received_ms, received_monotonic=stamp)'),
      (394,394,'def _detect_frame(frame, received_ms=None, *, received_monotonic=None):'),
      (475,475,''),
      (497,498,'        snapshot_eligible = commit_game_frame(frame, board, received_ms, received_monotonic, lock_ok)'),
      (501,501,'        timing=f"{lock_note} | Nguon khoa: {fixed.data.get(\'corner_source\',\'cu\') if has_lock and not resolution_changed else \'ONNX xem truoc\'} | {w}x{h} px | {frame_known_cells}/90 | {elapsed:.2f}s | Game snapshot eligible: {snapshot_eligible}"'),
      (770,770,"        result={'error':'Trận đấu đang giữ quyền điều phối thiết bị.'} if game_bridge.reserved() else corner_test.plan(p,z,speed,joint_speed=joint_speed)"),
      (776,777,"        if game_bridge.reserved():\n            corner_test.clear();result={'error':'Trận đấu đang giữ quyền điều phối thiết bị; lập tuyến mới sau khi kết thúc phiên.'}"),
      (876,876,"        if game_bridge.reserved(): result={'error':'Trận đấu đang giữ quyền điều phối thiết bị.'}"),
      (889,889,"        if game_bridge.reserved(): result={'error':'Trận đấu đang giữ quyền điều phối thiết bị.'}"),
      (900,901,"        if game_bridge.reserved():\n            board_test.clear(); result={'error':'Trận đấu đang giữ quyền điều phối thiết bị; lập tuyến mới sau khi kết thúc phiên.','reached':False,'motion_command_attempted':False}"),
      (948,948,"        if game_bridge.reserved(): return \"\",{}, {'error':'Trận đấu đang giữ quyền điều phối thiết bị.'},[]"),
      (1080,1082,''),
      (1108,1108,"            if game_bridge.reserved():raise ValueError('Trận đấu đang giữ quyền điều phối thiết bị.')"),
      (1117,1118,"            if game_bridge.reserved():\n                raise ValueError('Trận đấu đang giữ quyền điều phối thiết bị.')"),
      (1167,1167,'        if game_bridge.reserved():return "Trận đấu đang giữ quyền điều phối thiết bị.",{}'),
      (1192,1192,'def execute_fixed_cycle(src, dst, op, cl, hold, release,confirmed):'),
      (1258,1266,''),
    ]
    s=lines_edit(s,e)
    # The only UI-controlled publishing value is removed, including callback bindings.
    s=s.replace(',publishing=publishing','').replace(',publishing','').replace(',publish_game','')
    s=s.replace(' · Game có giám sát',' · Game Server điều phối')
    s=s.replace('Game có tác vụ đang chờ hoặc đang chạy','Trận đấu đang giữ quyền điều phối thiết bị').replace('Game đang có tác vụ','Trận đấu đang giữ quyền điều phối thiết bị')
    return s

def bridge_edit(s):
    s=lines_edit(s,[
        (1,5,'"""Game Server session bridge; no local per-move approval or physical executor.\n\nThe current hardware game path is unavailable. Never promote camera evidence to motion permission.\n"""'),
        (13,13,''),
        (15,15,"PROTOCOL = 'game-server-cycle-v2'"),
        (50,51,'    def __init__(self, url, cycle, *, status_provider):'),
        (59,60,''),(64,64,''),(86,86,''),
        (118,119,"            # This bridge has no integrated physical game executor.\n            report = dict(report)\n            report['ready'] = False\n            report['reasons'] = list(dict.fromkeys([*report.get('reasons', []), 'Chưa tích hợp bộ thực thi game thật.']))\n            report['capabilities'] = dict(report.get('capabilities', {}), pick_place=False)\n            self.send({'type':'ROBOT_READY', 'protocol':PROTOCOL, 'armed':self.armed,\n                       'backend':'game server / execution unavailable', **report})"),
        (151,151,'                # ARM is session-level authorization, never per-move approval.'),
        (166,171,"                        reasons = list(reasons)\n                        reasons.append('Chưa tích hợp bộ thực thi game thật.')\n                        self.send({'type':'ROBOT_ARM_FAILED','message':'; '.join(dict.fromkeys(reasons))})"),
        (180,189,"            elif kind == 'ROBOT_EXECUTE_MOVE':\n                with self.lock:\n                    if self.ws is not ws: return\n                    # No queued task, local button, automatic motion, or fake completion.\n                    self.send({'type':'ROBOT_EXECUTION_FAILED','taskId':data.get('taskId'),\n                               'revision':data.get('revision'),'status':'FAILED',\n                               'message':'Chưa tích hợp bộ thực thi game thật; không phát lệnh thiết bị.'})"),
        (206,296,'    def reserved(self):\n        """Session-level exclusion while an authorized hardware match is active."""\n        with self.lock:\n            return self.armed or self.active'),
    ])
    return s

def transform(path,s):
    if path=='app.py': return app_edit(s)
    if path=='robot_controller/supervised_game.py': return bridge_edit(s)
    if path=='robot_controller/game_cycle.py': return lines_edit(s,[(61,73,'')])
    if path=='robot_controller/gripper_session.py':
        return lines_edit(s,[(289,289,'    def move(self, target, *, task_preflight, confirmed, speed=None, force=None, cancelled=lambda: False, expected_config=...):'),(298,299,"            if hardware and not confirmed:\n                raise RuntimeError('Xác nhận vùng kẹp thông thoáng, robot đứng yên.')")])
    if path=='robot_controller/safety_service.py':
        return lines_edit(s,[(9,9,'    def check_request(cancelled, confirmed):'),(11,12,"        if not confirmed:\n            raise RuntimeError('Supervised cycle confirmation required')"),(15,16,'    def admit(cancelled, confirmed, review_route):\n        SafetyService.check_request(cancelled, confirmed)')])
    if path=='robot_controller/hardware_cycle.py':
        s=lines_edit(s,[(183,184,"            if not confirmed:\n                raise RuntimeError('Supervised confirmation required')")])
        return s.replace(', publishing=False','').replace(', publishing=publishing','').replace(', publishing','')
    if path=='robot_controller/fixed_pick_place_cycle.py':
        s=lines_edit(s,[(188,188,'')])
        return s.replace(', publishing=False','').replace(',publishing=publishing','')
    if path=='server/game_manager.js':
        return lines_edit(s,[(10,11,"// Match-level protocol; no per-move approval at Workbench.\nconst HARDWARE_PROTOCOL = 'game-server-cycle-v2';"),(875,875,"    const { piece, captured } = this.validateRobotMoveSides(move);\n    if (this.executionMode === 'hardware' && captured) {\n      this.state.gameStatus = 'WAITING_FOR_PICK_PLACE_CAPABILITY';\n      this.state.robotStatus = 'COMMISSIONING_REQUIRED';\n      this.state.lastError = 'Chưa tích hợp thao tác ăn quân tự động; không gửi lệnh.';\n      this.broadcast({type:'ROBOT_TASK_BLOCKED', reason:'CAPTURE_NOT_IMPLEMENTED', message:this.state.lastError});\n      this.emitState();\n      return;\n    }"),(920,923,"    this.state.robotStatus = 'COMMAND_SENT';\n    this.broadcast({ type: 'ROBOT_STATUS', taskId, phase: 'COMMAND_SENT', message: 'Game Server đã điều phối yêu cầu; chờ phản hồi thiết bị.' });\n    this.emitState();\n    robot.send(JSON.stringify(command));")])
    if path=='public/js/dashboard.js':
        return lines_edit(s,[(131,131,'        : `Game Server đang điều phối lượt robot; theo dõi trạng thái tại đây.`;'),(144,144,"  els.arm.title = state.hardwareArmed ? 'Kết thúc quyền điều phối khi robot không chạy task' : state.robotClientReady ? 'Bắt đầu phiên điều phối Game Server' : (state.robotHealth?.reasons || ['Robot RTDE chưa READY']).join(' · ');")])
    return s.rstrip()+'\n'+NOTE

def git(root,*args):
    return subprocess.check_output(['git','-C',str(root),*args],stderr=subprocess.STDOUT).decode('utf-8').strip()

def require_clean_runtime(root):
    # Porcelain v1 has two status columns, including meaningful leading spaces.
    # NUL delimiters preserve spaces and non-ASCII paths; --no-renames exposes
    # both sides of a rename as separate paths, including staging-to-runtime.
    raw = subprocess.check_output(
        ['git', '-C', str(root), 'status', '--porcelain=v1', '-z',
         '--no-renames', '--untracked-files=no'], stderr=subprocess.STDOUT)
    if raw and not raw.endswith(b'\0'):
        raise ValueError('Malformed Git status')
    for record in raw.split(b'\0')[:-1]:
        if len(record) < 4 or record[2:3] != b' ':
            raise ValueError('Malformed Git status record')
        xy, path = record[:2], record[3:]
        if b'U' in xy or xy in (b'AA', b'DD') or b'R' in xy or b'C' in xy:
            raise ValueError('Unresolved or unexpected Git status: '+os.fsdecode(record))
        if not (path.startswith(b'_update/') or path == b'update.bat'):
            raise ValueError('Tracked local changes: '+os.fsdecode(record))

def load(root):
    if git(root,'rev-parse','HEAD') != BASE: raise ValueError('HEAD differs from pinned GitHub commit')
    original={}; changed={}
    for p in PINS:
        data=(root/p).read_bytes(); old=decode_pinned(p,data); new=transform(p,old)
        if new==old: raise ValueError('No change: '+p)
        if p.endswith('.py'): compile(new,p,'exec')
        if p.endswith('.js'):
            with tempfile.TemporaryDirectory() as td:
                f=Path(td)/'verify.js'; f.write_text(new,encoding='utf-8'); subprocess.run(['node','--check',str(f)],check=True)
        original[p]=data; changed[p]=new.replace('\n','\r\n').encode('utf-8') if b'\r\n' in data else new.encode('utf-8')
    # Check all tracked production callers, not historical staging or documentation.
    forbidden=re.compile(r'\b(?:publish_game|publishing|AWAITING_LOCAL_CONFIRMATION|execute_game_move)\b|supervised-cycle-v1|Xem task tại Workbench|game_bridge\.describe\b')
    for p in git(root,'ls-files').splitlines():
        if p.startswith(('_update/','docs/')) or not p.endswith(('.py','.js','.html')): continue
        if not (root/p).is_file(): raise ValueError('Missing tracked source: '+p)
        s=changed.get(p,(root/p).read_bytes()).decode('utf-8-sig')
        hit=forbidden.search(s)
        if hit: raise ValueError(f'Unreviewed runtime caller/token: {p}:{s.count(chr(10), 0, hit.start())+1}: {hit.group(0)}')
    return original,changed

def write_atomic(p,data):
    fd,tmp=tempfile.mkstemp(dir=p.parent,prefix='.t10_20_')
    try:
        with os.fdopen(fd,'wb') as f: f.write(data)
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def main():
    ap=argparse.ArgumentParser(); mode=ap.add_mutually_exclusive_group(); mode.add_argument('--check',action='store_true');mode.add_argument('--apply',action='store_true');mode.add_argument('--rollback',action='store_true');ap.add_argument('--root',type=Path,default=Path(__file__).resolve().parent.parent);args=ap.parse_args();root=args.root.resolve(); backup=root/'_update'/'backup_t10_20';manifest=backup/'manifest.json'
    if args.rollback:
        record=json.loads(manifest.read_text(encoding='utf-8'))
        for p,h in record.items():
            if hashlib.sha256((root/p).read_bytes()).hexdigest()!=h: raise ValueError('Rollback refused: changed after apply: '+p)
        for p in record: write_atomic(root/p,(backup/'files'/p).read_bytes())
        print('Rollback complete; branch unchanged.');return
    old,new=load(root)
    require_clean_runtime(root)
    print(f'Pinned HEAD, {len(old)} files, Python compile, Node syntax, runtime token audit and tracked runtime cleanliness passed.')
    if not args.apply:return
    if manifest.exists():raise ValueError('Backup already exists; use a fresh staging folder or rollback first')
    branch=git(root,'branch','--show-current')
    if branch=='main':git(root,'switch','-c',BRANCH)
    elif branch!=BRANCH:raise ValueError('Switch to main at pinned HEAD or the dedicated cleanup branch')
    for p,data in old.items():
        target=backup/'files'/p;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
    manifest.write_text(json.dumps({p:hashlib.sha256(data).hexdigest() for p,data in new.items()},indent=2),encoding='utf-8')
    done=[]
    try:
        for p,data in new.items():write_atomic(root/p,data);done.append(p)
    except Exception:
        for p in done:write_atomic(root/p,old[p])
        raise
    print('Candidate applied. No device command, no commit/push. Review git diff before testing.')

if __name__=='__main__':
    try:main()
    except Exception as exc: print('STOP:',exc,file=sys.stderr);sys.exit(1)

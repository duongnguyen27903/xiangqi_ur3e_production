from pathlib import Path
import argparse, ast, hashlib, json, os, re, subprocess, tempfile

BASE='8122d335916c45e8431c719584bb9f2dfd9e44c6'
BRANCH='cleanup/game-physical-verification'
PINS={
 'server/game_manager.js':'7ba66bf56f8820203db83b0e6d41e8ae28c95fad',
 'server/server.js':'e1145cf52138370d9ebf64e4cb055604327f233f',
 'ui/workbench.py':'832ac725b3de68590b75dc64836375ddd3ab4824',
 'public/js/dashboard.js':'d5c85f5a351fdae15f940e8be0d3fb6fc10ac9e1',
 'ROADMAP.md':'e760cb6c3babca09660df29e3a9124cf27f5555b',
 'PROJECT_STATE.md':'513e6ece7286d013a09938553ebf9b4e6b81bbb2',
 'ARCHITECTURE.md':'34996bb2d1e595719c23b9ff77eaf123f8123e5a',
 'SYSTEM_DESCRIPTION.md':'459df5a0c40f39204f94b3f0765bf507ce5eb11b',
 'CHANGELOG.md':'2e285b5c21af9435b11e8169acd6750b038a56ed',
 'docs/tracking/decisions.md':'522a086a46b88079ad5a34cac81ed06c51338787',
}
CODE=[p for p in PINS if p.endswith(('.js','.py'))]
DOC='''\n\n## Game physical verification cleanup — candidate (06/12/2026)\n- Base main `8122d335916c45e8431c719584bb9f2dfd9e44c6` (T11.07A); last fully accepted ticket T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`. C11/C12, T10/T11, D10/D13, R01/T12. Remove obsolete YOLO verification wire field, server-side YOLO gate, post-motion camera verification state/timeout, and old hardware task dispatch. ONNX complete/fresh board consensus and logical board matching, legal move inference, simulation, existing device status and session/fault/stop logic remain. No replacement verifier or physical executor is installed. Hardware robot turns are explicitly unavailable; unexpected task completion cannot commit a hardware move. No fake success, no motion or driver/geometry/calibration changes. The next integration must independently establish safe execution and result verification.\n- Changed code: server/game_manager.js, server/server.js, ui/workbench.py, public/js/dashboard.js. GitHub source inspected at pinned base; terminal clone DNS unavailable. Local updater checks exact base/blobs, tracked cleanliness, edit anchors, Python AST/Node syntax and residual legacy markers before writing; no full runtime/hardware test or acceptance. Focused checks: 8/8 on a mirrored transformation of the exact fetched GitHub JS with injected dependencies (including syntax checks); 10/10 local updater helper checks on temporary Git fixtures. The local pinned updater will still run syntax and repository-wide residual-marker checks before writes. Full matching Development Assets unavailable. Excel STALE. No automatic commit/push. Historical docs/staging remain history.\n'''

def one(s,a,b=''):
    if s.count(a)!=1: raise ValueError(f'Expected exactly one anchor: {a[:100]!r}; got {s.count(a)}')
    return s.replace(a,b,1)

def section(s,a,b,new):
    if s.count(a)!=1 or s.count(b)!=1: raise ValueError(f'Nonunique section: {a!r}, {b!r}')
    i=s.index(a); j=s.index(b,i+len(a)); return s[:i]+new+s[j:]

def game(s):
    for a in ["const VERIFY_TIMEOUT = 45000;\n", "    this.latestVisionYolo = false;\n", "      latestVisionYolo: this.latestVisionYolo,\n", "    this.latestVisionYolo = this.latestVisionHardware && metadata.yoloVerified === true;\n", "      yoloVerified: this.latestVisionYolo,\n"]: s=one(s,a)
    s=one(s,'hardwareBoardMatches(board = this.state.board, requireYolo = false)','hardwareBoardMatches(board = this.state.board)')
    s=one(s,' && (!requireYolo || this.latestVisionYolo)','')
    s=one(s,'(p.robotDone ? p.doneAt + VERIFY_TIMEOUT : p.startedAt + TASK_TIMEOUT)','p.startedAt + TASK_TIMEOUT')
    s=one(s,'TASK_OR_CAMERA_VERIFY_TIMEOUT','TASK_TIMEOUT')
    s=s.replace('this.hardwareBoardMatches(this.state.board,true)','this.hardwareBoardMatches(this.state.board)')
    s=one(s,'snapshot camera / YOLO chưa khớp','snapshot camera chưa khớp')
    s=section(s,'    const pending = this.pendingRobotMove;\n    if (pending) {\n','    if (!this.cameraBaselineEstablished) {\n      if (this.hardwareBoardMatches()) {\n', '    // Physical execution is not integrated. Do not infer completion from vision.\n    if (this.pendingRobotMove) return;\n\n')
    s=section(s,"    if (this.executionMode === 'hardware' && (!this.hardwareArmed || !this.robotClientReady)) {\n", "    this.state.gameStatus = 'ROBOT_THINKING';\n    this.state.robotStatus = this.executionMode === 'simulation' ? 'SIMULATOR_READY' : 'PLANNING';", "    if (this.executionMode === 'hardware') {\n      if (this.state.gameStatus === 'ERROR') return;\n      this.state.gameStatus = 'WAITING_FOR_PICK_PLACE_CAPABILITY';\n      this.state.robotStatus = 'COMMISSIONING_REQUIRED';\n      this.state.lastError = 'Chưa tích hợp bộ thực thi và xác minh vật lý game mới.';\n      this.broadcast({type:'ROBOT_TASK_BLOCKED', reason:'GAME_EXECUTOR_NOT_INTEGRATED', message:this.state.lastError});\n      this.emitState();\n      return;\n    }\n\n")
    s=section(s,"    if (this.executionMode === 'hardware' && captured) {\n",'    const expectedBoard = Xiangqi.applyMove(this.state.board, move.from, move.to);\n','')
    s=one(s,', cameraVerified: false','')
    s=section(s,"    const robot = this.getRobotClient();\n    if (!robot || robot.readyState !== 1) {\n",'  handleRobotStatus(data) {\n','  }\n\n')
    s=section(s,'  handleRobotDone(data) {\n','  commitRobotMove() {\n',"  handleRobotDone(data) {\n    if (this.executionMode !== 'hardware' || !this.pendingRobotMove || data.taskId !== this.pendingRobotMove.taskId || this.state.gameStatus === 'ERROR') return;\n    // No physical result contract is installed; reject an unexpected completion.\n    this.failRobotMove(data.taskId, 'GAME_EXECUTOR_NOT_INTEGRATED');\n  }\n\n")
    s=one(s,"    if (this.executionMode === 'hardware' && (this.state.gameStatus !== 'VERIFYING' || !(pending.robotDone && pending.cameraVerified))) return;", "    if (this.executionMode !== 'simulation' || !pending.robotDone) return;")
    s=s.replace(", 'VERIFYING'",'')
    s=one(s,'UR3e chưa đủ điều kiện chạy chu trình gắp đặt đã nghiệm thu.','Chưa tích hợp bộ thực thi và xác minh vật lý game mới.')
    s=one(s,'Không gửi robot task vì chưa có capability gắp đặt đã nghiệm thu.','Không gửi robot task khi chưa tích hợp bộ thực thi game mới.')
    return s

def transform(p,s):
    if p=='server/game_manager.js': return game(s)
    if p=='server/server.js': return one(s,', yoloVerified: data.yoloVerified === true')
    if p=='ui/workbench.py': return one(s,',"yoloVerified":False')
    if p=='public/js/dashboard.js':
        s=one(s,"     if (/^ROBOT_BOARD_VERIFIED/.test(t)) return 'vision';\n" if "     if (/^ROBOT_BOARD_VERIFIED/.test(t)) return 'vision';\n" in s else "    if (/^ROBOT_BOARD_VERIFIED/.test(t)) return 'vision';\n")
        s=one(s,"    : state.gameStatus === 'VERIFYING' ? 'Đang xác minh'\n")
        s=one(s," || state.gameStatus === 'VERIFYING'")
        s=s.replace(", 'VERIFYING'",'').replace(",'VERIFYING'",'')
        s=one(s,"      els.robotProgress.style.width = '100%'; updateRobotStatus('VERIFYING', data.simulated ? 'Robot ảo đã hoàn thành' : 'Chờ camera xác minh bàn cờ');", "      if (!data.simulated) break;\n      els.robotProgress.style.width = '100%'; updateRobotStatus('SIMULATOR_READY', 'Robot ảo đã hoàn thành');")
        s=one(s,"    case 'ROBOT_BOARD_VERIFIED': addLog(`Camera xác nhận robot task ${data.taskId}`, 'info'); break;\n")
        return s
    return s.rstrip()+DOC

MARKERS=re.compile(r'\byoloVerified\b|\blatestVisionYolo\b|\brequireYolo\b|\bcameraVerified\b|\bROBOT_BOARD_VERIFIED\b|\bWAITING_CAMERA_VERIFICATION\b|\bVERIFY_TIMEOUT\b|[\'\"]VERIFYING[\'\"]')

def run(*args, cwd=None):
    return subprocess.check_output(args,cwd=cwd,stderr=subprocess.STDOUT)

def git(root,*args): return run('git',*args,cwd=root)
def sha(b): return hashlib.sha256(b).hexdigest()
def blob(b): return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()

def check_clean(root):
    # NUL-delimited status; do not strip status columns. Staging overlay is not runtime.
    for record in git(root,'status','--porcelain=v1','-z','--untracked-files=no','--no-renames').split(b'\0'):
        if not record: continue
        name=record[3:].decode('utf-8')
        if 'U' in record[:2].decode() or record[:2] in (b'AA',b'DD') or not (name=='update.bat' or name.startswith('_update/')):
            raise RuntimeError(f'Tracked local change/conflict: {record!r}')

def prepare(root):
    if git(root,'rev-parse','HEAD').decode().strip()!=BASE: raise RuntimeError('HEAD differs from pinned base; do not reset or force update.')
    check_clean(root)
    out={}; orig={}
    with tempfile.TemporaryDirectory() as tmp:
        for p,expected in PINS.items():
            data=git(root,'show',f'HEAD:{p}')
            if blob(data)!=expected: raise RuntimeError(f'Base blob mismatch: {p}')
            if git(root,'hash-object',f'--path={p}',p).decode().strip()!=expected: raise RuntimeError(f'Local blob mismatch: {p}')
            orig[p]=(root/p).read_bytes()
            text=data.decode('utf-8'); new=transform(p,text)
            if new==text: raise RuntimeError(f'No change: {p}')
            if p.endswith('.py'): ast.parse(new,filename=p)
            if p.endswith('.js'):
                q=Path(tmp)/Path(p).name; q.write_text(new,encoding='utf-8'); run('node','--check',str(q))
            if p in CODE and MARKERS.search(new): raise RuntimeError(f'Legacy marker remains: {p}: {MARKERS.search(new).group()}')
            out[p]=new.replace('\n','\r\n').encode('utf-8') if b'\r\n' in orig[p] and orig[p].count(b'\n')==orig[p].count(b'\r\n') else new.encode('utf-8')
        # Audit tracked executable source outside historical overlays/dev assets.
        for raw in git(root,'ls-files','-z').split(b'\0'):
            if not raw: continue
            p=raw.decode('utf-8')
            if p in CODE or p.startswith(('_update/','docs/','tests/','test/','node_modules/','.venv/')) or not p.endswith(('.py','.js')): continue
            data=git(root,'show',f'HEAD:{p}').decode('utf-8',errors='replace')
            m=MARKERS.search(data)
            if m: raise RuntimeError(f'Additional legacy caller requires review: {p}: {m.group()}')
    return orig,out

def replace_file(path,data):
    fd,name=tempfile.mkstemp(prefix='.game-cleanup-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f: f.write(data)
        os.replace(name,path)
    finally:
        if os.path.exists(name): os.unlink(name)

def main():
    ap=argparse.ArgumentParser(); modes=ap.add_mutually_exclusive_group(required=True)
    for m in ('check','apply','rollback'): modes.add_argument('--'+m,action='store_true')
    a=ap.parse_args(); root=Path(__file__).resolve().parents[1]; backup=root/'_update'/'game_cleanup_backup'
    if a.rollback:
        manifest=json.loads((backup/'manifest.json').read_text(encoding='utf-8'))
        if git(root,'rev-parse','HEAD').decode().strip()!=BASE: raise RuntimeError('Rollback refuses a different HEAD.')
        for p,h in manifest.items():
            if sha((root/p).read_bytes())!=h['after'] or sha((backup/p).read_bytes())!=h['before']: raise RuntimeError(f'Rollback conflict: {p}')
        for p in manifest: replace_file(root/p,(backup/p).read_bytes())
        print('Rollback done; branch retained.'); return
    orig,out=prepare(root)
    print('CHECK OK:',BASE, '\n'+'\n'.join(out))
    if a.check: return
    if backup.exists(): raise RuntimeError('Backup already exists; inspect it before a new apply.')
    current=git(root,'branch','--show-current').decode().strip()
    if current!=BRANCH: git(root,'switch','-c',BRANCH)
    backup.mkdir(parents=True)
    manifest={}
    for p in out:
        q=backup/p; q.parent.mkdir(parents=True,exist_ok=True); q.write_bytes(orig[p]); manifest[p]={'before':sha(orig[p]),'after':sha(out[p])}
    (backup/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    changed=[]
    try:
        for p in out:
            if (root/p).read_bytes()!=orig[p]: raise RuntimeError(f'Concurrent edit: {p}')
            replace_file(root/p,out[p]); changed.append(p)
    except BaseException:
        for p in reversed(changed): replace_file(root/p,orig[p])
        raise
    print('Applied to',BRANCH,'; no commit/push. Hardware game remains unavailable.')

if __name__=='__main__':
    try: main()
    except Exception as exc:
        print('BLOCKED:',exc); raise SystemExit(1)

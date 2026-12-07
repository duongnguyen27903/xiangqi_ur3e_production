from pathlib import Path
import argparse, hashlib, json, os, re, shutil, subprocess, tempfile

BASE='7b5536eab09615ba6c716f9ce2c0b992232855e8'
BLOBS={
 'server/game_manager.js':'da8b7ce31619c2061e7460d921ebd7cc8d10307b',
 'server/server.js':'d5ce5e509bd13a66ba1814be3a1144d9a191c622',
 'public/js/dashboard.js':'0ff6357ae8636733cb0dd44b3fa5513e9888e67e',
 'game_bridge/supervised_game.py':'c4f97f25933c994a8c08a6ca813c33022d4eb70b',
 'system/runtime.py':'a16250a57232004b795e9293fad7b8ee48c6fed5',
 'system/system_status.py':'abf5d886d15a2a589c01b129cf32ca2ec8da7fd2',
 'PROJECT_STATE.md':'9827cb0d11d5451d952fd5de4fe100f5f0376479',
 'ROADMAP.md':'3a17e0bc46261ae9c674a7181df6826fa0627166',
 'CHANGELOG.md':'373b99ad9e7841b46302b7afcb3aebc039668da0',
 'docs/tracking/decisions.md':'b3ff4f7de7d8ac4e4a728d5909dc8ee53e95fd04',
}
READ_ONLY={'game_bridge/game_cycle.py':'7ebdd2b1c3cfe736fed1178bb4afa81df9a43d3d'}

def one(s,a,b,n=1):
    if s.count(a)!=n: raise ValueError(f'Anchor count {s.count(a)} != {n}: {a[:130]!r}')
    return s.replace(a,b)

def method(s,name,fn):
    pat=rf'(?ms)^  (?:async )?{name}\([^\n]*\) \{{\n.*?^  \}}(?=\n)'
    m=list(re.finditer(pat,s))
    if len(m)!=1: raise ValueError('Method anchor: '+name)
    a=m[0]; return s[:a.start()]+fn(a.group())+s[a.end():]

def manager(s):
    s=one(s,"const HARDWARE_PROTOCOL = 'game-server-cycle-v2';","const HARDWARE_PROTOCOL = 'game-server-cycle-v3';")
    # A session state is distinct from a conservative exclusion latch.
    s=one(s,'  makeInitialState(board = Xiangqi.INITIAL_BOARD) {', '''  get hardwareArmed() { return this.armState === 'ARMED'; }
  get hardwareReserved() { return this.armState !== 'DISARMED' || this.robotArmPending || this.robotDisarmPending; }

  makeInitialState(board = Xiangqi.INITIAL_BOARD) {''')
    # Preserve the one actual positive ARM ACK; every other former true assignment is uncertainty.
    s=one(s,"    this.hardwareArmed = true;\n    if (this.robotHealth) this.robotHealth.armed = true;", "    this.armState = 'ARMED';\n    if (this.robotHealth) this.robotHealth.armed = true;")
    s=s.replace('this.hardwareArmed = true;', "this.armState = 'UNKNOWN';")
    s=one(s,"this.hardwareArmed = role === 'robot' ? true : this.hardwareArmed;", "this.armState = 'UNKNOWN';")
    s=s.replace('this.hardwareArmed = false;',"this.armState = 'DISARMED';")
    s=re.sub(r'^\s*this\.state\.hardwareArmed = [^\n]+;\n','\n',s,flags=re.M)
    s=one(s,'      hardwareArmed: this.hardwareArmed,','      hardwareArmed: this.hardwareArmed,\n      armState: this.armState,\n      hardwareReserved: this.hardwareReserved,')
    s=one(s,'      hardwareArmed: false,\n      lastError:', '      lastError:')
    s=s.replace('(this.hardwareArmed || this.robotArmPending || this.robotDisarmPending)','this.hardwareReserved')
    s=s.replace('(this.hardwareArmed || this.robotArmPending)', 'this.hardwareReserved')
    s=s.replace('(this.hardwareArmed || this.robotDisarmPending || armWasPending)', '(this.hardwareReserved || armWasPending)')
    s=s.replace('|| this.hardwareArmed || this.robotArmPending || this.robotDisarmPending ||','|| this.hardwareReserved ||')
    s=one(s,'if (!this.hardwareArmed && !this.robotArmPending) {','if (!this.hardwareReserved) {')
    s=one(s,'if (this.hardwareArmed) return;','if (this.hardwareArmed && !this.robotDisarmPending) return;\n    if (this.armState === \'UNKNOWN\') throw new Error(\'Trạng thái quyền robot chưa rõ; cần DISARM được xác nhận.\');')
    s=one(s,'} else if (this.hardwareArmed && !this.robotDisarmPending) {','} else if (this.hardwareReserved && !this.robotDisarmPending) {')
    s=one(s,"} else if (this.executionMode === 'hardware' && !this.hardwareArmed && !this.robotArmPending) {","} else if (this.executionMode === 'hardware' && !this.hardwareReserved) {")
    s=one(s,'} else if (!this.hardwareArmed) {','} else if (!this.hardwareReserved) {')
    # Camera disconnect while pending cannot prove release. Request DISARM explicitly.
    s=one(s,"if (role === 'camera') this.robotDisarmPending = true;", "if (role === 'camera') {\n        this.robotDisarmPending = true;\n        this.sendToRole('robot', { type: 'DISARM_ROBOT_CONTROLLER' });\n      }")
    s=one(s,"    if (this.robotHealth) {\n      this.robotHealth.ready = false;\n      this.robotHealth.armed = true;", "    if (this.robotHealth) {\n      this.robotHealth.ready = false;\n      this.robotHealth.armed = null;")
    s=one(s,"  handleRobotArmFailed(data = {}) {\n    this.robotArmPending = false;", "  handleRobotArmFailed(data = {}) {\n    if (!this.robotArmPending || this.robotDisarmPending || this.armState === 'UNKNOWN') return;\n    this.robotArmPending = false;")
    s=one(s,"  handleRobotDisarmed(data = {}) {\n    this.robotArmPending = false;", "  handleRobotDisarmed(data = {}) {\n    if (data.armed !== false || !this.robotDisarmPending) return;\n    this.robotArmPending = false;")
    s=one(s,"    this.robotDisarmPending = true;\n    this.state.robotStatus = 'DISARMING';", "    this.robotDisarmPending = true;\n    this.armState = 'UNKNOWN';\n    this.state.robotStatus = 'DISARMING';")
    # An attempted DISARM is not a positive grant. Mark all disarm-pending paths unknown.
    s=re.sub(r"(?m)^( +)this\.robotDisarmPending = true;\n(?!\s*this\.armState = 'UNKNOWN';)",lambda m:m.group(0)+m.group(1)+"this.armState = 'UNKNOWN';\n",s)
    s=one(s,"    if (this.executionMode === 'hardware' && !confirmed) throw new Error('Cần xác nhận đã kiểm tra thiết bị thực tế.');", "    if (this.executionMode === 'hardware' && !confirmed) throw new Error('Cần xác nhận đã kiểm tra thiết bị thực tế.');\n    if (this.executionMode === 'hardware' && this.hardwareReserved) throw new Error('Cần xác nhận DISARM trước khi khôi phục.');")
    # Any disarm pending state blocks new tasks even while the previous grant was valid.
    s=one(s,"if (this.state.currentTurn !== this.robotSide || this.state.gameStatus === 'FINISHED' || this.pendingRobotMove) return;", "if (this.state.currentTurn !== this.robotSide || ['FINISHED','ERROR'].includes(this.state.gameStatus) || this.pendingRobotMove) return;")
    s=one(s,"(!this.hardwareArmed || !this.robotClientReady)","(!this.hardwareArmed || this.robotDisarmPending || this.robotArmPending || !this.robotClientReady)")
    s=method(s,'startRobotTurn',lambda x:one(x,"      this.state.robotStatus = 'DISARMED';","      this.state.robotStatus = this.armState === 'UNKNOWN' ? 'ARM_UNKNOWN' : this.robotDisarmPending ? 'DISARMING' : this.armState;"))
    # Preserve strict physical-board evidence, remove opaque literal parameter from task callers.
    s=one(s,'''  hardwareBoardMatches(board = this.state.board, requireYolo = false) {
    return this.latestVisionHardware && (!requireYolo || this.latestVisionYolo) && Date.now() - this.latestVisionCapturedAt <= MAX_CAMERA_AGE &&
      Xiangqi.boardMatchesObservation(board, this.latestVisionBoard, 90);
  }''','''  hardwareBoardMatches(board = this.state.board) {
    return this.latestVisionHardware && Date.now() - this.latestVisionCapturedAt <= MAX_CAMERA_AGE &&
      Xiangqi.boardMatchesObservation(board, this.latestVisionBoard, 90);
  }

  verifiedTaskBoardMatches(board = this.state.board) {
    // Retain the existing independent position-evidence requirement until Vision supplies an equivalent contract.
    return this.hardwareBoardMatches(board) && this.latestVisionYolo === true;
  }''')
    s=one(s,'this.hardwareBoardMatches(this.state.board,true)','this.verifiedTaskBoardMatches(this.state.board)',4)
    s=one(s,'this.hardwareBoardMatches(pending.expectedBoard,true)','this.verifiedTaskBoardMatches(pending.expectedBoard)')
    s=one(s,'this.latestVisionHardware = false; this.latestVisionBoard = null;', 'this.latestVisionHardware = false; this.latestVisionYolo = false; this.latestVisionBoard = null;')
    # Distinct device and task admission. Missing/mismatched protocol cannot authorize a task.
    s=one(s,'this.robotClientReady = data.ready === true && data.connected === true && data.protocol === HARDWARE_PROTOCOL;', 'this.robotClientReady = data.task_ready === true && data.executor_available === true && data.ready === true && data.connected === true && data.protocol === HARDWARE_PROTOCOL;')
    s=one(s,'pick_place: data.protocol === HARDWARE_PROTOCOL && capabilities.pick_place === true && capabilities.gripper_control === true','pick_place: data.protocol === HARDWARE_PROTOCOL && data.executor_available === true && capabilities.pick_place === true && capabilities.gripper_control === true')
    s=one(s,'      ready: this.robotClientReady,\n      connected: data.connected === true,','      ready: this.robotClientReady,\n      device_ready: data.device_ready === true,\n      application_ready: data.ready === true,\n      executor_available: data.executor_available === true,\n      connected: typeof data.connected === \'boolean\' ? data.connected : null,')
    s=one(s,'      armed: data.armed === true,','      armed: typeof data.armed === \'boolean\' ? data.armed : null,')
    s=s.replace("type: 'HARDWARE_ARMED', hardwareArmed: true,", "type: 'HARDWARE_ARMED', armState: this.armState, hardwareReserved: this.hardwareReserved, hardwareArmed: true,")
    s=s.replace("type: 'HARDWARE_ARMED', hardwareArmed: false,", "type: 'HARDWARE_ARMED', armState: this.armState, hardwareReserved: this.hardwareReserved, hardwareArmed: false,")
    s=s.replace("type: 'HARDWARE_ARMED', hardwareArmed: this.hardwareArmed,", "type: 'HARDWARE_ARMED', armState: this.armState, hardwareReserved: this.hardwareReserved, hardwareArmed: this.hardwareArmed,")
    # Failure revokes admission locally even if sending the stop/disarm request fails.
    def fault(x):
        x=one(x,"      this.sendToRole('robot', { type: 'STOP_ROBOT_MOTION', reason: String(reason) });\n      this.sendToRole('robot', { type: 'DISARM_ROBOT_CONTROLLER' });", "      // Request cancellation; transport success does not prove a physical stop.")
        x=one(x,"    this.state.lastError = String(reason || 'ROBOT_ERROR');", "    this.state.lastError = String(reason || 'ROBOT_ERROR');\n    if (this.executionMode === 'hardware') {\n      try { this.sendToRole('robot', { type: 'STOP_ROBOT_MOTION', reason: String(reason) }); } catch (_) {}\n      if (!this.getRobotClient()) this.robotDisarmPending = false;\n      else try { this.sendToRole('robot', { type: 'DISARM_ROBOT_CONTROLLER' }); } catch (_) { this.robotDisarmPending = false; }\n    }")
        return x
    s=method(s,'failRobotMove',fault)
    s=one(s,"      this.sendToRole('robot', { type: 'STOP_ROBOT_MOTION', reason: 'TASK_TIMEOUT' });\n      this.failRobotMove(p.taskId, 'TASK_OR_CAMERA_VERIFY_TIMEOUT');", "      this.failRobotMove(p.taskId, 'TASK_OR_CAMERA_VERIFY_TIMEOUT');")
    # Pending tasks remain protected by every existing busy gate.
    s=s.replace("['ROBOT_MOVING',", "['ROBOT_TASK_PENDING', 'ROBOT_MOVING',")
    s=one(s,"this.state.robotStatus = this.executionMode === 'simulation' ? 'SIMULATOR_READY' : 'PLANNING';", "this.state.robotStatus = this.executionMode === 'simulation' ? 'SIMULATOR_READY' : 'CHOOSING_MOVE';")
    s=one(s,"type: 'ROBOT_TASK_STARTED', taskId,", "type: 'ROBOT_TASK_CREATED', taskId,")
    s=one(s,"    this.state.gameStatus = 'ROBOT_MOVING';\n    this.state.robotStatus = 'EXECUTING';", "    this.state.gameStatus = this.executionMode === 'simulation' ? 'ROBOT_MOVING' : 'ROBOT_TASK_PENDING';\n    this.state.robotStatus = this.executionMode === 'simulation' ? 'EXECUTING' : 'TASK_CREATED';")
    s=one(s,"    this.state.robotStatus = 'COMMAND_SENT';\n    this.broadcast({ type: 'ROBOT_STATUS', taskId, phase: 'COMMAND_SENT', message: 'Game Server đã điều phối yêu cầu; chờ phản hồi thiết bị.' });\n    this.emitState();\n    robot.send(JSON.stringify(command));", """    try {
      robot.send(JSON.stringify(command), error => {
        if (error && this.pendingRobotMove?.taskId === taskId && this.state.gameStatus !== 'ERROR') this.failRobotMove(taskId, 'ROBOT_SEND_FAILED');
      });
    } catch (error) {
      this.failRobotMove(taskId, 'ROBOT_SEND_FAILED');
      return;
    }
    if (this.state.gameStatus === 'ERROR') return;
    this.state.robotStatus = 'COMMAND_SENT';
    this.broadcast({ type: 'ROBOT_STATUS', taskId, phase: 'COMMAND_SENT', message: 'Đã gửi yêu cầu; chưa xác nhận thiết bị chuyển động.' });
    this.emitState();""")
    s=one(s,"    this.state.robotStatus = data.status || data.phase || 'EXECUTING';", """    if (this.executionMode === 'hardware') {
      if (data.revision !== this.pendingRobotMove.command.revision || this.pendingRobotMove.robotDone) return;
      // A phase is reported, not inferred from presence of a task.
      const phase = data.phase;
      if (typeof phase !== 'string' || !phase) return;
      if (phase === 'MOTION_STARTED') this.state.gameStatus = 'ROBOT_MOVING';
      this.state.robotStatus = phase;
    } else this.state.robotStatus = data.status || data.phase || 'UNKNOWN';""")
    if re.search(r'this\.hardwareArmed\s*=(?!=)',s): raise ValueError('Residual hardwareArmed assignment')
    return s

def bridge(s):
    s=one(s,"PROTOCOL = 'game-server-cycle-v2'","PROTOCOL = 'game-server-cycle-v3'\n# This revision contains no hardware game dispatcher. Explicit capability, not device feedback.\nEXECUTOR_UNAVAILABLE = 'Chưa tích hợp bộ thực thi game thật.'")
    s=one(s,"            # This bridge has no integrated physical game executor.\n            report = dict(report)\n            report['ready'] = False\n            report['reasons'] = list(dict.fromkeys([*report.get('reasons', []), 'Chưa tích hợp bộ thực thi game thật.']))\n            report['capabilities'] = dict(report.get('capabilities', {}), pick_place=False)\n            self.send({'type':'ROBOT_READY', 'protocol':PROTOCOL, 'armed':self.armed,\n                       'backend':'game server / execution unavailable', **report})", """            # Do not overwrite the device/application report. No executor is bound on this revision.
            executor_available = False
            self.send({**report, 'type':'ROBOT_READY', 'protocol':PROTOCOL, 'armed':self.armed,
                       'backend':'game server / execution unavailable', 'executor_available':executor_available,
                       'task_ready':bool(executor_available and report.get('ready') is True),
                       'reasons':list(dict.fromkeys([*(report.get('reasons') or []), EXECUTOR_UNAVAILABLE])),
                       'capabilities':dict(report.get('capabilities', {}), pick_place=executor_available)})""")
    s=one(s,"reasons.append('Chưa tích hợp bộ thực thi game thật.')",'reasons.append(EXECUTOR_UNAVAILABLE)')
    s=one(s,'import websocket','import websocket\nfrom game_bridge.game_cycle import decode_move')
    s=one(s,"""                    # No queued task, local button, automatic motion, or fake completion.
                    self.send({'type':'ROBOT_EXECUTION_FAILED','taskId':data.get('taskId'),
                               'revision':data.get('revision'),'status':'FAILED',
                               'message':'Chưa tích hợp bộ thực thi game thật; không phát lệnh thiết bị.'})""", """                    # Check the logical handoff before reporting its actual admission result.
                    reason, message = 'EXECUTOR_UNAVAILABLE', EXECUTOR_UNAVAILABLE
                    try:
                        state = self.state if isinstance(self.state, dict) else {}
                        decode_move(data, state.get('board'), state.get('revision'))
                        if data.get('beforeBoard') != state.get('board'):
                            raise ValueError('Before-board mismatch')
                    except (TypeError, ValueError) as exc:
                        reason, message = 'INVALID_GAME_TASK', str(exc)
                    else:
                        if not self.armed:
                            reason, message = 'SESSION_NOT_ARMED', 'Phiên game chưa được cấp quyền.'
                    self.send({'type':'ROBOT_EXECUTION_FAILED','taskId':data.get('taskId'),
                               'revision':data.get('revision'),'status':'FAILED',
                               'reason':reason,'message':message+' Không phát lệnh thiết bị.'})""")
    # STOP is cancellation intent, not a DISARM acknowledgement. Preserve separate command handling.
    s=one(s,"            elif kind in ('DISARM_ROBOT_CONTROLLER','STOP_ROBOT_MOTION'):","            elif kind == 'STOP_ROBOT_MOTION':\n                with self.lock:\n                    if self.ws is not ws: return\n                    self._revoke_locked()\n                    # No live executor on this base; no physical stop is claimed.\n            elif kind == 'DISARM_ROBOT_CONTROLLER':")
    return s

def runtime(s):
    s=one(s,"reasons = ['Chưa tích hợp bộ thực thi game thật.', *self.calibration_errors]",'reasons = list(self.calibration_errors)')
    s=one(s,"                camera['live_camera_warning'] = str(exc)","                camera['live_camera_warning'] = str(exc)\n                reasons.append(str(exc))")
    return s

def status(s):
    s=one(s,"        ready = bool(not busy and not reasons and arm.get('ready') is True and grip.get('ready') is True)","        device_ready = arm.get('ready') is True and grip.get('ready') is True\n        ready = bool(not busy and not reasons and device_ready)")
    s=one(s,"return {'ready':ready,'connected':arm.get('connected')", "return {'ready':ready,'device_ready':device_ready,'connected':arm.get('connected')")
    s=one(s,"'gripper_control':grip.get('ready') is True,'pick_place':ready", "'gripper_control':grip.get('ready') is True")
    return s

def server(s):
    return one(s,"stable: true, hardwareVerified: data.hardwareVerified === true", "stable: data.stable === true, hardwareVerified: data.hardwareVerified === true")

def dash(s):
    s=s.replace("['ROBOT_MOVING',", "['ROBOT_TASK_PENDING','ROBOT_MOVING',")
    s=one(s,"    : state.gameStatus === 'VERIFYING' ? 'Đang xác minh'", "    : state.gameStatus === 'ROBOT_TASK_PENDING' ? 'Chờ phản hồi nhiệm vụ robot'\n    : state.gameStatus === 'VERIFYING' ? 'Đang xác minh'")
    s=one(s,"state.robotDisarmPending ? 'ĐANG DISARM…' : state.hardwareArmed ? 'DISARM ROBOT'", "state.robotDisarmPending ? 'ĐANG DISARM…' : state.armState === 'UNKNOWN' ? 'XÁC NHẬN DISARM' : state.hardwareArmed ? 'DISARM ROBOT'")
    s=one(s,"state.gameStatus === 'ROBOT_MOVING' || state.gameStatus === 'VERIFYING' || (!state.hardwareArmed && !state.robotClientReady)","['ROBOT_TASK_PENDING','ROBOT_MOVING','VERIFYING'].includes(state.gameStatus) || (!state.hardwareReserved && !state.robotClientReady)")
    s=one(s,"els.arm.title = state.hardwareArmed ?", "els.arm.title = state.hardwareReserved ?")
    s=one(s,"|| state.hardwareArmed || state.robotDisarmPending);", "|| state.hardwareReserved || state.robotDisarmPending);")
    s=one(s,"els.arm.classList.toggle('btn-danger', !state.hardwareArmed);", "els.arm.classList.toggle('btn-danger', !state.hardwareReserved);")
    s=one(s,"els.arm.classList.toggle('btn-secondary', state.hardwareArmed);", "els.arm.classList.toggle('btn-secondary', state.hardwareReserved);")
    s=one(s,"if (state?.hardwareArmed) send({ type: 'DISARM_HARDWARE' });", "if (state?.hardwareReserved) send({ type: 'DISARM_HARDWARE' });")
    s=one(s,"updateRobotStatus('EXECUTING', `Robot di chuyển quân", "updateRobotStatus('TASK_CREATED', `Tạo nhiệm vụ chuyển quân")
    s=one(s,"updateRobotStatus(data.phase || 'EXECUTING', data.message || 'Robot đang di chuyển');", "updateRobotStatus(data.phase || 'UNKNOWN', data.message || 'Đang chờ phản hồi');")
    s=one(s,'data.phase || "EXECUTING"','data.phase || "UNKNOWN"')
    s=one(s,"case 'ROBOT_TASK_STARTED':", "case 'ROBOT_TASK_CREATED':")
    start=s.index("    case 'HARDWARE_ARMED':\n"); end=s.index("    case 'COMMAND_REJECTED':",start)
    s=s[:start]+'''    case 'HARDWARE_ARMED': {
      const armState = data.armState || 'UNKNOWN';
      if (state) { state.armState = armState; state.hardwareArmed = armState === 'ARMED'; state.hardwareReserved = data.hardwareReserved !== false; renderBoard(); }
      const message = armState === 'ARMED' ? 'Quyền phiên game đã được xác nhận' : armState === 'DISARMED' ? 'Quyền phiên game đã hủy' : 'Trạng thái quyền phiên chưa rõ; cần xác nhận DISARM';
      toast(message); addLog(message, armState === 'UNKNOWN' ? 'warn' : 'info');
      break;
    }
'''+s[end:]
    return s

NOTE='''\n\n## Stage 1 — Game Server / Bridge protocol (candidate)\n- Base main `7b5536eab09615ba6c716f9ce2c0b992232855e8`; last whole-ticket accepted T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`.\n- Separate confirmed ARM from UNKNOWN and exclusion; task pending is not physical motion. Protocol v3 requires explicit task readiness and executor availability. Device/application status is not overwritten by the bridge. Stop intent is separate from session DISARM ACK. Bridge validates the logical task through the existing game_cycle.decode_move before reporting rejection. No new device commands or motion authorization.\n- Existing fresh registered board and independent position evidence requirement retained; named server predicate replaces boolean argument. Vision publisher still lacks verified position evidence; next stage must provide it. Hardware game executor is not integrated and explicitly unavailable. No physical motion, capture, calibration, route, speed or device driver change.\n- Local updater validates exact Git base/blobs and syntax before writes, backup/rollback. 9/9 isolated Python/Node fragment and fixture checks passed; not full source execution. No full Windows, server/browser, or robot integration verified here. Candidate only; Excel tracker STALE; no auto commit/push.\n'''
TRANS={'server/game_manager.js':manager,'server/server.js':server,'public/js/dashboard.js':dash,'game_bridge/supervised_game.py':bridge,'system/runtime.py':runtime,'system/system_status.py':status}

def blob(b): return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def git(root,*args): return subprocess.check_output(['git','-C',str(root),*args])
def atomic(path,b):
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.stage1-')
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
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path.cwd());p.add_argument('--check',action='store_true');p.add_argument('--apply',action='store_true');p.add_argument('--rollback',action='store_true');a=p.parse_args();root=a.root.resolve();backup=root/'.stage1_backup_7b5536e'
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
if __name__=='__main__':main()

"""Single-owner, supervised game bridge. Network messages never start motion.

A trusted in-process commissioned authority is mandatory. The camera snapshot
is game evidence, not a safety sensor or a replacement for route verification.
"""
from copy import deepcopy
import json
import threading
import time
from urllib.parse import urlparse

import websocket
from project_config import robot_config
from robot_controller.game_cycle import decode_move
from robot_controller.resource_manager import ResourceManager
from robot_controller import ur3e_driver as arm_motion

PROTOCOL = 'supervised-cycle-v1'


class FullBoardConsensus:
    """Require consecutive identical complete observations, not per-cell fusion."""
    def __init__(self, count=4):
        self.count = max(3, int(count))
        self.reset()

    def reset(self):
        self.board = None
        self.n = 0
        self.timestamp = 0
        self.last_sent = 0
        self.yolo_timestamp = 0
        self.yolo_note = "Chưa đối chiếu YOLO."

    def observe(self, board, timestamp):
        if (len(board) != 10 or any(len(row) != 9 or 'UNKNOWN' in row for row in board)):
            self.reset()
            return False
        if board != self.board or timestamp <= self.timestamp or timestamp - self.timestamp > 4000:
            self.board, self.n = deepcopy(board), 0
            self.yolo_timestamp = 0
        self.n += 1
        self.timestamp = timestamp
        return self.n >= self.count

    def fresh(self):
        if self.n >= self.count and 0 <= int(time.time()*1000) - self.yolo_timestamp <= 5000:
            return deepcopy(self.board), self.yolo_timestamp
        return None, 0


class SupervisedGameBridge:
    def __init__(self, url, cycle, consensus, reset_vision, *, resources=None, invalidate_manual=None):
        parsed = urlparse(url)
        if parsed.scheme != 'ws' or parsed.hostname not in ('127.0.0.1','localhost','::1'):
            raise ValueError('Game hardware bridge requires local WebSocket')
        self.url, self.cycle = url, cycle
        self.consensus, self.reset_vision = consensus, reset_vision
        self.invalidate_manual = invalidate_manual
        self.lock = threading.RLock()
        self.ws = None
        self.state = None
        self.pending = None
        configured = getattr(cycle, 'resources', None)
        self.resources = resources if resources is not None else configured
        if self.resources is None:
            self.resources = ResourceManager(work_lock=cycle.work_lock)
        if self.resources.work_lock is not cycle.work_lock or (configured is not None and configured is not self.resources):
            raise ValueError('Game bridge and cycle must share the same ResourceManager lock')
        self._game_owner = self.resources.bind_game()
        self.cancel = threading.Event()
        self.halt = threading.Event()
        self.last = 'Chưa kết nối game.'
        self.thread = None
        self.serial = 0

    @property
    def armed(self):
        return self.resources.game_state().armed

    @property
    def active(self):
        return self.resources.game_state().active

    def _revoke_locked(self):
        # Call with bridge.lock. Revocation never waits on work_lock.
        self.cancel.set()
        self.pending = None
        self.resources.revoke_game(self._game_owner)

    def start(self):
        self.thread = threading.Thread(target=self._run, daemon=True, name='supervised-game-bridge')
        self.thread.start()

    def send(self, data):
        with self.lock:
            if self.ws is None:
                return False
            try:
                self.ws.send(json.dumps(data, ensure_ascii=False)); return True
            except Exception:
                self._revoke_locked(); return False

    def blockers(self):
        pp = self.cycle.pp
        reasons = []
        if not callable(getattr(self.cycle.authority,'prepare',None)):
            reasons.append('Thiếu commissioned route authority cho robot mang quân.')
        try:
            safety = robot_config(pp.reg.root)['safety']
            if any(safety.get(k) is not True for k in ('enable_motion','tcp_payload_verified','collision_review_verified')):
                reasons.append('Chưa nghiệm thu và cấp quyền motion/TCP-payload/collision trong cấu hình robot.')
            reg, key = pp.context()
            taught = pp.load()
            if set(taught.get('samples', {})) != {'pick','place'}:
                reasons.append('Chưa có đủ mẫu gắp và đặt cùng registration.')
            if not reg.get('live_camera_check'):
                reasons.append('Camera lock chưa được xác nhận trực tiếp.')
            top = pp.reg.piece_preview([], 'A0', 'A1')
            if (top.get('mapping_mode') != 'piece_top_plane' or not top.get('top_check_complete') or max(top.get('top_check_errors_mm',{}).values(), default=999) > 3):
                reasons.append('Chưa kiểm chứng ánh xạ mặt trên quân YOLO (E4/B7/I1).')
        except Exception as exc:
            reasons.append(str(exc))
        if not pp.grip.config or pp.grip.config[0] != 'hardware' or pp.grip.uncertain:
            reasons.append('Chưa có phiên SUSGRIP thật ổn định.')
        return reasons

    def readiness(self):
        # RTDE Receive + Dashboard queries only, separate from execution permission.
        # A slow network read must not hold the camera/work lock.
        with self.lock:
            if self.active or self.ws is None:
                return
            serial = self.serial
        pp = self.cycle.pp
        ip = None
        arm = {'connected': False, 'ready': False}
        grip = {'connected': False, 'ready': False}
        try:
            ip = pp.driver.direct_config_status()['robot_ip']
            with pp.driver.receive(ip) as rr:
                arm['connected'] = bool(rr.isConnected())
                if not arm['connected']:
                    raise RuntimeError('RTDE chưa kết nối')
                arm['telemetry'] = pp.driver.robot_snapshot(rr)
                arm_motion.state(rr, True)
            arm['remote_control'] = arm_motion.dashboard(ip, 'is in remote control').lower() == 'true'
            arm['program_state'] = arm_motion.dashboard(ip, 'programState')
            arm['ready'] = arm['remote_control'] and arm['program_state'].upper().startswith('STOPPED')
            if not arm['ready']:
                arm['note'] = 'Cần Remote Control và không có chương trình khác đang chạy.'
        except Exception as exc:
            arm['error'] = str(exc)
        if not self.cycle.work_lock.acquire(blocking=False):
            return
        try:
            with self.lock:
                if self.active or self.ws is None or serial != self.serial:
                    return
            reasons = self.blockers()  # retain all current physical admission checks
            if not arm['ready']:
                reasons.append('UR3e: '+arm.get('error', arm.get('note', 'Chưa sẵn sàng.')))
            try:
                if pp.grip.config and pp.grip.config[0] == 'hardware':
                    info = pp.grip.inspect()
                    grip['connected'] = True
                    status = info['status']
                    grip['telemetry'] = status
                    grip['ready'] = bool(not pp.grip.uncertain and info['verified'] and info['normal_mode'] and status['ready'] and not status['moving'] and not status['emcy'] and status['error'] == 0)
                    if not grip['ready']:
                        grip['note'] = 'SUSGRIP chưa READY.'
                else:
                    grip['note'] = 'Chưa mở phiên SUSGRIP thật.'
            except Exception as exc:
                grip['error'] = str(exc)
            if not grip['ready']:
                reasons.append(grip.get('error', grip.get('note', 'SUSGRIP chưa sẵn sàng.')))
            reasons = list(dict.fromkeys(reasons))
            ready = not reasons and arm['ready'] and grip['ready']
            with self.lock:
                if self.active or self.ws is None or serial != self.serial:
                    return
                self.send({'type':'ROBOT_READY','protocol':PROTOCOL,'ready':ready,'connected':arm['connected'],
                           'robot_ip':ip,'armed':self.armed,'backend':'supervised HardwareCycle','reasons':reasons,
                           'status':{'arm':arm,'gripper':grip},
                           'capabilities':{'rtde_motion_control':arm['ready'],'gripper_control':grip['ready'],'pick_place':ready}})
        finally:
            self.cycle.work_lock.release()

    def _open(self, ws):
        with self.lock:
            self.ws = ws; self.serial += 1; self.state = None
            self._revoke_locked()
            self.send({'type':'HELLO','role':'robot','client':PROTOCOL})

    def _close(self, ws, *_):
        with self.lock:
            if self.ws is not ws: return
            self.ws = None; self._revoke_locked()
            self.last = 'Mất WebSocket; kiểm tra robot trực tiếp. Không tự chạy lại.'

    def _message(self, ws, raw):
        try:
            with self.lock:
                if self.ws is not ws:
                    return
            data = json.loads(raw)
            kind = data.get('type')
            if kind == 'WELCOME':
                with self.lock:
                    if self.ws is not ws: return
                    self.state = data.get('state')
                # The existing health thread reads devices, not the WS receive thread.
            elif kind == 'BOARD_STATE':
                with self.lock:
                    if self.ws is not ws: return
                    self.state = data
            elif kind == 'ARM_ROBOT_CONTROLLER':
                # ARM reserves a game session, not RTDEControl. Never queue ARM
                # behind a long manual operation on the WebSocket receive thread.
                if not self.cycle.work_lock.acquire(blocking=False):
                    with self.lock:
                        if self.ws is ws:
                            self.send({'type':'ROBOT_ARM_FAILED','message':'Thiết bị đang bận; thử ARM lại khi tác vụ kết thúc.'})
                    return
                try:
                    with self.lock:
                        if self.ws is not ws:
                            return
                    reasons = self.blockers()
                    with self.lock:
                        if self.ws is not ws:
                            return
                        if reasons or self.active or self.pending is not None:
                            self.send({'type':'ROBOT_ARM_FAILED','message':'; '.join(reasons) or 'Bridge busy'})
                        else:
                            self.resources.arm_game(self._game_owner)
                            self.cancel.clear()
                            self.send({'type':'ROBOT_ARMED','armed':True})
                finally:
                    self.cycle.work_lock.release()
            elif kind in ('DISARM_ROBOT_CONTROLLER','STOP_ROBOT_MOTION'):
                with self.lock:
                    if self.ws is not ws: return
                    self._revoke_locked()
                    if not self.active:
                        self.send({'type':'ROBOT_DISARMED','armed':False,'message':'Không có chu trình đang chạy; quyền game đã hủy.'})
            elif kind == 'ROBOT_EXECUTE_MOVE':
                with self.lock:
                    if self.ws is not ws: return
                    if not self.armed or self.active or self.pending is not None or self.cancel.is_set():
                        self.send({'type':'ROBOT_EXECUTION_FAILED','taskId':data.get('taskId'),'status':'FAILED','message':'Bridge chưa ARM hoặc đang bận.'})
                    else:
                        self.pending = deepcopy(data)
                        self.pending['_received_ms'] = int(time.time()*1000)
                        self.last = 'Chờ xác nhận cục bộ đúng mã task.'
                        self.send({'type':'ROBOT_STATUS','taskId':data.get('taskId'),'phase':'AWAITING_LOCAL_CONFIRMATION','message':self.last})
        except Exception as exc:
            with self.lock:
                if self.ws is ws:
                    self.last = str(exc); self._revoke_locked()

    def _run(self):
        def health():
            while not self.halt.wait(3):
                if self.ws is not None: self.readiness()
        threading.Thread(target=health, daemon=True).start()
        while not self.halt.is_set():
            ws = websocket.WebSocketApp(self.url,on_open=self._open,on_message=self._message,on_close=self._close)
            try: ws.run_forever(ping_interval=10,ping_timeout=5)
            finally: self._close(ws)
            self.halt.wait(2)

    def reserved(self):
        with self.lock:
            return self.resources.game_state().reserved or self.pending is not None

    def describe(self):
        with self.lock:
            p = deepcopy(self.pending)
            if not p: return self.last, {}
            src, dst = p.get('from',{}), p.get('to',{})
            def cell(pos): return f"{chr(65+pos['r'])}{pos['c']}"
            note = f"Task {p['taskId']} | {cell(src)} → {cell(dst)} | {p['piece']}"
            if p.get('capturedPiece'):
                note += ' | Ăn quân hỗ trợ: khi robot ở Home, lấy riêng quân bị ăn khỏi ô đích; không di chuyển quân nguồn.'
            return note, {k:v for k,v in p.items() if not k.startswith('_')}

    def execute(self, task_id, confirmed, publishing):
        """Explicit local user action; a task cannot be replayed or self-start."""
        if not confirmed or not publishing:
            return 'Cần bật gửi game để có camera và xác nhận giám sát.', {}, False, ''
        with self.cycle.work_lock:
            with self.lock:
                p = deepcopy(self.pending)
                state = deepcopy(self.state or {})
                if not p or p.get('taskId') != str(task_id).strip() or not self.armed or self.active or self.cancel.is_set():
                    return 'Task không còn hợp lệ hoặc mã không khớp.', {}, False, ''
                if (state.get('executionMode') != 'hardware' or state.get('gameStatus') != 'ROBOT_MOVING' or
                    state.get('revision') != p.get('revision') or state.get('board') != p.get('beforeBoard') or
                    state.get('currentTurn') != p.get('robotSide')):
                    return 'Server state chưa khớp task; cập nhật rồi kiểm tra lại.', {}, False, ''
            reasons = self.blockers()
            if reasons: return '; '.join(reasons), {}, False, ''
            try:
                pre = deepcopy(p['beforeBoard'])
                cmd = deepcopy(p)
                if p.get('capturedPiece') is not None:
                    if p.get('operation') != 'CAPTURE_AND_MOVE': raise ValueError('Capture operation mismatch')
                    r,c = p['to']['r'],p['to']['c']
                    if pre[r][c] != p['capturedPiece'] or not p['capturedPiece'].startswith(p['humanSide']+'_'):
                        raise ValueError('Captured piece mismatch')
                    pre[r][c] = None
                    cmd.update(operation='PICK_AND_PLACE',capturedPiece=None)
                src,dst = decode_move(cmd,pre,state['revision'])
                observed,stamp = self.consensus.fresh()
                if observed != pre or stamp <= p['_received_ms']:
                    return 'Chờ camera mới đủ 90 ô khớp bàn trước gắp (nếu ăn quân, chỉ lấy quân bị ăn).', {}, False, ''
            except Exception as exc:
                return str(exc), {}, False, ''
            with self.lock:
                if not self.armed or self.cancel.is_set() or not self.pending or self.pending['taskId'] != p['taskId']:
                    return 'Task đã bị hủy.', {}, False, ''
                self.resources.begin_game_cycle(self._game_owner)
                self.pending = None; serial = self.serial
            report = {}
            try:
                if self.invalidate_manual is not None:
                    self.invalidate_manual()
                elif getattr(self.cycle.pp, "board", None) is not None:
                    self.cycle.pp.board.clear()
                self.reset_vision()  # no buffered game evidence during a cycle
                with self.lock:
                    if serial != self.serial or self.cancel.is_set() or not self.send({'type':'ROBOT_STATUS','taskId':p['taskId'],'phase':'EXECUTING','message':'Đang thực hiện chu trình thật có giám sát.'}):
                        raise RuntimeError('Game session cancelled before cycle start')
                report = self.cycle.run(src,dst,confirmed=True,publishing=False,cancelled=self.cancel.is_set,game_owner=self._game_owner)
                ok = (report.get('status') == 'complete' and report.get('completed') is True and report.get('home_reached') is True and not self.cancel.is_set())
                with self.lock:
                    if serial == self.serial:
                        self.send({'type':'ROBOT_EXECUTION_DONE' if ok else 'ROBOT_EXECUTION_FAILED','taskId':p['taskId'],'revision':p['revision'],'status':'SUCCESS' if ok else 'FAILED','cycleCompleted':ok,'homeReached':report.get('home_reached') is True,'cycleId':report.get('cycle_id'),'message':report.get('error','')})
                self.last = 'Chu trình hoàn tất; chờ ảnh mới xác minh.' if ok else 'Chu trình lỗi/bị chặn; không tự chạy lại.'
            except Exception as exc:
                self.last = str(exc)
                with self.lock:
                    if serial == self.serial: self.send({'type':'ROBOT_EXECUTION_FAILED','taskId':p['taskId'],'status':'FAILED','message':str(exc)})
            finally:
                try:
                    self.reset_vision()
                except Exception as exc:
                    with self.lock:
                        self.last = 'Lỗi reset camera: ' + str(exc)
                        self._revoke_locked()
                finally:
                    with self.lock:
                        self.resources.finish_game_cycle(self._game_owner)
                        if self.cancel.is_set() and serial == self.serial:
                            # ACK means session permission revoked, not certified safety.
                            self.send({'type':'ROBOT_DISARMED','armed':False,'message':'Chu trình đã trả về; kiểm tra trạng thái thực tế.'})
            return self.last, report, False, ''

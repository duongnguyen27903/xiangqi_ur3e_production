"""Supervised game protocol bridge. Network messages never start motion.

The current product cannot execute an unverified loaded route. The camera
snapshot is game evidence, not a safety sensor or a replacement for verification.
"""
from copy import deepcopy
import json
import threading
import time
from urllib.parse import urlparse

import websocket
from robot_controller.game_cycle import decode_move
from robot_controller.resource_manager import ResourceManager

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
    def __init__(self, url, cycle, consensus, reset_vision, *, resources=None, invalidate_manual=None,
                 status_provider):
        parsed = urlparse(url)
        if parsed.scheme != 'ws' or parsed.hostname not in ('127.0.0.1','localhost','::1'):
            raise ValueError('Game hardware bridge requires local WebSocket')
        self.url, self.cycle = url, cycle
        if not callable(status_provider):
            raise TypeError('System status provider required')
        self.status_provider = status_provider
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
        self._armed = False
        self._active = False
        self.cancel = threading.Event()
        self.halt = threading.Event()
        self.last = 'Chưa kết nối game.'
        self.thread = None
        self.serial = 0

    @property
    def armed(self):
        with self.lock:
            return self._armed

    @property
    def active(self):
        with self.lock:
            return self._active

    def _revoke_locked(self):
        # Call with bridge.lock. Revocation never waits on work_lock.
        self.cancel.set()
        self.pending = None
        self._armed = False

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
        return self.cycle.admission_report()['reasons']

    def readiness(self):
        with self.lock:
            if self.active or self.ws is None:
                return
            serial = self.serial
        report = self.status_provider()
        if report is None:
            return
        with self.lock:
            if self.active or self.ws is None or serial != self.serial:
                return
            self.send({'type':'ROBOT_READY', 'protocol':PROTOCOL, 'armed':self.armed,
                       'backend':'supervised HardwareCycle', **report})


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
                # ARM permits future game tasks, not idle-device reservation.
                # Never queue ARM behind a long operation on the WS thread.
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
                            self._armed = True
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
        """Pending or active game task, never an idle armed match."""
        with self.lock:
            return self.active or self.pending is not None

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
        if not self.cycle.work_lock.acquire(blocking=False):
            return 'BUSY: tác vụ phối hợp đang chạy; chưa thực thi yêu cầu, hãy gọi lại sau.', {'busy': True}, False, ''
        try:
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
                if self._active:
                    return 'Task đang chạy.', {}, False, ''
                self._active = True
                self.pending = None; serial = self.serial
            report = {}
            try:
                if self.invalidate_manual is not None:
                    self.invalidate_manual()
                self.reset_vision()  # no buffered game evidence during a cycle
                with self.lock:
                    if serial != self.serial or self.cancel.is_set() or not self.send({'type':'ROBOT_STATUS','taskId':p['taskId'],'phase':'EXECUTING','message':'Đang thực hiện chu trình thật có giám sát.'}):
                        raise RuntimeError('Game session cancelled before cycle start')
                report = self.cycle.run(src,dst,confirmed=True,publishing=False,cancelled=self.cancel.is_set)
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
                        self._active = False
                        if self.cancel.is_set() and serial == self.serial:
                            # ACK means session permission revoked, not certified safety.
                            self.send({'type':'ROBOT_DISARMED','armed':False,'message':'Chu trình đã trả về; kiểm tra trạng thái thực tế.'})
            return self.last, report, False, ''
        finally:
            self.cycle.work_lock.release()

"""Game Server session bridge; no local per-move approval or physical executor.

The current hardware game path is unavailable. Never promote camera evidence to motion permission.
"""
from copy import deepcopy
import json
import threading
import time
from urllib.parse import urlparse

import websocket
from game_bridge.game_cycle import decode_move, execute_capture

PROTOCOL = 'game-server-cycle-v4'
# This revision contains no hardware game dispatcher. Explicit capability, not device feedback.
EXECUTOR_UNAVAILABLE = 'Game Bridge chưa có bộ thực thi gắp đặt nối với chu trình vật lý.'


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

    def observe(self, board, timestamp):
        if (len(board) != 10 or any(len(row) != 9 or 'UNKNOWN' in row for row in board)):
            self.reset()
            return False
        if board != self.board or timestamp <= self.timestamp or timestamp - self.timestamp > 4000:
            self.board, self.n = deepcopy(board), 0
        self.n += 1
        self.timestamp = timestamp
        return self.n >= self.count

class SupervisedGameBridge:
    def __init__(self, url, task_lock, *, status_provider, cycle=None):
        parsed = urlparse(url)
        if parsed.scheme != 'ws' or parsed.hostname not in ('127.0.0.1','localhost','::1'):
            raise ValueError('Game hardware bridge requires local WebSocket')
        self.url, self.task_lock = url, task_lock
        if not callable(status_provider):
            raise TypeError('System status provider required')
        self.status_provider = status_provider
        self.cycle = cycle
        self._disarm_requested = None
        self.lock = threading.RLock()
        self.ws = None
        self.state = None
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
        # Call with bridge.lock. Revocation never waits on task_lock.
        self.cancel.set()
        self._armed = False

    def start(self):
        if self.thread is not None and self.thread.is_alive():
            return
        self.halt.clear()
        self.thread = threading.Thread(target=self._run, daemon=True, name='supervised-game-bridge')
        self.thread.start()

    def close(self):
        self.halt.set()
        with self.lock:
            self._revoke_locked()
            ws = self.ws
        if ws is not None:
            ws.close()
        if self.thread is not None and self.thread is not threading.current_thread():
            self.thread.join(3)

    def send(self, data):
        with self.lock:
            if self.ws is None:
                return False
            try:
                self.ws.send(json.dumps(data, ensure_ascii=False)); return True
            except Exception:
                self._revoke_locked(); return False

    def execution_status(self):
        if self.cycle is None:
            return {'available':False,'reason':EXECUTOR_UNAVAILABLE}
        return self.cycle.execution_status()

    def capture_status(self):
        if self.cycle is None or not callable(getattr(self.cycle, 'capture_status', None)):
            return {'available': False, 'reason': 'Chưa có chu trình ăn quân.'}
        return self.cycle.capture_status()

    def _task_worker(self, ws, serial, command, source, destination):
        task_id,revision=command['taskId'],command['revision']
        result=None; error=None; owned=False
        def progress(phase):
            with self.lock:
                if self.ws is ws and self.serial==serial and not self.cancel.is_set():
                    self.send({'type':'ROBOT_STATUS','taskId':task_id,'revision':revision,'phase':phase})
        try:
            owned=self.task_lock.acquire(blocking=False)
            if not owned: raise RuntimeError('Tài nguyên vật lý đang bận; không xếp hàng.')
            with self.lock:
                if self.ws is not ws or self.serial!=serial or not self.armed or self.cancel.is_set():
                    raise RuntimeError('Phiên game đã bị hủy.')
                confirmed=self.armed
            progress('COMMAND_ACCEPTED');progress('PLANNING')
            if command.get('operation') == 'CAPTURE_AND_MOVE':
                result=execute_capture(self.cycle,command,source,destination,confirmed=confirmed,
                                       cancelled=self.cancel.is_set,progress=progress)
            else:
                result=self.cycle.execute_game(source,destination,command=command,confirmed=confirmed,
                                               cancelled=self.cancel.is_set,progress=progress)
            if not isinstance(result,dict) or result.get('completed') is not True or result.get('home_reached') is not True:
                raise RuntimeError(result.get('error','Chu trình chưa hoàn thành.') if isinstance(result,dict) else 'Không nhận được kết quả chu trình.')
            if self.cancel.is_set(): raise RuntimeError('Nhiệm vụ đã hủy; cần xác minh trạng thái thật.')
        except BaseException as exc:
            error=str(exc) or type(exc).__name__
        finally:
            if owned: self.task_lock.release()
            with self.lock:
                self._active=False
                if error or self.cancel.is_set():
                    self._revoke_locked()
                    error=error or 'Nhiệm vụ đã hủy.'
                if self.ws is ws and self.serial==serial:
                    if error:
                        self.send({'type':'ROBOT_EXECUTION_FAILED','taskId':task_id,'revision':revision,
                                   'status':'FAILED','reason':error,'message':error})
                    else:
                        self.send({'type':'ROBOT_EXECUTION_DONE','taskId':task_id,'revision':revision,
                                   'status':'SUCCESS','cycleCompleted':result['completed'],'homeReached':result['home_reached']})
                if self._disarm_requested and not self.armed:
                    requested_ws,requested_serial=self._disarm_requested
                    self._disarm_requested=None
                    if self.ws is requested_ws and self.serial==requested_serial:
                        self.send({'type':'ROBOT_DISARMED','armed':False,'message':'Quyền game đã hủy; kiểm tra kết quả tác vụ nếu có lỗi.'})

    def readiness(self):
        with self.lock:
            if self.ws is None:
                return
            serial = self.serial
        report = self.status_provider()  # cache only; no device I/O
        if report is None:
            return
        with self.lock:
            if self.ws is None or serial != self.serial:
                return
            # Read-only telemetry has no authority and must not be suppressed by BUSY.
            self.send({'type':'SYSTEM_TELEMETRY', 'status':report.get('status',{}),
                       'busy':bool(report.get('busy') or self.task_lock.active), 'reasons':report.get('reasons',[])})
            # Do not feed transient in-cycle readiness into game admission.
            if self.active or self.task_lock.active:
                return
            # Do not overwrite the device/application report. No executor is bound on this revision.
            execution = self.execution_status()
            executor_available = execution['available']
            capture = self.capture_status()
            self.send({**report, 'type':'ROBOT_READY', 'protocol':PROTOCOL, 'armed':self.armed,
                       'backend':'fixed_pick_place_cycle', 'executor_available':executor_available,
                       'executor_reason':execution['reason'],
                       'task_ready':bool(executor_available and report.get('ready') is True),
                       'reasons':list(dict.fromkeys([*(report.get('reasons') or []), *([execution['reason']] if execution['reason'] else [])])),
                       'capture_reason':capture.get('reason'),
                       'capabilities':dict(report.get('capabilities', {}), pick_place=executor_available,
                                           capture=bool(executor_available and capture.get('available') is True))})


    def _open(self, ws):
        if self.halt.is_set():
            ws.close()
            return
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
                report=self.status_provider()
                with self.lock:
                    if self.ws is not ws: return
                    status=self.execution_status()
                    if not status['available'] or self.active or self.task_lock.active or not report or report.get('ready') is not True:
                        reason=status['reason'] or '; '.join((report or {}).get('reasons') or []) or 'Thiết bị chưa sẵn sàng.'
                        self.send({'type':'ROBOT_ARM_FAILED','message':reason})
                        return
                    self.cancel.clear();self._armed=True
                    self.send({'type':'ROBOT_ARMED','armed':self.armed,'robot_ip':report.get('robot_ip')})
            elif kind == 'STOP_ROBOT_MOTION':
                with self.lock:
                    if self.ws is not ws: return
                    self._revoke_locked()
                    # Cancellation reaches the executing cycle; do not claim physical stop here.
            elif kind == 'DISARM_ROBOT_CONTROLLER':
                with self.lock:
                    if self.ws is not ws: return
                    self._revoke_locked()
                    if self.active:
                        self._disarm_requested=(ws,self.serial)
                    else:
                        self.send({'type':'ROBOT_DISARMED','armed':False,'message':'Không có chu trình đang chạy; quyền game đã hủy.'})
            elif kind == 'ROBOT_EXECUTE_MOVE':
                with self.lock:
                    if self.ws is not ws: return
                    try:
                        state=self.state if isinstance(self.state,dict) else {}
                        src,dst=decode_move(data,state.get('board'),state.get('revision'))
                        if data.get('beforeBoard')!=state.get('board'):
                            raise ValueError('Before-board mismatch')
                        status=self.execution_status()
                        if not status['available']: raise RuntimeError(status['reason'])
                        if data.get('operation') == 'CAPTURE_AND_MOVE':
                            capture = self.capture_status()
                            if capture.get('available') is not True:
                                raise RuntimeError(capture.get('reason') or 'Capture unavailable')
                        if not self.armed or self.active or self.cancel.is_set():
                            raise RuntimeError('Phiên chưa ARM hoặc còn tác vụ chưa kết thúc.')
                    except (TypeError,ValueError,RuntimeError) as exc:
                        self.send({'type':'ROBOT_EXECUTION_FAILED','taskId':data.get('taskId'),
                                   'revision':data.get('revision'),'status':'FAILED','reason':str(exc) or type(exc).__name__,'message':str(exc) or type(exc).__name__})
                        return
                    self._active=True
                    try:
                        threading.Thread(target=self._task_worker,args=(ws,self.serial,deepcopy(data),src,dst),
                                         name='game-pick-place',daemon=True).start()
                    except BaseException:
                        self._active=False;self._revoke_locked();raise
        except Exception as exc:
            with self.lock:
                if self.ws is ws:
                    self.last = str(exc); self._revoke_locked()

    def _run(self):
        def health():
            while not self.halt.wait(3):
                if self.ws is not None:
                    try:
                        self.readiness()
                    except Exception as exc:
                        print('Game telemetry:', type(exc).__name__, str(exc), flush=True)
        threading.Thread(target=health, daemon=True).start()
        while not self.halt.is_set():
            ws = websocket.WebSocketApp(self.url,on_open=self._open,on_message=self._message,on_close=self._close)
            try: ws.run_forever(ping_interval=10,ping_timeout=5)
            finally: self._close(ws)
            self.halt.wait(2)

    def reserved(self):
        """Session-level exclusion while an authorized hardware match is active."""
        with self.lock:
            return self.armed or self.active

"""Game Server session bridge; no local per-move approval or physical executor.

The current hardware game path is unavailable. Never promote camera evidence to motion permission.
"""
from copy import deepcopy
import json
import threading
import time
from urllib.parse import urlparse

import websocket

PROTOCOL = 'game-server-cycle-v2'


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
    def __init__(self, url, task_lock, *, status_provider, admission_provider):
        parsed = urlparse(url)
        if parsed.scheme != 'ws' or parsed.hostname not in ('127.0.0.1','localhost','::1'):
            raise ValueError('Game hardware bridge requires local WebSocket')
        self.url, self.task_lock = url, task_lock
        if not callable(status_provider):
            raise TypeError('System status provider required')
        self.status_provider = status_provider
        if not callable(admission_provider):
            raise TypeError('Application admission provider required')
        self.admission_provider = admission_provider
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

    def blockers(self):
        return self.admission_provider()['reasons']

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
            if self.active or report.get('busy') or self.task_lock.active:
                return
            # This bridge has no integrated physical game executor.
            report = dict(report)
            report['ready'] = False
            report['reasons'] = list(dict.fromkeys([*report.get('reasons', []), 'Chưa tích hợp bộ thực thi game thật.']))
            report['capabilities'] = dict(report.get('capabilities', {}), pick_place=False)
            self.send({'type':'ROBOT_READY', 'protocol':PROTOCOL, 'armed':self.armed,
                       'backend':'game server / execution unavailable', **report})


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
                # ARM is session-level authorization, never per-move approval.
                # Never queue ARM behind a long operation on the WS thread.
                if not self.task_lock.acquire(blocking=False):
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
                        reasons = list(reasons)
                        reasons.append('Chưa tích hợp bộ thực thi game thật.')
                        self.send({'type':'ROBOT_ARM_FAILED','message':'; '.join(dict.fromkeys(reasons))})
                finally:
                    self.task_lock.release()
            elif kind in ('DISARM_ROBOT_CONTROLLER','STOP_ROBOT_MOTION'):
                with self.lock:
                    if self.ws is not ws: return
                    self._revoke_locked()
                    if not self.active:
                        self.send({'type':'ROBOT_DISARMED','armed':False,'message':'Không có chu trình đang chạy; quyền game đã hủy.'})
            elif kind == 'ROBOT_EXECUTE_MOVE':
                with self.lock:
                    if self.ws is not ws: return
                    # No queued task, local button, automatic motion, or fake completion.
                    self.send({'type':'ROBOT_EXECUTION_FAILED','taskId':data.get('taskId'),
                               'revision':data.get('revision'),'status':'FAILED',
                               'message':'Chưa tích hợp bộ thực thi game thật; không phát lệnh thiết bị.'})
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

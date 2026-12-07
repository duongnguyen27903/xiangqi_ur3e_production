"""Game Server session bridge; no local per-move approval or physical executor.

The current hardware game path is unavailable. Never promote camera evidence to motion permission.
"""
from copy import deepcopy
import json
import threading
import time
from urllib.parse import urlparse

import websocket
from game_bridge.game_cycle import decode_move

PROTOCOL = 'game-server-cycle-v3'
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
    def __init__(self, url, task_lock, *, status_provider):
        parsed = urlparse(url)
        if parsed.scheme != 'ws' or parsed.hostname not in ('127.0.0.1','localhost','::1'):
            raise ValueError('Game hardware bridge requires local WebSocket')
        self.url, self.task_lock = url, task_lock
        if not callable(status_provider):
            raise TypeError('System status provider required')
        self.status_provider = status_provider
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
        # This bridge does not yet dispatch physical tasks. One truthful source
        # for the missing integration; do not mistake device READY for capability.
        return {'available': False, 'reason': EXECUTOR_UNAVAILABLE}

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
            self.send({**report, 'type':'ROBOT_READY', 'protocol':PROTOCOL, 'armed':self.armed,
                       'backend':'game server / execution unavailable', 'executor_available':executor_available,
                       'executor_reason':execution['reason'],
                       'task_ready':bool(executor_available and report.get('ready') is True),
                       'reasons':list(dict.fromkeys([*(report.get('reasons') or []), execution['reason']])),
                       'capabilities':dict(report.get('capabilities', {}), pick_place=executor_available)})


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
                # No game dispatcher: reject without polling devices, acquiring a
                # physical task lock, or pretending to grant session authority.
                with self.lock:
                    if self.ws is not ws: return
                    self.send({'type':'ROBOT_ARM_FAILED','message':self.execution_status()['reason']})
            elif kind == 'STOP_ROBOT_MOTION':
                with self.lock:
                    if self.ws is not ws: return
                    self._revoke_locked()
                    # No live executor on this base; no physical stop is claimed.
            elif kind == 'DISARM_ROBOT_CONTROLLER':
                with self.lock:
                    if self.ws is not ws: return
                    self._revoke_locked()
                    if not self.active:
                        self.send({'type':'ROBOT_DISARMED','armed':False,'message':'Không có chu trình đang chạy; quyền game đã hủy.'})
            elif kind == 'ROBOT_EXECUTE_MOVE':
                with self.lock:
                    if self.ws is not ws: return
                    # Check the logical handoff before reporting its actual admission result.
                    reason, message = 'EXECUTOR_UNAVAILABLE', self.execution_status()['reason']
                    try:
                        state = self.state if isinstance(self.state, dict) else {}
                        decode_move(data, state.get('board'), state.get('revision'))
                        if data.get('beforeBoard') != state.get('board'):
                            raise ValueError('Before-board mismatch')
                    except (TypeError, ValueError) as exc:
                        reason, message = 'INVALID_GAME_TASK', str(exc)
                    self.send({'type':'ROBOT_EXECUTION_FAILED','taskId':data.get('taskId'),
                               'revision':data.get('revision'),'status':'FAILED',
                               'reason':reason,'message':message+' Không phát lệnh thiết bị.'})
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

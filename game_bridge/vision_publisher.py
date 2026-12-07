"""Game transport consumes observations; never invokes a camera, model or UI."""
import os
import json
import threading
import time
import websocket
from vision.temporal_stabilizer import TemporalBoardStabilizer
from game_bridge.supervised_game import FullBoardConsensus


class WebSocketPublisher:
    def __init__(self, url, raw, task_lock):
        self.url, self.raw, self.task_lock = url, raw, task_lock
        self._lock = threading.Lock()
        self._pending = {}  # separate latest slots for raw diagnostic and accepted snapshot
        self._stop = threading.Event()
        self._thread = None
        self.connected = False
        self.last_error = None

    def start(self):
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name='xiangqi-ws-publisher', daemon=True)
        self._thread.start()

    def close(self):
        self._stop.set()
        self.clear()
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(5)

    def publish(self, payload, generation, *, stamp=None, epoch=None):
        if payload['type'] not in ('BOARD_SNAPSHOT','VISION_OBSERVATION'):
            raise ValueError('Unexpected vision message')
        if payload['type'] == 'BOARD_SNAPSHOT' and (stamp is None or epoch is None):
            raise ValueError('Snapshot requires captured task epoch')
        with self._lock:
            self._pending[payload['type']] = (payload,generation,stamp,epoch)

    def clear(self, kind=None):
        with self._lock:
            if kind is None:
                self._pending.clear()
            else:
                self._pending.pop(kind,None)

    def _drain(self):
        with self._lock:
            pending = self._pending
            self._pending = {}
        return list(pending.values())

    def eligible(self, record):
        payload,generation,stamp,epoch = record
        age = int(time.time()*1000)-payload['timestamp']
        if not 0 <= age <= 5000 or not self.raw.generation_valid(generation):
            return False
        if payload['type'] == 'BOARD_SNAPSHOT':
            with self.task_lock.observation(stamp) as current_epoch:
                return current_epoch is not None and current_epoch == epoch
        return True

    def status_text(self):
        if self.connected:
            return f'WebSocket: CONNECTED → {self.url}'
        if self.last_error:
            return f'WebSocket: RECONNECTING ({self.last_error})'
        return f'WebSocket: CONNECTING → {self.url}'

    def _run(self):
        while not self._stop.is_set():
            conn = None
            try:
                conn = websocket.create_connection(self.url,timeout=3)
                conn.send(json.dumps({'type':'HELLO','role':'camera','client':'board_publication'}))
                welcome = json.loads(conn.recv())
                if welcome.get('type') != 'WELCOME' or welcome.get('role') != 'camera':
                    raise RuntimeError(welcome.get('message','Camera role not acknowledged'))
                conn.settimeout(.2)
                self.connected, self.last_error = True, None
                print('[Vision WS] Connected',self.url,flush=True)
                while not self._stop.is_set():
                    for record in self._drain():
                        if not self._stop.is_set() and self.eligible(record):
                            conn.send(json.dumps(record[0],ensure_ascii=False,allow_nan=False))
                    try:
                        reply = conn.recv()
                        if not reply:
                            raise RuntimeError('Camera WebSocket closed')
                        msg = json.loads(reply)
                        if msg.get('type') == 'ERROR':
                            print('[Vision WS] Server error:',msg.get('message'),flush=True)
                    except websocket.WebSocketTimeoutException:
                        pass
                    self._stop.wait(.03)
            except Exception as exc:
                self.last_error = str(exc)[:160]
                print('[Vision WS] Disconnected:',self.last_error,flush=True)
            finally:
                self.connected = False
                if conn is not None:
                    try:
                        conn.close(timeout=.2)
                    except Exception:
                        pass
            self._stop.wait(1)


class BoardPublication:
    """Independent consumer: live observations, unverified stable boards, registered consensus.

    Raw diagnostics never enter game rules. Only the pre-existing BOARD_SNAPSHOT
    protocol can change game state, and the server still rejects unverified boards
    in hardware mode. No physical authority is created by this class.
    """
    def __init__(self, raw, source, publisher, task_lock, stable_frames):
        self.raw,self.source,self.publisher,self.task_lock = raw,source,publisher,task_lock
        self.live = TemporalBoardStabilizer(
            window_size=int(os.getenv('BOARD_STABLE_WINDOW','7')),
            min_votes=int(os.getenv('BOARD_STABLE_MIN_VOTES',str(stable_frames))),
            min_ratio=float(os.getenv('BOARD_STABLE_MIN_RATIO','0.55')),
            min_known_cells=int(os.getenv('BOARD_MIN_KNOWN_CELLS','72')),
            republish_seconds=float(os.getenv('BOARD_REPUBLISH_SECONDS','4.0')))
        self.registered = FullBoardConsensus(stable_frames)
        self._key = None
        self._epoch = None
        self._generation = None
        self._had_registered = False
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run,name='board-publication',daemon=True)
        self._thread.start()

    def close(self):
        self._stop.set()
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(2)
        self.publisher.clear()

    def _reset(self):
        self.live.reset()
        self.registered.reset()
        self._had_registered = False
        self.publisher.clear('BOARD_SNAPSHOT')

    def _run(self):
        while not self._stop.is_set():
            try:
                self.step(self.source.latest())
            except Exception as exc:
                self._reset()
                print('Board publication:',type(exc).__name__,str(exc),flush=True)
            self._stop.wait(.1)

    def step(self, observation):
        if observation is None or not self.raw.generation_valid(observation.generation) or not 0 <= time.monotonic()-observation.received_monotonic <= 5:
            self._reset()
            self.publisher.clear('VISION_OBSERVATION')
            self._generation = self._epoch = None
            return
        key = (observation.generation,observation.sequence)
        if key == self._key:
            return
        self._key = key
        if observation.generation != self._generation:
            self._reset()
            self._epoch = None
            self._generation = observation.generation
        ms = observation.received_ms
        common = {'source':'realsense_d435i','sequence':ms,'timestamp':ms}
        self.publisher.publish({'type':'VISION_OBSERVATION',**common,'board':observation.board,
            'knownCells':observation.report['known_cells'],'lockOk':observation.report['lock_ok'],
            'note':observation.report['note'],'corners':observation.corners,
            'driftPx':observation.report.get('drift_px'),'driftLimitPx':observation.report.get('drift_limit_px'),
            'hardwareVerified':False,'motionAuthorized':False},observation.generation)
        # Same task-epoch admission as T11.08 for stable snapshots. No network I/O here.
        with self.task_lock.observation(observation.received_monotonic) as epoch:
            if epoch is None:
                self._reset()
                self._epoch = None
                return
            if epoch != self._epoch:
                self._reset()
                self._epoch = epoch
            rb = observation.registered_board if observation.report.get('lock_ok') is True else None
            if rb is None:
                self.registered.reset()
                if self._had_registered:
                    self.publisher.clear('BOARD_SNAPSHOT')
                self._had_registered = False
                strict = False
            else:
                self._had_registered = True
                strict = self.registered.observe(rb,ms)
            fused = self.live.observe(observation.board)
            payload = None
            if strict and ms-self.registered.last_sent >= 2000:
                self.registered.last_sent = ms
                payload = {'type':'BOARD_SNAPSHOT',**common,'stable':True,'hardwareVerified':True,
                           'yoloVerified':False,'knownCells':90,'board':rb}
            elif fused is not None and not strict:
                payload = {'type':'BOARD_SNAPSHOT',**common,'stable':True,'hardwareVerified':False,
                           'yoloVerified':False,'knownCells':fused['known_cells'],
                           'confidence':fused['confidence'],'board':fused['board']}
            if payload is not None:
                self.publisher.publish(payload,observation.generation,stamp=observation.received_monotonic,epoch=epoch)

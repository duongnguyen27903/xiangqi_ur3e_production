"""Local SUSGRIP operations and acknowledgement. Physical callers coordinate their tasks."""
import math
from threading import Event, Lock, RLock, Thread
from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import Optional, Tuple
from susgrip_control import GripperController
from susgrip_control.controller import integer


@contextmanager
def _try_work(lock, message='BUSY: coordinated operation in progress; no command queued'):
    """Nonwaiting admission; the caller must explicitly submit a new request."""
    if not lock.acquire(blocking=False):
        raise RuntimeError(message)
    try:
        yield
    finally:
        lock.release()


@dataclass(frozen=True)
class GripperState:
    config: Optional[Tuple[str, str, int, int]] = None
    uncertain: bool = False
    command_pending: bool = False


class GripperSession:
    AUTO_CONNECT_INTERVAL_S = 3.0

    def __init__(self, factory=GripperController):
        self.factory = factory
        self._state_lock = Lock()
        self._gripper_state = GripperState()
        self.lock = RLock()  # local serial I/O and connection state
        self._operation_lock = Lock()
        self.driver = None
        self.startup_attempted = False
        self.startup_error = None
        self.auto_connect_enabled = False
        self.auto_connect_attempts = 0
        self._auto_stop = Event()
        self._auto_thread = None

    def _state_snapshot(self):
        with self._state_lock:
            return self._gripper_state

    def _connected(self, config):
        with self._state_lock:
            if self._gripper_state.config is not None:
                raise RuntimeError('Gripper session already connected')
            self._gripper_state = replace(self._gripper_state, config=tuple(config))

    def _command_started(self):
        with self._state_lock:
            state = self._gripper_state
            if state.config is None or state.config[0] != 'hardware' or state.uncertain:
                raise RuntimeError('No verified hardware session available for a new command')
            self._gripper_state = replace(state, uncertain=True, command_pending=True)

    def _command_acknowledged(self):
        with self._state_lock:
            state = self._gripper_state
            if not state.command_pending:
                raise RuntimeError('No pending hardware command to acknowledge')
            self._gripper_state = replace(state, uncertain=False, command_pending=False)

    def _mark_uncertain(self):
        """A failed hardware operation is not evidence of a safe release."""
        with self._state_lock:
            self._gripper_state = replace(self._gripper_state, uncertain=True, command_pending=False)

    def _disconnected(self, *, verified):
        with self._state_lock:
            # Only the existing verified disconnect path clears uncertainty.
            state = self._gripper_state
            hardware = state.config is not None and state.config[0] == 'hardware'
            self._gripper_state = GripperState(uncertain=(not verified and (state.uncertain or hardware)))

    @property
    def busy(self):
        """Local SUSGRIP operation, not a claim about arm movement."""
        return self._operation_lock.locked()

    @contextmanager
    def _operation(self):
        if self.busy:
            raise RuntimeError('BUSY: SUSGRIP operation already running')
        with _try_work(self._operation_lock, 'BUSY: SUSGRIP operation already running'), _try_work(self.lock, 'BUSY: SUSGRIP serial I/O'):
            yield

    @property
    def config(self):
        return self._state_snapshot().config

    @property
    def uncertain(self):
        return self._state_snapshot().uncertain

    def require_empty_idle_feedback(self):
        """Task preflight only; NONE is an indication, not physical proof of an empty tool.

        A caller executing an empty-tool route must retain the coordinated-work
        exclusion and existing supervised physical empty-tool/route confirmation.
        This read-only check never grants motion authority or clears uncertainty.
        """
        with _try_work(self.lock):
            state = self._state_snapshot()
            if state.uncertain or state.command_pending:
                raise RuntimeError('SUSGRIP: kết quả lệnh trước chưa xác định.')
            if self.busy:
                raise RuntimeError('BUSY: SUSGRIP đang thực hiện tác vụ.')
            if state.config is None:
                if self.driver is not None:
                    raise RuntimeError('SUSGRIP: dữ liệu kết nối không nhất quán.')
                return  # Existing supervised empty-tool route when no app connection.
            if state.config[0] == 'simulation':
                return  # Simulation is not evidence about the real tool.
            if state.config[0] != 'hardware':
                raise RuntimeError('SUSGRIP: chế độ không hợp lệ.')
            info = self.inspect()
            status = info['status']
            if not (info['verified'] is True and info['normal_mode'] is True
                    and status['ready'] is True and status['moving'] is False
                    and status['emcy'] is False and status['error'] == 0):
                raise RuntimeError('SUSGRIP: chưa đứng yên hoặc có lỗi.')
            if (status['object_code'] != 0 or status['object_state'] != 'NONE'
                    or not math.isfinite(status['position_mm'])):
                raise RuntimeError('SUSGRIP: phản hồi chưa phù hợp với tuyến tay gắp rỗng.')

    def connect(self, mode, port, slave, baud, *, _automatic=False):
        with self._operation():
            if not _automatic:
                self.pause_auto_connect()
            if self.driver is not None:
                raise RuntimeError('Đã kết nối. Ngắt kết nối trước khi đổi cấu hình.')
            if mode not in ('simulation', 'hardware') or (self.uncertain and mode != 'hardware'):
                raise ValueError('Cần kiểm tra lại tay gắp thật trước khi đổi chế độ.')
            port = str(port).strip()
            slave = integer(slave, 1, 247, 'ID')
            baud = integer(baud, 1, 10000000, 'baud')
            g = self.factory(mode=mode, port=port, slave=slave, baud=baud)
            try:
                g.connect()
                info = g.inspect()
                limits = g.position_limits(info['offset_mm'])
            except Exception:
                try:
                    g.disconnect()
                except Exception:
                    if mode == 'hardware':
                        self._mark_uncertain()
                    raise
                raise
            self._connected((mode, port, slave, baud))
            self.driver = g
            self.startup_error = None
            return self._report(info, limits=limits, outcome='connected_read_only')

    def _require(self):
        if self.driver is None:
            raise RuntimeError('Chưa kết nối tay gắp.')
        return self.driver

    def _report(self, info, limits=None, outcome=None):
        return {**info, 'connection':list(self.config), 'limits_mm':list(limits if limits is not None else self.driver.position_limits(info['offset_mm'])), 'outcome':outcome, 'grasp_verified':False}

    def inspect(self, *, wait_for_io=False):
        # A synchronous task may wait for the current bounded serial read.
        # Device commands remain nonwaiting; no motion is queued here.
        with (self.lock if wait_for_io else _try_work(self.lock, 'BUSY: SUSGRIP serial I/O')):
            return self._report(self._require().inspect())

    def pause_auto_connect(self):
        """Operator opts out of pending startup connection for this process."""
        with self.lock:
            self._auto_stop.set()

    def _auto_connect_once(self, settings):
        """Only establish a missing initial session. Never recover a command."""
        if not self.lock.acquire(blocking=False):
            return
        try:
            if self._auto_stop.is_set():
                return
            state = self._state_snapshot()
            if self.driver is not None or state.config is not None or state.uncertain or state.command_pending:
                self._auto_stop.set()
                return
            self.auto_connect_attempts += 1
            previous_error = self.startup_error
            try:
                self.connect('hardware', settings['port'], settings['slave'], settings['baud'], _automatic=True)
            except Exception as exc:
                self.startup_error = str(exc) or type(exc).__name__
                if self._state_snapshot().uncertain:
                    self._auto_stop.set()
                if self.startup_error != previous_error:
                    print('SUSGRIP auto-connect:', self.startup_error, flush=True)
            else:
                self._auto_stop.set()
                print('SUSGRIP auto-connect: connected (read only)', flush=True)
        finally:
            self.lock.release()

    def _auto_connect_loop(self, settings):
        while not self._auto_stop.wait(self.AUTO_CONNECT_INTERVAL_S):
            self._auto_connect_once(settings)

    def connect_at_startup(self, settings, *, config_error=None):
        """Try now, then retry initial read-only connection while idle."""
        with self.lock:
            if self.startup_attempted:
                return
            self.startup_attempted = True
            self.startup_error = config_error
            self.auto_connect_enabled = not config_error and bool(settings['auto_connect'])
            if not self.auto_connect_enabled or self._auto_stop.is_set():
                return
            settings = dict(settings)
            self._auto_connect_once(settings)
            if not self._auto_stop.is_set():
                self._auto_thread = Thread(target=self._auto_connect_loop, args=(settings,),
                                           name='susgrip-initial-connect', daemon=True)
                self._auto_thread.start()

    def session_status(self):
        """Application-owned session state only, no serial request."""
        state = self._state_snapshot()
        startup_error = self.startup_error
        initialized = self.driver is not None
        config = state.config
        result = {'config': list(config) if config else None,
                  'driver_initialized': initialized,
                  'uncertain': state.uncertain, 'command_pending': state.command_pending, 'busy': self.busy,
                  'startup_attempted': self.startup_attempted,
                  'auto_connect_enabled': self.auto_connect_enabled,
                  'auto_connect_pending': bool(self.auto_connect_enabled and not self._auto_stop.is_set()),
                  'auto_connect_attempts': self.auto_connect_attempts,
                  'startup_error': startup_error, 'blocker': None}
        if not config or config[0] != 'hardware' or not initialized:
            result['blocker'] = ('SUSGRIP: '+startup_error if startup_error else
                                 'SUSGRIP: chưa mở phiên hardware trong ứng dụng.')
            if result['auto_connect_pending']:
                result['blocker'] += ' Đang tự thử lại khi rảnh.'
            elif state.uncertain:
                result['blocker'] += ' Trạng thái chưa xác minh; không tự kết nối lại.'
            elif self.startup_attempted and not self.auto_connect_enabled and not startup_error:
                result['blocker'] += ' auto_connect=false trong cấu hình.'
            elif self.auto_connect_enabled and self._auto_stop.is_set():
                result['blocker'] += ' Tự kết nối đã dừng trong phiên ứng dụng.'
        elif state.uncertain:
            result['blocker'] = 'SUSGRIP: trạng thái lệnh chưa được xác minh (uncertain=True).'
        return result

    def connection_status(self):
        """Read the real device if a hardware session exists; never open or write."""
        if not self.lock.acquire(blocking=False):
            return {'connected': False, 'ready': False, 'busy': True,
                    'session': self.session_status(), 'connection_verified': False,
                    'note': 'SUSGRIP: đang bận I/O; chưa có xác nhận kết nối mới.'}
        try:
            session = self.session_status()
            result = {'connected': False, 'ready': False, 'session': session, 'busy': session['busy']}
            config = session['config']
            if not config or config[0] != 'hardware' or not session['driver_initialized']:
                result['note'] = session['blocker']
                return result
            try:
                info = self.inspect()
                result['connected'] = True
                status = info['status']
                result.update(telemetry=status, firmware=info['firmware'],
                              verified=info['verified'], normal_mode=info['normal_mode'],
                              offset_mm=info['offset_mm'], motion=info['motion'])
                result['ready'] = bool(not session['busy'] and not session['uncertain'] and not session['command_pending']
                                       and info['verified'] and info['normal_mode'] and status['ready']
                                       and not status['moving'] and not status['emcy'] and status['error'] == 0)
                if not result['ready']:
                    result['note'] = session['blocker'] or 'SUSGRIP: chưa READY; xem telemetry.'
            except Exception as exc:
                result['error'] = 'SUSGRIP: '+str(exc)
            return result
        finally:
            self.lock.release()

    def move(self, target, *, task_preflight, confirmed, speed=None, force=None, publishing=False, cancelled=lambda: False, expected_config=...):
        # Reject busy entry before inspecting or sending a command; never queue.
        with self._operation():
            if expected_config is not ... and self.config != expected_config:
                raise RuntimeError('SUSGRIP session changed before command; submit a new request')
            if cancelled():
                raise RuntimeError('Command cancelled before start')
            g = self._require()
            hardware = self.config[0] == 'hardware'
            if hardware and (not confirmed or publishing):
                raise RuntimeError('Tắt gửi game và xác nhận vùng kẹp thông thoáng, robot đứng yên.')
            info = g.inspect()
            if not info['verified'] or not info['normal_mode'] or not info['status']['ready']:
                raise RuntimeError('Tay gắp chưa sẵn sàng; kiểm tra trạng thái/lỗi trước khi thử.')
            target = integer(target, *g.position_limits(info['offset_mm']), 'position')
            if hardware:
                if self.uncertain:
                    raise RuntimeError('Lệnh trước chưa xác nhận; kiểm tra trực tiếp và đọc trạng thái trước khi ngắt phiên.')
                if not callable(task_preflight):
                    raise RuntimeError('Physical task preflight required')
                task_preflight()
            if cancelled():
                raise RuntimeError('Command cancelled before write')
            try:
                if hardware: self._command_started()
                g.move_to(target, speed_mm_s=speed, force_percent=force)
                outcome, _ = g.wait_until_done()
                info = g.inspect()
                if not (info['verified'] and info['normal_mode'] and info['status']['ready']):
                    raise RuntimeError('Không xác minh được phản hồi tay gắp sau lệnh.')
                report = self._report(info, outcome=outcome)
                if hardware: self._command_acknowledged()
                return report
            except Exception:
                # Never retry or clear a fault. A failed acknowledgement is not proof of no movement.
                if hardware: self._mark_uncertain()
                raise

    def disconnect(self, confirmed_empty=False, *, task_preflight, expected_config=...):
        with self._operation():
            if expected_config is not ... and self.config != expected_config:
                raise RuntimeError('SUSGRIP session changed before command; submit a new request')
            if self.driver is None and self.config is None and not self.uncertain and not self._state_snapshot().command_pending:
                self.pause_auto_connect()
                return {'outcome':'auto_connect_paused', 'grasp_verified':False}
            g = self._require()
            if self.config[0] == 'hardware':
                info = g.inspect()
                if not confirmed_empty or not info['status']['ready']:
                    raise RuntimeError('Chỉ ngắt kết nối khi đã kiểm tra tay gắp rỗng, đứng yên và không lỗi.')
                if not callable(task_preflight):
                    raise RuntimeError('Physical task preflight required')
                task_preflight()
            try:
                g.disconnect()
            except Exception:
                if self.config[0] == 'hardware':
                    self._mark_uncertain()
                raise
            self._disconnected(verified=True)
            self.driver = None
            self.pause_auto_connect()
            return {'outcome':'disconnected', 'grasp_verified':False}

    def close(self):
        # Process exit is not a stop. No register writes.
        self._auto_stop.set()
        with self.lock:
            if self.driver is not None:
                try:
                    self.driver.disconnect()
                except Exception:
                    if self.config[0] == 'hardware':
                        self._mark_uncertain()
                    raise
                self._disconnected(verified=False)
                self.driver = None

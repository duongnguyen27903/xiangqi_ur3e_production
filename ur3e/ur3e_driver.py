"""Shared UR3e RTDE connections and state checks. No commissioning workflow."""
import math
import logging
import socket
import time
from contextlib import contextmanager
from pathlib import Path
from threading import Lock
import numpy as np
from geometry.pose_math import vec, angle
from ur3e.motion_settings import direct_config_status

class RTDETransientError(RuntimeError):
    """Known RTDE transport/freshness failure; not motion replay permission."""


class RTDECleanupError(RuntimeError):
    """A session could not be closed with certainty; never retry the task."""


def is_rtde_transport(exc):
    if isinstance(exc, RTDECleanupError):
        return False
    if isinstance(exc, (RTDETransientError, ConnectionError)):
        return True
    message = str(exc).lower()
    return any(token in message for token in ('asio.misc:2', 'asio.misc:2 end of file',
        'connection reset by peer', 'forcibly closed by the remote host',
        'broken pipe', 'rtde receive disconnected', 'not connected to robot')) or ('end of file' in message and ('rtde' in message or 'asio' in message))


def state(rr, steady=False):
    if not rr.isConnected():
        raise RTDETransientError('RTDE Receive disconnected')
    if int(rr.getRobotMode())!=7 or int(rr.getSafetyMode())!=1:
        raise RuntimeError('Robot/safety mode not RUNNING/NORMAL')
    t0 = float(rr.getTimestamp())
    time.sleep(.025)
    if not rr.isConnected():
        raise RTDETransientError('RTDE Receive disconnected')
    t1 = float(rr.getTimestamp())
    if not math.isfinite(t0+t1) or t1<=t0:
        raise RTDETransientError('RTDE data not updating')
    if int(rr.getRobotMode())!=7 or int(rr.getSafetyMode())!=1:
        raise RuntimeError('Robot/safety mode not RUNNING/NORMAL')
    p,q,qd = vec(rr.getActualTCPPose()),vec(rr.getActualQ()),vec(rr.getActualQd())
    if steady and np.max(np.abs(qd))>.005:
        raise RuntimeError('Robot not stationary')
    return p,q,qd


def dashboard(ip, command):
    # Strict allowlist: query only. No play/stop/unlock/power commands.
    if command not in ('is in remote control','programState','robotmode','safetystatus'):
        raise ValueError('Dashboard query only')
    with socket.create_connection((ip,29999),timeout=3) as s:
        s.settimeout(3)
        with s.makefile('rwb') as f:
            f.readline(); f.write((command+'\n').encode()); f.flush()
            return f.readline().decode(errors='replace').strip()


class UR3eDriver:
    def __init__(self, root):
        self.root = Path(root)
        self._control_lock = Lock()
        self._control_cleanup_fault = None
        self._receive_cleanup_fault = None

    @property
    def busy(self):
        """Local RTDE control operation, not readiness or motion permission."""
        return self._control_lock.locked()

    def direct_config_status(self):
        return direct_config_status(self.root)

    def require_stationary(self):
        """Read-only UR3e state check used by tasks requiring stationary feedback."""
        ip = self.direct_config_status()['robot_ip']
        if not dashboard(ip, 'programState').upper().startswith('STOPPED'):
            raise RuntimeError('Dừng chương trình UR3e trước khi thực hiện tác vụ yêu cầu đứng yên.')
        with self.receive(ip) as rr:
            state(rr, True)

    @contextmanager
    def receive(self,ip):
        if self._receive_cleanup_fault:
            raise RTDECleanupError(self._receive_cleanup_fault)
        from rtde_receive import RTDEReceiveInterface
        try:
            rr=RTDEReceiveInterface(ip)
        except Exception as exc:
            if is_rtde_transport(exc):
                raise RTDETransientError(str(exc)) from exc
            raise
        try:
            if not rr.isConnected():
                raise RTDETransientError('RTDE Receive disconnected')
            yield rr
        except Exception as exc:
            if is_rtde_transport(exc) and not isinstance(exc, RTDETransientError):
                raise RTDETransientError(str(exc)) from exc
            raise
        finally:
            try:
                rr.disconnect()
            except Exception as exc:
                self._receive_cleanup_fault = 'RTDE Receive cleanup uncertain: '+str(exc)
                raise RTDECleanupError(self._receive_cleanup_fault) from exc

    def recover_readiness(self, expected_ip, cancelled, *, timeout=30., interval=2.):
        """Read-only reconnect between clean pre-command attempts, never during control."""
        deadline = time.monotonic() + timeout
        log = logging.getLogger(__name__)
        last = 'no fresh sample'
        while time.monotonic() < deadline:
            if cancelled():
                raise RuntimeError('Recovery cancelled')
            if self.busy or self._control_cleanup_fault or self._receive_cleanup_fault:
                raise RTDECleanupError('RTDE session still owned or cleanup uncertain')
            if self.direct_config_status()['robot_ip'] != expected_ip:
                raise RuntimeError('Robot IP changed during recovery')
            status = self.connection_status()
            if cancelled() or time.monotonic() >= deadline:
                raise RuntimeError('Recovery cancelled or deadline expired')
            if status.get('robot_ip') != expected_ip:
                raise RuntimeError('Robot IP changed during recovery')
            telemetry = status.get('telemetry') or {}
            if ('robot_mode' in telemetry and telemetry['robot_mode'] != 7) or ('safety_mode' in telemetry and telemetry['safety_mode'] != 1):
                raise RuntimeError('Robot mode/safety rejected during recovery')
            if status.get('remote_control') is False or (status.get('program_state') and not status['program_state'].upper().startswith('STOPPED')):
                raise RuntimeError('Remote/program state rejected during recovery')
            if status.get('ready') is True and status.get('rtde_state_ok') is True and status.get('connected') is True:
                log.warning('RTDE_RECOVERED %s', expected_ip)
                return status
            last = status.get('error') or status.get('note') or 'not ready'
            log.warning('RTDE_RECOVERING %s', last)
            until = min(deadline, time.monotonic()+interval)
            while time.monotonic() < until:
                if cancelled():
                    raise RuntimeError('Recovery cancelled')
                time.sleep(min(.1, max(0., until-time.monotonic())))
        raise TimeoutError('RTDE recovery deadline: '+str(last))


    @contextmanager
    def control(self,ip):
        """Local controller access; callers in the workcell must coordinate physical tasks."""
        if not self._control_lock.acquire(blocking=False):
            raise RuntimeError('BUSY: UR3e control operation already running')
        try:
            if dashboard(ip,'is in remote control').lower()!='true' or not dashboard(ip,'programState').upper().startswith('STOPPED'):
                raise RuntimeError('Require Remote Control and no other running program/client')
            if self._control_cleanup_fault:
                raise RTDECleanupError(self._control_cleanup_fault)
            from rtde_control import RTDEControlInterface
            try:
                ctl=RTDEControlInterface(ip)
            except Exception as exc:
                # Construction may upload a script; its state is not known.
                self._control_cleanup_fault = 'RTDE Control startup uncertain: '+str(exc)
                raise RTDECleanupError(self._control_cleanup_fault) from exc
            try:
                if not ctl.isConnected() or not ctl.isProgramRunning():
                    raise RTDETransientError('RTDE Control/script unavailable')
                yield ctl
            except Exception as exc:
                if is_rtde_transport(exc) and not isinstance(exc, RTDETransientError):
                    raise RTDETransientError(str(exc)) from exc
                raise
            finally:
                cleanup_errors = []
                try:
                    if ctl.stopScript() is False:
                        cleanup_errors.append('stopScript rejected')
                except Exception as exc:
                    cleanup_errors.append('stopScript: '+str(exc))
                try:
                    ctl.disconnect()
                except Exception as exc:
                    cleanup_errors.append('disconnect: '+str(exc))
                if cleanup_errors:
                    self._control_cleanup_fault = 'RTDE Control cleanup uncertain: '+'; '.join(cleanup_errors)
                    raise RTDECleanupError(self._control_cleanup_fault)
        finally:
            self._control_lock.release()


    @staticmethod
    def check_tcp(ctl,expected):
        actual=vec(ctl.getTCPOffset())
        if np.linalg.norm(actual[:3]-expected[:3])>.0005 or angle(actual,expected)>math.radians(.5):
            raise ValueError('Active TCP offset differs from verified configuration')


    def connection_status(self):
        """Independent read-only RTDE and Dashboard report; no RTDEControl."""
        result = {'connected': False, 'ready': False, 'robot_ip': None,
                  'rtde_state_ok': False, 'remote_control': None, 'program_state': None, 'busy': self.busy}
        try:
            ip = self.direct_config_status()['robot_ip']
            result['robot_ip'] = ip
        except Exception as exc:
            result['error'] = str(exc)
            return result
        errors = []
        try:
            with self.receive(ip) as rr:
                result['connected'] = bool(rr.isConnected())
                if not result['connected']:
                    raise RuntimeError('RTDE chưa kết nối')
                result['telemetry'] = self.robot_snapshot(rr)
                state(rr, True)
                result['rtde_state_ok'] = True
        except Exception as exc:
            errors.append('RTDE: '+str(exc))
        # Keep dashboard diagnostics independent of the RTDE readiness gate.
        for key, command in (('remote_control', 'is in remote control'),
                             ('program_state', 'programState')):
            try:
                value = dashboard(ip, command)
                result[key] = value.lower() == 'true' if key == 'remote_control' else value
            except Exception as exc:
                errors.append('Dashboard '+command+': '+str(exc))
        result['busy'] = self.busy
        if self._control_cleanup_fault or self._receive_cleanup_fault:
            errors.append(self._control_cleanup_fault or self._receive_cleanup_fault)
        result['ready'] = bool(not result['busy'] and not errors and result['connected'] and result['rtde_state_ok']
                               and result['remote_control'] is True
                               and (result['program_state'] or '').upper().startswith('STOPPED'))
        if errors:
            result['error'] = '; '.join(errors)
        elif not result['ready']:
            result['note'] = 'Cần Remote Control và không có chương trình khác đang chạy.'
        return result

    @staticmethod
    def robot_snapshot(rr):
        result={}
        for key,method in [('robot_mode','getRobotMode'),('safety_mode','getSafetyMode'),
                           ('safety_status_bits','getSafetyStatusBits'),('robot_status_bits','getRobotStatus'),
                           ('runtime_state','getRuntimeState'),('actual_tcp','getActualTCPPose'),
                           ('actual_q','getActualQ')]:
            try:
                fn=getattr(rr,method,None)
                if callable(fn):
                    value=fn()
                    result[key]=value.tolist() if isinstance(value,np.ndarray) else value
            except Exception as exc: result[key+'_error']=str(exc)
        return result

"""Shared UR3e RTDE connections and state checks. No commissioning workflow."""
import math
import socket
import time
from contextlib import contextmanager
from pathlib import Path
from threading import Lock, get_ident
import logging
from ur3e.receive_pool import ReceivePool
from ur3e.connection_health import receive_fault
from ur3e.connection_manager import ConnectionManager
import numpy as np
from geometry.pose_math import vec, angle
from ur3e.motion_settings import direct_config_status

def state(rr, steady=False):
    if not rr.isConnected(): receive_fault(rr,'RTDE Receive disconnected')
    mode=int(rr.getRobotMode()); safety=int(rr.getSafetyMode())
    if mode!=7 or safety!=1:
        raise RuntimeError(f'UR3e state rejected: robot_mode={mode}, safety_mode={safety}')
    t0=float(rr.getTimestamp()); time.sleep(.025); t1=float(rr.getTimestamp())
    if not math.isfinite(t0+t1) or t1<=t0:
        receive_fault(rr,'RTDE data not updating')
    p,q,qd = vec(rr.getActualTCPPose()),vec(rr.getActualQ()),vec(rr.getActualQd())
    if steady and np.max(np.abs(qd))>.005:
        raise RuntimeError('Robot not stationary')
    if not rr.isConnected(): receive_fault(rr,'RTDE Receive disconnected during sample')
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
    def __init__(self, root, *, persistent_receive=False):
        self.root = Path(root)
        self._control_lock = Lock()
        self._owned_ctl=None;self._owner=None
        self.control_cleanup_fault=None
        self.connection_manager=ConnectionManager(self)
        self._receive_pool=ReceivePool(self._new_receiver,lambda:self.busy) if persistent_receive else None

    @staticmethod
    def _new_receiver(ip):
        from rtde_receive import RTDEReceiveInterface
        return RTDEReceiveInterface(ip)

    def close(self):
        if self._receive_pool is not None:self._receive_pool.close()

    def require_owned_stationary(self,ctl,rr):
        """Only the synchronous owner may use a running, idle control script for grip."""
        if self._owner!=get_ident() or self._owned_ctl is not ctl:
            raise RuntimeError('No owned UR3e control operation')
        if not ctl.isConnected() or not ctl.isProgramRunning():
            raise RuntimeError('Owned RTDE Control/script unavailable')
        state(rr,True)
        if not ctl.isSteady():raise RuntimeError('Owned UR3e not stationary')
        state(rr,True)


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
        if self._receive_pool is not None:
            with self._receive_pool.borrow(ip) as rr:yield rr
            return
        rr=self._new_receiver(ip)
        try:yield rr
        finally:rr.disconnect()


    @contextmanager
    def control(self,ip):
        """Local controller access; callers in the workcell must coordinate physical tasks."""
        if not self._control_lock.acquire(blocking=False):
            raise RuntimeError('BUSY: UR3e control operation already running')
        try:
            if self.control_cleanup_fault: raise RuntimeError(self.control_cleanup_fault)
            if dashboard(ip,'is in remote control').lower()!='true' or not dashboard(ip,'programState').upper().startswith('STOPPED'):
                raise RuntimeError('Require Remote Control and no other running program/client')
            from rtde_control import RTDEControlInterface
            try:
                ctl=RTDEControlInterface(ip)
            except Exception as exc:
                self.control_cleanup_fault='RTDE Control startup uncertain; verify actual robot: '+str(exc)
                raise RuntimeError(self.control_cleanup_fault) from exc
            self._owned_ctl=ctl;self._owner=get_ident()
            logging.getLogger(__name__).info('RTDE_CONTROL_OPEN %s',ip)
            try:
                if not ctl.isConnected() or not ctl.isProgramRunning():raise RuntimeError('RTDE Control/script not ready')
                yield ctl
            finally:
                self._owned_ctl=None;self._owner=None
                try:
                    logging.getLogger(__name__).info('RTDE_STOP_SCRIPT')
                    if ctl.stopScript() is False:raise RuntimeError('RTDE stopScript rejected')
                except BaseException as exc:
                    self.control_cleanup_fault='RTDE Control stop uncertain; verify actual robot: '+str(exc)
                    raise RuntimeError(self.control_cleanup_fault) from exc
                finally:
                    try:
                        logging.getLogger(__name__).info('RTDE_CONTROL_CLOSE')
                        ctl.disconnect()
                    except BaseException as exc:
                        self.control_cleanup_fault='RTDE Control disconnect uncertain; verify actual robot: '+str(exc)
                        raise RuntimeError(self.control_cleanup_fault) from exc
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
                state(rr, not self.busy)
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
        result['receive_health']=self._receive_pool.health() if self._receive_pool is not None else None
        result['recovery']=self.connection_manager.status()
        if self.control_cleanup_fault: errors.append(self.control_cleanup_fault)
        if result['receive_health'] and (result['receive_health']['fault'] or result['receive_health']['cleanup_fault']):
            errors.append('RTDE: '+str(result['receive_health']['cleanup_fault'] or result['receive_health']['fault']))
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

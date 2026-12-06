"""Shared UR3e RTDE connections and state checks. No commissioning workflow."""
import math
import socket
import time
from contextlib import contextmanager
from pathlib import Path
from threading import Lock
import numpy as np
from robot_controller.pose_math import vec, angle
from robot_controller.motion_settings import direct_config_status

def state(rr, steady=False):
    if not rr.isConnected() or int(rr.getRobotMode())!=7 or int(rr.getSafetyMode())!=1:
        raise RuntimeError('RTDE disconnected or robot/safety mode not RUNNING/NORMAL')
    t0=float(rr.getTimestamp()); time.sleep(.025); t1=float(rr.getTimestamp())
    if not math.isfinite(t0+t1) or t1<=t0:
        raise RuntimeError('RTDE data not updating')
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
        from rtde_receive import RTDEReceiveInterface
        rr=RTDEReceiveInterface(ip)
        try: yield rr
        finally: rr.disconnect()


    @contextmanager
    def control(self,ip):
        """Local controller access; callers in the workcell must coordinate physical tasks."""
        if not self._control_lock.acquire(blocking=False):
            raise RuntimeError('BUSY: UR3e control operation already running')
        try:
            if dashboard(ip,'is in remote control').lower()!='true' or not dashboard(ip,'programState').upper().startswith('STOPPED'):
                raise RuntimeError('Require Remote Control and no other running program/client')
            from rtde_control import RTDEControlInterface
            ctl=RTDEControlInterface(ip)
            try: yield ctl
            finally:
                try: ctl.stopScript()
                finally: ctl.disconnect()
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

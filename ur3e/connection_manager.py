"""Recovery coordinator. Never constructs Control or issues physical commands."""
import logging
import time
from threading import Lock

LOG=logging.getLogger(__name__)

class ConnectionManager:
    def __init__(self, driver):
        self.driver=driver; self._lock=Lock(); self._state_lock=Lock()
        self._state={'state':'IDLE','attempt':0,'reason':None}

    def status(self):
        with self._state_lock: return dict(self._state)

    def _set(self, state, attempt, reason=None):
        with self._state_lock: self._state={'state':state,'attempt':attempt,'reason':reason}
        LOG.info('RTDE_RECOVERY state=%s attempt=%s reason=%s',state,attempt,reason)

    def recover(self, *, expected_ip, cancelled, timeout=30., interval=2.):
        """Poll the existing read-only status provider after the old task releases.
        The timeout bounds retries between SDK calls, not a blocked native SDK call.
        """
        if not self._lock.acquire(blocking=False): raise RuntimeError('RTDE recovery already active')
        attempt=0; last='no fresh sample'; deadline=time.monotonic()+timeout
        try:
            self._set('RECOVERING',attempt)
            while time.monotonic()<deadline:
                if cancelled(): raise RuntimeError('Recovery cancelled')
                if self.driver.direct_config_status()['robot_ip'] != expected_ip: raise RuntimeError('Robot IP changed during recovery')
                if self.driver.busy or self.driver.control_cleanup_fault:
                    raise RuntimeError('Control not released or cleanup uncertain; verify robot')
                attempt+=1
                status=self.driver.connection_status()
                if cancelled(): raise RuntimeError('Recovery cancelled')
                if time.monotonic()>=deadline: raise TimeoutError('Recovery deadline exceeded')
                if status.get('robot_ip') != expected_ip: raise RuntimeError('Robot identity changed during recovery')
                pool=status.get('receive_health') or {}
                if pool.get('cleanup_fault') or self.driver.control_cleanup_fault:
                    raise RuntimeError('RTDE cleanup uncertain; verify robot')
                telemetry=status.get('telemetry') or {}
                if telemetry.get('robot_mode',7)!=7 or telemetry.get('safety_mode',1)!=1:
                    raise RuntimeError('Robot mode/safety rejected during recovery')
                if status.get('remote_control') is False or (status.get('program_state') and not status['program_state'].upper().startswith('STOPPED')):
                    raise RuntimeError('Remote/program state rejected during recovery')
                if status.get('ready') is True and status.get('rtde_state_ok') is True and status.get('connected') is True and not pool.get('fault'):
                    self._set('RECOVERED',attempt); return status
                last=status.get('error') or status.get('note') or 'not ready'
                self._set('RECOVERING',attempt,last)
                until=min(deadline,time.monotonic()+interval)
                while time.monotonic()<until:
                    if cancelled(): raise RuntimeError('Recovery cancelled')
                    time.sleep(min(.1,max(0.,until-time.monotonic())))
            raise TimeoutError('RTDE recovery timeout: '+str(last))
        except BaseException as exc:
            self._set('FAULT',attempt,str(exc)); raise
        finally: self._lock.release()

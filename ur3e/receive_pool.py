"""Single persistent, generation-bound Receive; replace only after all leases close."""
from contextlib import contextmanager
from threading import RLock
import logging
import time
from ur3e.connection_health import RTDETransientError

LOG = logging.getLogger(__name__)

class ReadHandle:
    def __init__(self, pool, receiver, generation):
        self._pool, self._receiver = pool, receiver
        self.generation, self._active = generation, True

    def _require(self):
        if not self._active or self._pool.rr is not self._receiver or self.generation != self._pool.generation:
            raise RuntimeError('RTDE read lease ended')

    def mark_fault(self, reason):
        with self._pool.lock:
            self._require()
            self._pool._mark_fault(reason)

    def __getattr__(self, name):
        if not (name.startswith('get') or name == 'isConnected'):
            raise AttributeError(name)
        def call(*args, **kwargs):
            with self._pool.lock:
                self._require()
                if self._pool.fault:
                    if name == 'isConnected': return False
                    raise RTDETransientError(self._pool.fault)
                try:
                    value = getattr(self._receiver, name)(*args, **kwargs)
                except Exception as exc:
                    # Do not reinterpret arbitrary SDK errors as transport faults.
                    try: disconnected = not self._receiver.isConnected()
                    except Exception: disconnected = False
                    if disconnected or isinstance(exc, OSError):
                        self._pool._mark_fault('RTDE Receive transport error: '+str(exc))
                        raise RTDETransientError(self._pool.fault) from exc
                    raise
                if name == 'isConnected' and not value:
                    self._pool._mark_fault('RTDE Receive disconnected')
                return value
        return call

class ReceivePool:
    def __init__(self, factory, control_busy=lambda:False):
        self.factory, self.control_busy = factory, control_busy
        self.lock = RLock(); self.rr = None; self.ip = None; self.users = 0
        self.closed = False; self.retry_at = 0.; self.generation = 0
        self.fault = None; self.cleanup_fault = None

    def _mark_fault(self, reason):
        if not self.fault:
            self.fault = str(reason)
            LOG.warning('RTDE_RECEIVE_FAULT generation=%s users=%s control_busy=%s reason=%s', self.generation,self.users,self.control_busy(),self.fault)

    def health(self):
        with self.lock:
            return {'generation':self.generation,'users':self.users,'control_busy':bool(self.control_busy()),
                    'fault':self.fault,'cleanup_fault':self.cleanup_fault,'ip':self.ip,
                    'state':'CLOSED' if self.closed else 'FAULT' if self.cleanup_fault else 'RECOVERING' if self.fault else 'OPEN' if self.rr is not None else 'IDLE'}

    def _drop(self):
        if self.rr is not None:
            try:
                self.rr.disconnect()
            except Exception as exc:
                self.cleanup_fault = 'RTDE Receive cleanup uncertain: '+str(exc)
                raise RuntimeError(self.cleanup_fault) from exc
            LOG.info('RTDE_RECEIVE_CLOSE')
        self.rr=None; self.ip=None; self.fault=None

    @contextmanager
    def borrow(self, ip):
        with self.lock:
            if self.closed: raise RuntimeError('RTDE receive pool closed')
            if self.cleanup_fault: raise RuntimeError(self.cleanup_fault)
            if self.rr is not None:
                if self.ip != ip:
                    if self.users or self.control_busy(): raise RuntimeError('Robot IP changed during active operation')
                    self._drop()
                elif not self.fault:
                    if not self.rr.isConnected(): self._mark_fault('RTDE Receive disconnected')
                if self.fault:
                    if self.users or self.control_busy():
                        LOG.warning('RTDE_RECOVERY_DEFERRED generation=%s users=%s control_busy=%s',self.generation,self.users,self.control_busy())
                        raise RTDETransientError('RTDE unavailable during active operation; no reconnect: '+self.fault)
                    self._drop()
            if self.rr is None:
                if self.control_busy(): raise RTDETransientError('No RTDE receiver during active control')
                if time.monotonic() < self.retry_at: raise RTDETransientError('RTDE receive retry cooldown')
                try:
                    rr=self.factory(ip)
                    try:
                        connected=rr.isConnected()
                    except Exception:
                        # Cleanup must succeed before another receiver is created.
                        self.rr=rr; self.ip=ip; self._drop(); raise
                    if not connected:
                        self.rr=rr; self.ip=ip; self._drop()
                        raise RTDETransientError('RTDE Receive not connected')
                    self.rr=rr; self.ip=ip; self.generation+=1; self.fault=None
                    LOG.info('RTDE_RECEIVE_OPEN %s',ip)
                    LOG.info('RTDE_GENERATION %s',self.generation)
                except Exception as exc:
                    self.retry_at=time.monotonic()+3.
                    # Unknown SDK/config errors are not silently treated as recoverable.
                    if isinstance(exc,(OSError,RTDETransientError)) and not self.cleanup_fault:
                        raise RTDETransientError(str(exc)) from exc
                    raise
            handle=ReadHandle(self,self.rr,self.generation); self.users+=1
        try: yield handle
        finally:
            with self.lock:
                handle._active=False; self.users-=1
                LOG.debug('RTDE_LEASE_RELEASE generation=%s users=%s control_busy=%s',handle.generation,self.users,self.control_busy())

    def close(self):
        with self.lock:
            if self.users or self.control_busy(): raise RuntimeError('RTDE receive still in use')
            self.closed=True; self._drop()

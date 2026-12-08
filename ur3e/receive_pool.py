"""One driver-owned RTDE Receive connection; borrowed read-only handles.
No reconnect in an active lease or during a control operation. No motion API.
"""
from contextlib import contextmanager
from threading import RLock
import logging
import time

LOG = logging.getLogger(__name__)

class ReadHandle:
    def __init__(self,pool,receiver):
        self._pool=pool;self._receiver=receiver;self._active=True
    def __getattr__(self,name):
        if not (name.startswith('get') or name=='isConnected'):
            raise AttributeError(name)
        def call(*args,**kwargs):
            with self._pool.lock:
                if not self._active or self._pool.rr is not self._receiver:
                    raise RuntimeError('RTDE read lease ended')
                return getattr(self._receiver,name)(*args,**kwargs)
        return call

class ReceivePool:
    def __init__(self,factory,control_busy=lambda:False):
        self.factory=factory;self.control_busy=control_busy
        self.lock=RLock();self.rr=None;self.ip=None;self.users=0
        self.closed=False;self.retry_at=0.
    def _drop(self):
        rr,self.rr=self.rr,None;self.ip=None
        if rr is not None:
            LOG.info('RTDE_RECEIVE_CLOSE')
            rr.disconnect()
    @contextmanager
    def borrow(self,ip):
        with self.lock:
            if self.closed:raise RuntimeError('RTDE receive pool closed')
            if self.rr is not None and (self.ip!=ip or not self.rr.isConnected()):
                if self.users or self.control_busy():raise RuntimeError('RTDE unavailable during active operation; no reconnect')
                self._drop()
            if self.rr is None:
                if self.control_busy():raise RuntimeError('No RTDE receiver during active control')
                if time.monotonic()<self.retry_at:raise RuntimeError('RTDE receive retry cooldown')
                try:
                    rr=self.factory(ip)
                    if not rr.isConnected():
                        rr.disconnect();raise RuntimeError('RTDE Receive not connected')
                    self.rr=rr;self.ip=ip;LOG.info('RTDE_RECEIVE_OPEN %s',ip)
                except Exception:
                    self.retry_at=time.monotonic()+3.;raise
            handle=ReadHandle(self,self.rr);self.users+=1
        try:yield handle
        finally:
            with self.lock:
                handle._active=False;self.users-=1
    def close(self):
        with self.lock:
            if self.users or self.control_busy():raise RuntimeError('RTDE receive still in use')
            self.closed=True;self._drop()

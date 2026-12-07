"""Independent read-only polling; a blocked provider never hides other providers."""
from copy import deepcopy
import threading
import time


class SystemStatus:
    def __init__(self, arm_status, gripper_status, admission_status, *, vision_status=None, interval=3, max_age=15):
        self._providers = {'arm': arm_status, 'gripper': gripper_status, 'admission': admission_status}
        if vision_status is not None:
            self._providers['vision'] = vision_status
        self._interval, self._max_age = interval, max_age
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._threads = []
        self._cache = {}

    def start(self):
        if self._threads:
            return
        for key, provider in self._providers.items():
            t = threading.Thread(target=self._poll, args=(key,provider), name='status-'+key, daemon=True)
            self._threads.append(t)
            t.start()

    def close(self):
        self._stop.set()
        for t in self._threads:
            t.join(.2)

    def _poll(self, key, provider):
        while not self._stop.is_set():
            try:
                data = provider()
                if key == 'admission' and data is None:
                    # Skipped contention is not a new sample, and never refreshes age.
                    self._stop.wait(self._interval)
                    continue
                if not isinstance(data, dict):
                    raise TypeError('status provider must return dict')
                data = deepcopy(data)
            except Exception as exc:
                note = f'{type(exc).__name__}: {exc}'
                data = ({'connected':None,'ready':False,'error':note} if key in ('arm','gripper') else
                        {'reasons':[note]} if key=='admission' else {'state':'error','note':note})
                print('status-'+key, note, flush=True)
            with self._lock:
                self._cache[key] = (time.monotonic(), data)
            self._stop.wait(self._interval)

    def _read(self, key):
        with self._lock:
            item = self._cache.get(key)
        if item is not None and 0 <= time.monotonic()-item[0] <= self._max_age:
            return deepcopy(item[1])
        note = 'Đang chờ báo cáo đầu tiên' if item is None else 'Báo cáo nguồn đã cũ; đang chờ phản hồi mới'
        if key in ('arm','gripper'):
            return {'connected':None,'ready':False,'note':note}
        if key=='admission':
            return {'reasons':[note], 'busy':None}
        return {'state':'waiting','note':note}

    def collect(self):
        arm, grip, admission = (self._read(k) for k in ('arm','gripper','admission'))
        reasons = list(admission.get('reasons') or [])
        if arm.get('ready') is not True:
            reasons.append('UR3e: '+str(arm.get('error') or arm.get('note') or 'Chưa sẵn sàng.'))
        if grip.get('ready') is not True:
            reasons.append('SUSGRIP: '+str(grip.get('error') or grip.get('note') or 'Chưa sẵn sàng.'))
        busy = bool(arm.get('busy') or grip.get('busy') or admission.get('busy'))
        if busy:
            reasons.append('Đang có tác vụ hoặc thiết bị đang bận.')
        device_ready = arm.get('ready') is True and grip.get('ready') is True
        ready = bool(not busy and not reasons and device_ready)
        status = {'arm':arm,'gripper':grip,'admission':admission}
        if 'vision' in self._providers:
            status['vision'] = self._read('vision')
        return {'ready':ready,'device_ready':device_ready,'connected':arm.get('connected'),'robot_ip':arm.get('robot_ip'),'busy':busy,
                'reasons':list(dict.fromkeys(reasons)), 'status':status,
                'capabilities':{'rtde_motion_control':arm.get('ready') is True,'gripper_control':grip.get('ready') is True}}

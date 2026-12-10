"""Latest-frame workers. No Gradio, device commands or game permissions."""
from copy import deepcopy
from contextlib import contextmanager
import threading
import time


class LatestWorker:
    def __init__(self, name, raw, process, *, interval=.5, on_missing=None, enabled=True):
        self.name, self.raw, self.process = name, raw, process
        self.interval, self.on_missing = interval, on_missing
        self.enabled = enabled
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._pause = threading.Event()
        self._inference_gate = threading.Lock()
        self._thread = None
        self._result = None
        self._item = None
        self._state = {'state': 'waiting', 'note': 'Chờ ảnh mới'}

    def start(self):
        if not self.enabled:
            self._set({"state": "on_demand", "note": "Background disabled; task snapshots only"})
            return
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name=self.name, daemon=True)
        self._thread.start()

    def close(self):
        self._stop.set()
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(5)

    @contextmanager
    def suspended(self, timeout=15.0):
        # Runtime owns the non-nested suspension scope; no device lock is taken.
        self._pause.set()
        acquired = False
        try:
            acquired = self._inference_gate.acquire(timeout=timeout)
            if not acquired:
                raise TimeoutError('Background inference did not quiesce: '+self.name)
            self._set({'state':'paused','note':'Task snapshot only'})
            yield
        finally:
            if acquired:
                self._inference_gate.release()
            self._pause.clear()

    def _set(self, state, item=None, result=None):
        with self._lock:
            self._state, self._item, self._result = state, item, result

    def _run(self):
        last = None
        missing = False
        while not self._stop.is_set():
            if self._pause.is_set():
                self._stop.wait(.05)
                continue
            try:
                item = self.raw.fresh()
            except ValueError:
                if not missing:
                    missing = True
                    self._set({'state': 'waiting', 'note': 'Không có ảnh mới'})
                # Retry invalidation if a manual read is holding the geometry lock.
                if self.on_missing is not None:
                    try:
                        self.on_missing()
                    except Exception as exc:
                        self._set({'state': 'error', 'note': str(exc)})
                self._stop.wait(.15)
                continue
            missing = False
            if item.sequence == last:
                self._stop.wait(.05)
                continue
            with self._inference_gate:
                if self._pause.is_set() or self._stop.is_set() or not self.raw.valid(item):
                    continue
                last = item.sequence
                try:
                    state, result = self.process(item)
                    if self.raw.valid(item) and not self._pause.is_set():
                        self._set(dict(state, captured_ms=item.received_ms), item, result)
                    else:
                        self._set({'state': 'waiting', 'note': 'Kết quả đã cũ hoặc tạm dừng'})
                except Exception as exc:
                    self._set({'state': 'error', 'note': f'{type(exc).__name__}: {exc}'})
                    print(self.name, type(exc).__name__, str(exc), flush=True)
            self._stop.wait(self.interval)

    def status(self):
        if not self.enabled:
            return {"state": "on_demand", "note": "Background disabled; task snapshots only"}
        if self._pause.is_set():
            return {"state": "paused", "note": "Physical task: background inference paused"}
        with self._lock:
            state, item = deepcopy(self._state), self._item
        if item is not None and not self.raw.valid(item):
            return {'state': 'waiting', 'note': 'Kết quả đã cũ hoặc mất phiên camera'}
        return state

    def latest(self):
        if not self.enabled or self._pause.is_set():
            return None
        with self._lock:
            item, result = self._item, self._result
        if item is not None and self.raw.valid(item):
            return result
        return None


class YoloRuntime:
    """Independent RGB inference. Pixel centers are diagnostic, not Base coordinates."""
    def __init__(self, root, config, intrinsics):
        self.root, self.config, self.intrinsics = root, config, intrinsics
        self._lock = threading.Lock()
        self._model = None
        self._display_lock = threading.Lock()
        self._display_snapshot = None

    def detect(self, bgr, *, captured_monotonic=None, source='unknown'):
        with self._lock:
            if self._model is None:
                import torch
                torch.set_num_threads(1)
                from vision.yolo_detector import YoloPieceDetector
                c = self.config['yolo']
                self._model = YoloPieceDetector(str(self.root/c['weights']), c['confidence'], c['image_size'], augment=False)
            detections = self._model.detect(bgr)
            self._remember_display(bgr, detections, captured_monotonic, source)
            return detections

    def _remember_display(self, bgr, detections, captured_monotonic, source):
        """Diagnostic-only snapshot of the actual inference input; no model calls."""
        try:
            rows = tuple((str(d.class_name), float(d.confidence),
                          tuple(float(v) for v in d.bbox_xyxy),
                          tuple(float(v) for v in d.center_uv)) for d in detections)
            # Keep one frame only; UI converts it to a separate RGB buffer.
            snapshot = (bgr.copy(), rows, captured_monotonic, source)
            with self._display_lock:
                self._display_snapshot = snapshot
        except Exception:
            # Observation failure must not affect the physical task result.
            with self._display_lock:
                self._display_snapshot = None

    def last_display(self):
        """Borrow a read-only snapshot; renderer must not mutate its image."""
        with self._display_lock:
            return self._display_snapshot

    def process(self, item):
        import cv2
        import numpy as np
        frame = item.frame
        if self.intrinsics is not None:
            h, w = frame.shape[:2]
            if self.intrinsics['image_wh'] != [w,h]:
                raise ValueError('Intrinsics resolution mismatch')
            frame = cv2.undistort(frame, np.asarray(self.intrinsics['camera_matrix'], float), np.asarray(self.intrinsics['dist_coeffs'], float))
        detections = self.detect(cv2.cvtColor(frame, cv2.COLOR_RGB2BGR), captured_monotonic=item.received_monotonic, source="background")
        points = [{'class':d.class_name, 'confidence':float(d.confidence), 'pixel_uv':[float(x) for x in d.center_uv]} for d in detections]
        return ({'state':'recognized', 'count':len(points), 'note':'Tâm pixel; Base XY chỉ ánh xạ khi yêu cầu và đủ dữ liệu hiệu chuẩn', 'motion_authorized':False}, points)

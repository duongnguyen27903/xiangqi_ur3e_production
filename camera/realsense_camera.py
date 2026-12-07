"""Single native D435i RGB pipeline; Gradio is not an acquisition owner."""
import threading
import time
import numpy as np


class RealSenseCamera:
    def __init__(self, settings, process, *, sdk=None):
        self.settings = dict(settings)
        self.process = process
        self.sdk = sdk
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._thread = None
        self._status = 'Chưa khởi động'
        self._result = None
        self._received = None

    def _set(self, status, result=None, stamp=None):
        with self._lock:
            changed = self._status != status
            self._status, self._result, self._received = status, result, stamp
        if changed:
            print('D435i:', status, flush=True)

    def status(self):
        with self._lock:
            if self._received is not None:
                age = time.monotonic() - self._received
                if age > 5:
                    return f'Ảnh cũ ({age:.1f}s); đang chờ ảnh mới'
            return self._status

    def display(self):
        with self._lock:
            if self._received is not None and 0 <= time.monotonic()-self._received <= 5:
                return self._result
            note = self._status
        return (None, None, None, [], '<p>Chưa có ảnh D435i mới.</p>', note, '')

    def start(self):
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name='d435i-rgb', daemon=True)
            self._thread.start()

    def close(self):
        self._stop.set()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=5)

    def _device(self, rs):
        devices = []
        serial = str(self.settings.get('serial') or '')
        for dev in rs.context().query_devices():
            name = dev.get_info(rs.camera_info.name)
            if 'D435I' not in name.upper():
                continue
            sn = dev.get_info(rs.camera_info.serial_number)
            if not serial or sn == serial:
                devices.append(sn)
        if len(devices) != 1:
            raise RuntimeError('Cần đúng một D435i phù hợp; kiểm tra USB hoặc cấu hình serial')
        return devices[0]

    def _run(self):
        try:
            rs = self.sdk
            if rs is None:
                import pyrealsense2 as rs
            w, h, fps = (self.settings[k] for k in ('width', 'height', 'fps'))
            if any(type(v) is not int or v <= 0 for v in (w, h, fps)):
                raise ValueError('width, height, fps phải là số nguyên dương')
        except Exception as exc:
            self._set(f'Cấu hình/SDK lỗi: {exc}')
            return
        while not self._stop.is_set():
            pipe = None
            started = False
            try:
                self._set('Đang kết nối USB')
                serial = self._device(rs)
                pipe = rs.pipeline()
                cfg = rs.config()
                cfg.disable_all_streams()
                cfg.enable_device(serial)
                cfg.enable_stream(rs.stream.color, w, h, rs.format.rgb8, fps)
                pipe.start(cfg)
                started = True
                self._set('Đã mở luồng RGB; chờ ảnh')
                last = 0.0
                last_frame = None
                while not self._stop.is_set():
                    frames = pipe.wait_for_frames(2000)
                    color = frames.get_color_frame()
                    if not color:
                        raise RuntimeError('Không có color frame')
                    stamp = time.monotonic()
                    number = color.get_frame_number()
                    if number == last_frame or stamp-last < 0.5:
                        continue
                    last_frame, last = number, stamp
                    rgb = np.asanyarray(color.get_data()).copy()
                    if rgb.shape != (h, w, 3) or rgb.dtype != np.uint8:
                        raise RuntimeError('Ảnh RGB không đúng profile đã cấu hình')
                    if self._stop.is_set():
                        break
                    outputs = tuple(self.process(rgb))
                    if len(outputs) != 6:
                        raise RuntimeError('detect_frame phải trả về 6 outputs')
                    if not self._stop.is_set():
                        self._set(f'Đang nhận RGB {w}x{h} @ {fps} fps', (rgb, *outputs), stamp)
            except Exception as exc:
                self._set(f'Mất/không mở được camera: {exc}; thử lại sau 3s')
            finally:
                if started:
                    try:
                        pipe.stop()
                    except Exception as exc:
                        print('D435i stop:', exc, flush=True)
                try:
                    self.process(None)  # existing freshness/invalidation path
                except Exception as exc:
                    print('D435i invalidate:', exc, flush=True)
            if not self._stop.is_set():
                self._stop.wait(3)
        self._set('Đã dừng')

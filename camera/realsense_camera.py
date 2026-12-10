"""Single native D435i RGB pipeline; Gradio is not an acquisition owner."""
import threading
import time
import math
import numpy as np


class RealSenseCamera:
    def __init__(self, settings, sink, *, sdk=None, include_color_profile=False):
        self.settings = dict(settings)
        self.sink = sink
        self.sdk = sdk
        self.include_color_profile = include_color_profile
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._thread = None
        self._status = 'Chưa khởi động'
        self._received = None

    def _set(self, status, stamp=None):
        with self._lock:
            changed = self._status != status
            self._status, self._received = status, stamp
        if changed:
            print('D435i:', status, flush=True)

    def status(self):
        with self._lock:
            if self._received is not None:
                age = time.monotonic() - self._received
                if age > 5:
                    return f'Ảnh cũ ({age:.1f}s); đang chờ ảnh mới'
            return self._status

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
            publish_fps = float(self.settings.get('publish_fps', 2.0))
            if not math.isfinite(publish_fps) or not 0.5 <= publish_fps <= fps:
                raise ValueError('publish_fps must be between 0.5 and native FPS')
            publish_interval = 1.0 / publish_fps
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
                active_profile = pipe.start(cfg)
                started = True
                color_profile = None
                if self.include_color_profile:
                    try:
                        intr = active_profile.get_stream(rs.stream.color).as_video_stream_profile().get_intrinsics()
                        color_profile = (int(intr.width), int(intr.height), float(intr.fx), float(intr.fy),
                                         float(intr.ppx), float(intr.ppy), str(intr.model).split('.')[-1].lower().replace(' ','_').replace('-','_'),
                                         tuple(float(x) for x in intr.coeffs))
                    except Exception as exc:
                        print('D435i native intrinsics unavailable:', exc, flush=True)
                self._set('Đã mở luồng RGB; chờ ảnh')
                last_frame = None
                next_publish = 0.0
                while not self._stop.is_set():
                    frames = pipe.wait_for_frames(2000)
                    color = frames.get_color_frame()
                    if not color:
                        raise RuntimeError('Không có color frame')
                    stamp = time.monotonic()
                    number = color.get_frame_number()
                    if number == last_frame:
                        continue
                    last_frame = number
                    # Drain the native stream; discard before copying skipped frames.
                    if publish_fps < fps and stamp < next_publish:
                        continue
                    next_publish = stamp + publish_interval
                    rgb = np.asanyarray(color.get_data()).copy()
                    if rgb.shape != (h, w, 3) or rgb.dtype != np.uint8:
                        raise RuntimeError('Ảnh RGB không đúng profile đã cấu hình')
                    if self._stop.is_set():
                        break
                    if self.include_color_profile:
                        self.sink(rgb, color_profile=color_profile)
                    else:
                        self.sink(rgb)  # preserve independent calibration caller
                    if not self._stop.is_set():
                        self._set(f'Đang nhận RGB {w}x{h} @ {fps} fps; publish <= {publish_fps:g} fps', stamp)
            except Exception as exc:
                self._set(f'Mất/không mở được camera: {exc}; thử lại sau 3s')
            finally:
                if started:
                    try:
                        pipe.stop()
                    except Exception as exc:
                        print('D435i stop:', exc, flush=True)
                try:
                    self.sink(None)  # invalidate raw generation immediately
                except Exception as exc:
                    print('D435i invalidate:', exc, flush=True)
            if not self._stop.is_set():
                self._stop.wait(3)
        self._set('Đã dừng')

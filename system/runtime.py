"""Composition root; services never import Gradio. Optional UI shares this runtime."""
import argparse
import os
from pathlib import Path
import threading
from contextlib import contextmanager
import logging
import numpy as np
from dotenv import load_dotenv
from system.project_config import (camera_config, camera_intrinsics, robot_config,
                                   susgrip_connection, DEFAULT_SUSGRIP_CONNECTION)
from camera.fixed_camera import FixedCamera
from camera.service import VisionService
from camera.realsense_camera import RealSenseCamera
from board.base_registration import BaseRegistration
from ur3e.ur3e_driver import UR3eDriver
from motion.adaptive_board_test import AdaptiveBoardTest
from ur3e.live_telemetry import LiveTelemetry
from gripper.gripper_session import GripperSession
from system.task_coordination import PhysicalTaskLock
from pick_place.fixed_pick_place_cycle import FixedPickPlaceCycle
from vision.runtime import VisionRuntime
from vision.worker import LatestWorker
from game_bridge.vision_publisher import WebSocketPublisher, BoardPublication
from game_bridge.supervised_game import SupervisedGameBridge
from system.system_status import SystemStatus

ROOT = Path(__file__).resolve().parents[1]
ROUTE_CONFLICT = 'ROUTE_CONFLICT: tuyến vật lý/hiệu chuẩn đang sử dụng điều kiện hiện tại; chưa nhận tác vụ.'

class Runtime:
    def __init__(self, root=ROOT):
        self.root = Path(root)
        load_dotenv(self.root/'.env')
        url = os.getenv('XIANGQI_WS_URL','ws://127.0.0.1:3000/ws')
        stable_frames = int(os.getenv('BOARD_STABLE_FRAMES','4'))
        self.config = cfg = camera_config(self.root)
        import cv2
        cv2.setNumThreads(1)
        budget = cfg.get("vision_budget", {})
        onnx_interval = float(budget.get("onnx_interval_s", 2.0))
        yolo_interval = float(budget.get("yolo_interval_s", 5.0))
        background_yolo = budget.get("background_yolo", False)
        if not (0.5 <= onnx_interval <= 3.0 and 2.0 <= yolo_interval <= 30.0 and type(background_yolo) is bool):
            raise ValueError("Invalid vision_budget configuration")
        self.calibration_errors = []
        fixed_args = (self.root/'calibration_v7/board_session.json', cfg['min_corner_score'], cfg['max_corner_drift_px'], cfg['stable_frames'])
        try:
            self.fixed = FixedCamera(*fixed_args)
        except (OSError,ValueError,TypeError) as exc:
            self.calibration_errors.append('Không đọc được khóa đã lưu: '+str(exc))
            self.fixed = FixedCamera(*fixed_args,load_saved=False)  # RAM only; do not rewrite the source file
        self.task_lock = PhysicalTaskLock()
        self.vision_lock = threading.RLock()
        self.raw = VisionService()
        try:
            self.intrinsics = camera_intrinsics(self.root,cfg)
            if cfg.get('intrinsics_file') and self.intrinsics is None:
                raise ValueError('Missing intrinsics values')
            if self.intrinsics is not None:
                camera_matrix = np.asarray(self.intrinsics['camera_matrix'],float)
                coeffs = np.asarray(self.intrinsics['dist_coeffs'],float)
                wh = [cfg['realsense']['width'],cfg['realsense']['height']]
                if self.intrinsics['image_wh'] != wh or camera_matrix.shape!=(3,3) or coeffs.size not in (4,5,8,12,14) or not np.isfinite(camera_matrix).all() or not np.isfinite(coeffs).all():
                    raise ValueError('Invalid or mismatched intrinsics profile')
        except (OSError,ValueError,TypeError,KeyError) as exc:
            self.calibration_errors.append('Intrinsics không dùng được; chỉ nhận diện RGB chưa hiệu chuẩn: '+str(exc))
            self.intrinsics = None
        if self.calibration_errors or (self.fixed.data.get('corners') is not None and ('intrinsics' not in self.fixed.data or self.fixed.data['intrinsics'] != self.intrinsics)):
            self.fixed.data.update(corners=None, image_wh=None, samples={}, board_pixel_checks={})
        self.registration = BaseRegistration(self.root, self.fixed, self.intrinsics)
        self.robot_driver = UR3eDriver(self.root)
        self.board_test = AdaptiveBoardTest(self.registration, self.robot_driver)
        self.live_telemetry = LiveTelemetry()
        self.gripper = GripperSession()
        self.gripper_settings = dict(DEFAULT_SUSGRIP_CONNECTION)
        self.gripper_config_error = None
        try:
            self.gripper_settings = susgrip_connection(self.root)
        except Exception as exc:
            self.gripper_config_error = str(exc)
        self.vision = VisionRuntime(self.root, cfg, self.raw, self.fixed, self.registration, self.intrinsics, self.task_lock, self.vision_lock)
        self.fixed_cycle = FixedPickPlaceCycle(self.registration, self.robot_driver, self.gripper, snapshot_provider=self.vision.manual_cycle_snapshot)
        self.camera = RealSenseCamera(cfg['realsense'], self.raw.observe, include_color_profile=True)
        self.onnx_worker = LatestWorker('onnx-board', self.raw, self.vision.process, interval=onnx_interval, on_missing=self.vision.missing)
        self.yolo_worker = LatestWorker('yolo-pieces', self.raw, self.vision.yolo.process, interval=yolo_interval, enabled=background_yolo)
        self.fixed_cycle.task_quiet = self.quiet_inference
        self.publisher = WebSocketPublisher(url, self.raw, self.task_lock)
        self.publication = BoardPublication(self.raw, self.onnx_worker, self.publisher, self.task_lock, stable_frames)
        self.system_status = SystemStatus(self.robot_driver.connection_status, self.gripper.connection_status, self.read_admission_status, vision_status=self.vision_health)
        self.game_bridge = SupervisedGameBridge(url, self.task_lock, status_provider=self.system_status.collect, cycle=self.fixed_cycle)
        self._started = False
        self._closed = False
        self._startup_thread = None
        for note in self.calibration_errors:
            print('Calibration:',note,flush=True)

    @contextmanager
    def quiet_inference(self):
        log = logging.getLogger(__name__)
        with self.onnx_worker.suspended(), self.yolo_worker.suspended():
            print('VISION_BACKGROUND_QUIET physical_task', flush=True)
            try:
                yield
            finally:
                print('VISION_BACKGROUND_RESUME physical_task', flush=True)

    def vision_health(self):
        return {'camera': self.camera.status(), 'onnx':self.onnx_worker.status(), 'yolo':self.yolo_worker.status(), 'publisher':self.publisher.status_text()}

    def read_admission_status(self):
        reasons = list(self.calibration_errors)
        flags = {}
        try:
            safety = robot_config(self.root)['safety']
            flags = {k:safety.get(k) for k in ('enable_motion','tcp_payload_verified','collision_review_verified')}
            if any(v is not True for v in flags.values()):
                reasons.append('Cấu hình motion/TCP-payload/collision chưa xác minh.')
        except Exception as exc:
            reasons.append('Cấu hình robot: '+str(exc))
        # This is a read-only application sample, not an execution authority.
        # A frame is acquired by D435i; ONNX/YOLO own inference independently.
        # Skip a contended sample rather than declaring the whole system busy.
        # The polling cache retains its original timestamp and expires normally.
        if not self.vision_lock.acquire(blocking=False):
            return None
        try:
            camera = self.registration.camera_status(live_check=False)
            camera['reasons'] = list(dict.fromkeys([*(camera.get('reasons') or []), *self.calibration_errors]))
            try:
                self.raw.fresh()
                self.fixed.locked()
                if self.onnx_worker.status().get('lock_ok') is not True:
                    raise ValueError('Chưa có kiểm tra khóa ONNX mới trên phiên camera hiện tại.')
                camera['live_camera_check'] = True
            except ValueError as exc:
                camera['live_camera_check'] = False
                camera['live_camera_warning'] = str(exc)
                reasons.append(str(exc))
        finally:
            self.vision_lock.release()
        reasons.extend(camera.get('reasons') or [])
        # Gripper connection/session health already comes from its own provider.
        return {'reasons':list(dict.fromkeys(reasons)), 'busy':self.task_lock.active,
                'safety_flags':flags, 'calibration':{'reasons':[],'scope':'board registration reported under camera'},
                'camera':camera}

    def start(self):
        if self._closed:
            raise RuntimeError('Runtime closed; start a new process')
        if self._started:
            return
        self._started = True
        for service in (self.game_bridge, self.system_status, self.publisher, self.camera, self.onnx_worker, self.yolo_worker, self.publication):
            service.start()
        self._startup_thread = threading.Thread(target=self.gripper.connect_at_startup, args=(self.gripper_settings,), kwargs={'config_error':self.gripper_config_error}, name='susgrip-startup', daemon=True)
        self._startup_thread.start()

    def close(self):
        if self._closed:
            return
        self._closed = True
        for service in (self.publication,self.camera,self.onnx_worker,self.yolo_worker,self.system_status,self.game_bridge,self.publisher,self.live_telemetry):
            try:
                service.close()
            except Exception as exc:
                print('Runtime close:', type(exc).__name__, str(exc), flush=True)
        # Retain original coordinated shutdown; this is not a physical stop command.
        with self.task_lock:
            self.gripper.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description='Xiangqi UR3e runtime (no UI required)')
    parser.add_argument('--ui', action='store_true', help='Attach optional local Gradio Workbench')
    args = parser.parse_args(argv)
    runtime = Runtime()
    demo = None
    try:
        runtime.start()
        print('Core runtime started. Ctrl+C to stop. No automatic motion.', flush=True)
        if args.ui:
            try:
                from ui.workbench import launch
                demo = launch(runtime)
            except Exception as exc:
                print('Workbench unavailable; core continues:', type(exc).__name__, str(exc), flush=True)
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
    finally:
        try:
            if demo is not None:
                demo.close()
        finally:
            runtime.close()

if __name__ == '__main__':
    main()

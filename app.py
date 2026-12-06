"""Realtime Xiangqi board recognition -> stable BOARD_SNAPSHOT -> Node WebSocket.

Keep the existing project assets beside this file:
  core/chessboard_detector.py
  onnx/pose/4_v6-0301.onnx
  onnx/layout_recognition/nano_v3-0319.onnx
  resources/*.png (optional piece images for the Gradio preview)
"""

import base64
import inspect
import json
import os
import queue
import threading
import time
from pathlib import Path

import gradio as gr
import cv2
import numpy as np
from project_config import (camera_config, camera_intrinsics, robot_config, home_q,
                            susgrip_connection, DEFAULT_SUSGRIP_CONNECTION)
from vision.fixed_camera import FixedCamera, CELLS, FIT, CHECK, CORNERS, grid_pixels, atomic_json, rc, matrix
import websocket
from dotenv import load_dotenv
from core.chessboard_detector import ChessboardDetector
from core.helper_4_kpt import extract_chessboard
from vision.temporal_stabilizer import TemporalBoardStabilizer
from vision.base_registration import BaseRegistration
from vision.project_datum import reference_z_mm
from vision.a0_focus import highlight_a0
from vision.dashboard_camera import camera_health
from robot_controller.ur3e_driver import UR3eDriver
from robot_controller.adaptive_board_test import AdaptiveBoardTest, LINEAR_CHOICES, JOINT_CHOICES
from robot_controller.live_telemetry import LiveTelemetry
from contextlib import nullcontext
from robot_controller.gripper_session import GripperSession
from robot_controller.pick_place import PickPlace
from robot_controller.hardware_cycle import PickPlaceService, PhysicalTaskLock, _try_work
from robot_controller.fixed_pick_place_cycle import FixedPickPlaceCycle
from vision.service import VisionService
from robot_controller.supervised_game import SupervisedGameBridge, FullBoardConsensus
from robot_controller.system_status import SystemStatus
from robot_controller.piece_spec import PIECE_DIAMETER_MM
from robot_controller.cycle_preflight import feedback_after_move
from robot_controller.precision_preview import PrecisionPreview
from robot_controller import ur3e_driver as arm_motion
import atexit
from robot_controller.planner_view import draw_route
from tools.pick_place_demo import simulate as simulate_pick_place, CELLS as DEMO_CELLS, OBSTACLE as DEMO_OBSTACLE

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
POSE_MODEL = ROOT / "onnx/pose/4_v6-0301.onnx"
CLASSIFIER_MODEL = ROOT / "onnx/layout_recognition/nano_v3-0319.onnx"
WS_URL = os.getenv("XIANGQI_WS_URL", "ws://127.0.0.1:3000/ws")
STABLE_FRAMES = int(os.getenv("BOARD_STABLE_FRAMES", "4"))

for model_path in (POSE_MODEL, CLASSIFIER_MODEL):
    if not model_path.is_file():
        raise FileNotFoundError(f"Không tìm thấy model: {model_path}")

print("Loading Xiangqi ONNX models...")
detector = ChessboardDetector(
    pose_model_path=str(POSE_MODEL),
    full_classifier_model_path=str(CLASSIFIER_MODEL),
)
print("Detector ready.")
FIXED_CONFIG = camera_config(ROOT)
fixed = FixedCamera(ROOT / "calibration_v7/board_session.json", FIXED_CONFIG["min_corner_score"], FIXED_CONFIG["max_corner_drift_px"], FIXED_CONFIG["stable_frames"])
task_lock = PhysicalTaskLock()  # caller-side physical tasks/commissioning only; never passed to a driver
vision_lock = threading.RLock()  # camera/model/registered observations


ROUTE_CONFLICT = 'ROUTE_CONFLICT: tuyến vật lý/hiệu chuẩn đang sử dụng điều kiện hiện tại; chưa nhận tác vụ.'

vision_service = VisionService()
yolo = None
intrinsics = camera_intrinsics(ROOT, FIXED_CONFIG)
# Bind a saved lock to the image preprocessing configuration, including calibration contents.
from calibration_identity import camera_profile_id
profile_id = camera_profile_id(intrinsics)
if fixed.data.get("corners") is not None and fixed.data.get("profile_id") != profile_id:
    fixed.data.update(corners=None, image_wh=None, samples={}, top_pixels={}, top_checks={}, board_pixel_checks={})
    # Runtime rejects mismatched lock in memory; do not rewrite calibration.
registration = BaseRegistration(ROOT, fixed, profile_id)
robot_driver = UR3eDriver(ROOT)
board_test = AdaptiveBoardTest(registration,robot_driver)
live_telemetry=LiveTelemetry()
atexit.register(live_telemetry.close)

gripper=GripperSession()
gripper_settings = dict(DEFAULT_SUSGRIP_CONNECTION)
gripper_config_error = None
try:
    gripper_settings = susgrip_connection(ROOT)
except Exception as exc:
    gripper_config_error = str(exc)  # no fallback auto-connect on invalid configuration
def close_gripper_at_exit():
    # Preserve task/connection lifetime on process exit, without a driver-level shared lock.
    with task_lock:
        gripper.close()

atexit.register(close_gripper_at_exit)
pick_place=PickPlace(registration,robot_driver,gripper=gripper)
# Explicit composition of implemented components; candidate preparation only.
# The live observation adapter is evaluated only when the service is called.
hardware_cycle=PickPlaceService(pick_place,task_lock,
                               snapshot_provider=lambda src,dst,**kw: manual_cycle_snapshot(src,dst,**kw))
fixed_cycle=FixedPickPlaceCycle(registration,robot_driver,gripper,
                               snapshot_provider=lambda src,dst,**kw: manual_cycle_snapshot(src,dst,**kw))
precision_preview=PrecisionPreview(registration,robot_driver)



# Detector notation -> shared game notation used by server/public/js/xiangqi.js.
LABEL_TO_CODE = {
    "K": "r_k", "A": "r_a", "B": "r_b", "N": "r_n",
    "R": "r_r", "C": "r_c", "P": "r_p",
    "k": "b_k", "a": "b_a", "b": "b_b", "n": "b_n",
    "r": "b_r", "c": "b_c", "p": "b_p", ".": None,
}
LABEL_TO_CHINESE = {
    ".": "Ô trống", "x": "Bị che khuất",
    "K": "红帅", "A": "红士", "B": "红相", "N": "红马",
    "R": "红车", "C": "红炮", "P": "红兵",
    "k": "黑将", "a": "黑仕", "b": "黑象", "n": "黑傌",
    "r": "黑車", "c": "黑砲", "p": "黑卒",
}
LABEL_TO_IMAGE = {
    "K": "red_K.png", "A": "red_A.png", "B": "red_B.png",
    "N": "red_N.png", "R": "red_R.png", "C": "red_C.png",
    "P": "red_P.png", "k": "black_k.png", "a": "black_a.png",
    "b": "black_b.png", "n": "black_n.png", "r": "black_r.png",
    "c": "black_c.png", "p": "black_p.png",
}
_image_cache = {}


def image_data(filename: str) -> str:
    if filename not in _image_cache:
        path = ROOT / "resources" / filename
        if not path.is_file():
            return ""
        _image_cache[filename] = "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")
    return _image_cache[filename]


def board_html(labels):
    rows = []
    for row in labels:
        cells = []
        for label in row:
            if label == ".":
                content = ""
            elif label == "x":
                content = '<span style="color:#dc2626;font-weight:bold">UNKNOWN</span>'
            else:
                src = image_data(LABEL_TO_IMAGE.get(label, ""))
                content = f'<img src="{src}" width="48" height="48" style="object-fit:contain">' if src else label
            title = LABEL_TO_CHINESE.get(label, label)
            cells.append(
                '<td title="{}" style="width:52px;height:52px;text-align:center;'
                'border:1px solid #9b825d;background:#f0dfbd">{}</td>'.format(title, content)
            )
        rows.append("<tr>" + "".join(cells) + "</tr>")
    return '<div style="overflow:auto"><table style="border-collapse:collapse;margin:auto">{}</table></div>'.format("".join(rows))


def parse_detector_output(labels_text: str):
    lines = ["".join(line.split()) for line in labels_text.strip().splitlines() if line.strip()]
    labels = [list(line) for line in lines]
    if len(labels) != 10 or any(len(row) != 9 for row in labels):
        raise ValueError("Kết quả không phải ma trận 10x9; độ dài từng hàng: " + str([len(row) for row in labels]))
    unknown = sorted({char for row in labels for char in row if char not in LABEL_TO_CHINESE})
    if unknown:
        raise ValueError(f"Detector trả về nhãn không xác định: {unknown}")
    board = []
    for row in labels:
        converted = []
        for char in row:
            if char == "x":
                converted.append("UNKNOWN")
            else:
                converted.append(LABEL_TO_CODE[char])
        board.append(converted)
    return labels, board


class WebSocketPublisher:
    """Background, reconnecting publisher. Camera inference never waits for network I/O."""
    def __init__(self, url):
        self.url = url
        self.messages = queue.Queue(maxsize=1)  # latest complete state wins
        self.connected = False
        self.last_error = None
        self.thread = threading.Thread(target=self._run, name="xiangqi-ws-publisher", daemon=True)
        self.thread.start()

    def publish(self, payload):
        try:
            self.messages.put_nowait(payload)
        except queue.Full:
            try:
                self.messages.get_nowait()
            except queue.Empty:
                pass
            try:
                self.messages.put_nowait(payload)
            except queue.Full:
                pass

    def clear(self):
        while True:
            try: self.messages.get_nowait()
            except queue.Empty: break

    def status_text(self):
        if self.connected:
            return f"WebSocket: CONNECTED → {self.url}"
        if self.last_error:
            return f"WebSocket: RECONNECTING ({self.last_error})"
        return f"WebSocket: CONNECTING → {self.url}"

    def _run(self):
        while True:
            conn = None
            try:
                conn = websocket.create_connection(self.url, timeout=3)
                conn.settimeout(0.2)
                conn.send(json.dumps({"type": "HELLO", "role": "camera", "client": "app.py"}))
                self.connected = True
                self.last_error = None
                print(f"[WS] Connected to {self.url}")
                while True:
                    try:
                        payload = self.messages.get(timeout=0.2)
                        conn.send(json.dumps(payload, ensure_ascii=False))
                    except queue.Empty:
                        pass
                    try:
                        # Drain WELCOME / heartbeat messages so the socket remains healthy.
                        conn.recv()
                    except websocket.WebSocketTimeoutException:
                        pass
            except Exception as exc:  # reconnect on server restart / network interruption
                self.connected = False
                self.last_error = str(exc)[:120]
                print("[WS] Disconnected:", self.last_error)
                time.sleep(1.0)
            finally:
                self.connected = False
                if conn:
                    try:
                        conn.close()
                    except Exception:
                        pass


stabilizer = TemporalBoardStabilizer(
    window_size=int(os.getenv("BOARD_STABLE_WINDOW", "7")),
    min_votes=int(os.getenv("BOARD_STABLE_MIN_VOTES", str(STABLE_FRAMES))),
    min_ratio=float(os.getenv("BOARD_STABLE_MIN_RATIO", "0.55")),
    min_known_cells=int(os.getenv("BOARD_MIN_KNOWN_CELLS", "72")),
    republish_seconds=float(os.getenv("BOARD_REPUBLISH_SECONDS", "4.0")),
)
publisher = WebSocketPublisher(WS_URL)
full_consensus = FullBoardConsensus(STABLE_FRAMES)
last_consensus_epoch = None

def reset_game_vision():
    with vision_lock:
        stabilizer.reset()
        full_consensus.reset()
        publisher.clear()

def invalidate_manual_plans():
    board_test.clear()

def read_admission_status():
    if not vision_lock.acquire(blocking=False):
        return {'reasons':['Camera/hiệu chuẩn đang cập nhật; chưa có kết luận mới.'], 'busy':True}
    try:
        report = hardware_cycle.admission_report()
        report['busy'] = task_lock.active
        return report
    finally:
        vision_lock.release()


system_status = SystemStatus(robot_driver.connection_status,
                             gripper.connection_status, read_admission_status)
game_bridge = SupervisedGameBridge(WS_URL, hardware_cycle, status_provider=system_status.collect)



def verify_yolo_board(frame, expected):
    """Cross-check full ONNX position using calibrated piece-top detections.
    Reject ambiguous/unknown/out-of-grid detections; no pose or motion emitted.
    """
    global yolo
    try:
        calibration = registration.piece_preview([], 'A0', 'A1')
        if (calibration['mapping_mode'] != 'piece_top_plane' or not calibration['top_check_complete'] or
            max(calibration['top_check_errors_mm'].values(),default=999)>3):
            return False, 'YOLO: cần 4 điểm mặt trên và 3 điểm kiểm chứng.'
        if yolo is None:
            from vision.yolo_detector import YoloPieceDetector
            c=FIXED_CONFIG['yolo']; yolo=YoloPieceDetector(str(ROOT/c['weights']),c['confidence'],c['image_size'],augment=False)
        result=registration.piece_preview(yolo.detect(cv2.cvtColor(frame,cv2.COLOR_RGB2BGR)), 'A0','A1')
        seen=[[None]*9 for _ in range(10)]
        if result['unassigned']:
            return False, 'YOLO: còn detection ngoài lưới; kiểm tra bàn và quân bị ăn.'
        for d in result['candidates']:
            col,row=d['grid_col_row']; r,k=rc(d['cell'])
            if d['ambiguous'] or d['piece'] is None or np.hypot(row-r,col-k)>.35 or seen[r][k] is not None:
                return False, 'YOLO: quân/ô chưa rõ hoặc gán trùng.'
            seen[r][k]=d['piece']
        return (True,'YOLO + ONNX khớp toàn bộ bàn.') if seen==expected else (False,'YOLO và ONNX chưa khớp.')
    except Exception as exc:
        return False, 'YOLO chưa xác minh: '+str(exc)


def commit_game_frame(frame, board, received_ms, received_monotonic, enabled):
    """Only idle, fresh observations may affect game consensus or publication.

    Native inference runs outside the task-state guard. If a physical task begins
    during YOLO, discard the result even if that task has already ended.
    Called with vision_lock held.
    """
    global last_consensus_epoch
    with task_lock.observation(received_monotonic) as epoch:
        if epoch is None:
            return False
        if last_consensus_epoch != epoch:
            reset_game_vision()
            last_consensus_epoch = epoch
        if not enabled or not 0 <= int(time.time()*1000)-received_ms <= 5000:
            reset_game_vision()
            return False
        strict = full_consensus.observe(board, received_ms)
        stable_result = stabilizer.observe(board)
        verify_due = strict and received_ms-full_consensus.last_sent >= 2000
        if not verify_due:
            if stable_result is not None and not strict:
                publisher.publish({"type":"BOARD_SNAPSHOT","source":"ivcam","sequence":received_ms,"timestamp":received_ms,"stable":True,"hardwareVerified":False,"knownCells":stable_result["known_cells"],"confidence":stable_result["confidence"],"board":stable_result["board"]})
            return True
    ok,note = verify_yolo_board(frame,board)
    with task_lock.observation(received_monotonic) as epoch:
        if epoch is None:
            return False
        if not 0 <= int(time.time()*1000)-received_ms <= 5000:
            reset_game_vision()
            return False
        full_consensus.last_sent = received_ms
        full_consensus.yolo_note = note
        full_consensus.yolo_timestamp = received_ms if ok else 0
        publisher.publish({"type":"BOARD_SNAPSHOT","source":"ivcam","sequence":received_ms,"timestamp":received_ms,"stable":True,"hardwareVerified":True,"yoloVerified":bool(ok),"knownCells":90,"board":board})
        return True


def detect_frame(frame):
    observation = vision_service.observe(frame)
    # Raw acquisition and diagnostic inference are independent of physical tasks.
    if not vision_lock.acquire(blocking=False):
        return frame, None, [], "<p>Ảnh trực tiếp; bộ nhận dạng đang bận.</p>", vision_service.status(), publisher.status_text()
    try:
        received_ms = observation.received_ms if observation is not None else int(time.time()*1000)
        stamp = observation.received_monotonic if observation is not None else time.monotonic()
        if time.monotonic()-stamp > 2:
            with task_lock.observation(stamp) as epoch:
                if epoch is not None: reset_game_vision()
            return frame, None, [], "<p>Ảnh cũ; bỏ qua.</p>", vision_service.status(), publisher.status_text()
        return _detect_frame(frame, received_ms, received_monotonic=stamp)
    finally:
        vision_lock.release()


def _detect_frame(frame, received_ms=None, *, received_monotonic=None):
    received_ms = received_ms or int(time.time()*1000)
    received_monotonic = time.monotonic() if received_monotonic is None else received_monotonic
    if frame is None:
        fixed.raw=None
        with task_lock.observation(received_monotonic) as epoch:
            if epoch is not None:
                fixed.invalidate(); reset_game_vision()
        return None, None, [], "<p>Đang chờ camera...</p>", "", publisher.status_text()
    started = time.perf_counter()
    diagnostic_img = None
    diagnostic_scores = ""
    rectified_preview = None
    geometry_observed = False
    try:
        if intrinsics is not None:
            h,w=frame.shape[:2]
            if intrinsics["image_wh"] != [w,h]: raise ValueError("Intrinsics resolution mismatch")
            frame=cv2.undistort(frame,np.asarray(intrinsics["camera_matrix"],float),np.asarray(intrinsics["dist_coeffs"],float))
        fixed.remember_raw(frame)
        bgr=cv2.cvtColor(frame,cv2.COLOR_RGB2BGR)
        try:
            corners, corner_scores=detector.pred_keypoints(bgr)
        except Exception:
            # A missing ONNX prediction must not prevent locked preview.
            corners, corner_scores=np.full((4,2),np.nan),np.zeros(4)
        # Keep raw predictions visible even when calibration rejects a frame.
        diagnostic_img = frame.copy()
        points = np.asarray(corners, dtype=float)
        raw_scores = np.asarray(corner_scores, dtype=float).reshape(-1)
        diagnostic_scores = "Score (tham khao) | " + " | ".join(
            f"{cell}={score:.4f}" for cell, score in zip(CORNERS, raw_scores))
        if points.shape == (4, 2) and raw_scores.shape == (4,):
            h, w = frame.shape[:2]
            for cell, uv, score in zip(CORNERS, points, raw_scores):
                if not np.isfinite(uv).all():
                    continue
                u, v = map(int, np.clip(uv, [0, 0], [w-1, h-1]))
                color = (40, 220, 90)
                cv2.circle(diagnostic_img, (u, v), 7, color, 2)
                cv2.putText(diagnostic_img, f"{cell} {score:.3f}",
                            (max(0, min(u+8, w-125)), max(16, min(v-8, h-5))),
                            cv2.FONT_HERSHEY_SIMPLEX, .5, color, 2, cv2.LINE_AA)
        # Live ONNX is a monitor, not the geometry source after an operator lock.
        has_lock = fixed.data.get("corners") is not None
        try:
            with task_lock.observation(received_monotonic) as epoch:
                if epoch is not None:
                    live = fixed.observe(frame, points, raw_scores, received_monotonic=received_monotonic)
                    geometry_observed = True
                    live_error = None
                else:
                    # Diagnostic perspective only; do not alter registered evidence.
                    live = matrix(points, frame.shape)
                    live_error = 'Tác vụ vật lý đang chạy hoặc ảnh thuộc tác vụ trước.'
        except ValueError as exc:
            live = None
            live_error = str(exc)
        lock_ok = False
        h, w = frame.shape[:2]
        resolution_changed = has_lock and fixed.data.get("image_wh") != [w,h]
        if has_lock and not resolution_changed:
            used_corners = np.asarray(fixed.data["corners"], dtype=float)
            draw_m = matrix(used_corners, frame.shape)
            try:
                if not geometry_observed:
                    raise ValueError(live_error or "Chỉ xem trước; chưa có ảnh xác minh mới.")
                fixed.locked()
                lock_ok = True
                lock_note = "LOCK OK / FIXED perspective"
            except ValueError as exc:
                lock_note = "LOCK WARNING / FIXED preview only: " + (live_error or str(exc))
        else:
            if live is None:
                raise ValueError(live_error or "Invalid corner prediction")
            used_corners = points
            draw_m = live
            lock_note = (f"PREVIEW ONLY / Do phan giai cu {fixed.data.get('image_wh')} -> moi {[w,h]}; mo start_calibration.bat de khoa lai"
                         if resolution_changed else "PREVIEW ONLY / Chua khoa 4 goc; mo start_calibration.bat")
        # Do not publish from a changing or unverified registration. A low-score
        # frame or excessive drift may keep a frozen preview, never unlock it.
        rectified_preview, _, _ = extract_chessboard(frame, used_corners)
        overlay = frame.copy()
        grid_color = (40,230,90) if lock_ok else (255,175,40)
        for cell,uv in zip(CELLS,grid_pixels(draw_m)):
            u,v=map(int,np.round(uv))
            cv2.circle(overlay,(u,v),3,grid_color,-1)
            cv2.putText(overlay,cell,(u+4,v-4),cv2.FONT_HERSHEY_SIMPLEX,.35,grid_color,1,cv2.LINE_AA)
        for cell,uv in zip(CORNERS,used_corners):
            u,v=map(int,uv)
            cv2.circle(overlay,(u,v),6,grid_color,2)
            cv2.putText(overlay,cell,(u+6,v+14),cv2.FONT_HERSHEY_SIMPLEX,.5,grid_color,2)
        # Separate raw ONNX markers, so diagnostic motion cannot be mistaken for grid motion.
        if has_lock and not resolution_changed and points.shape == (4,2):
            for uv in points:
                if np.isfinite(uv).all() and 0<=uv[0]<frame.shape[1] and 0<=uv[1]<frame.shape[0]:
                    cv2.drawMarker(overlay,tuple(np.round(uv).astype(int)),(255,65,65),cv2.MARKER_CROSS,9,1)
        highlight_a0(overlay, used_corners)
        diagnostic_img=overlay
        rectified_img, labels_text, scores = detector.extract_chessboard_and_classifier_layout(frame,used_corners)
        labels, board = parse_detector_output(labels_text)
        frame_known_cells = sum(1 for row in board for cell in row if cell != "UNKNOWN")
        snapshot_eligible = commit_game_frame(frame, board, received_ms, received_monotonic, lock_ok)
        table = [[LABEL_TO_CHINESE.get(ch, ch) for ch in row] for row in labels]
        elapsed = time.perf_counter()-started
        timing=f"{lock_note} | Nguon khoa: {fixed.data.get('corner_source','cu') if has_lock and not resolution_changed else 'ONNX xem truoc'} | {w}x{h} px | {frame_known_cells}/90 | {elapsed:.2f}s | Game snapshot eligible: {snapshot_eligible}"
        html=board_html(labels)
        if not lock_ok:
            html='<p style="color:#a65b00;font-weight:bold">Chỉ xem trước: chưa khóa góc hoặc kiểm tra góc hiện tại không đạt; không gửi game, không xuất tọa độ Base. Nếu đã khóa và ghép Base, vẫn có thể thử robot theo lưới đã lưu khi camera bị che.</p>'+html
        timing += " | " + diagnostic_scores + " | " + full_consensus.yolo_note + " | Fixed geometry after lock"
        return overlay,rectified_img,table,html,timing,publisher.status_text()
    except Exception as exc:
        # Preserve valid geometry even if the independent piece classifier fails.
        with task_lock.observation(received_monotonic) as epoch:
            if epoch is not None:
                if not geometry_observed: fixed.invalidate()
                reset_game_vision()
        message=f"{type(exc).__name__}: {exc}"
        if diagnostic_scores:
            message += " | " + diagnostic_scores
        return diagnostic_img,rectified_preview,[],"<p>Không có kết quả hợp lệ. Không dùng điểm dự đoán bị từ chối để hiệu chuẩn.</p>",message,publisher.status_text()




















def manual_cycle_snapshot(src, dst, *, after=None):
    """Revalidate latest raw acquisition under task + vision locks; no game publish."""
    with task_lock, vision_lock:
        deadline = time.monotonic() + 5.0
        while True:
            item = vision_service.fresh()
            if after is None or item.received_monotonic > after:
                break
            if time.monotonic() >= deadline:
                raise RuntimeError('Không có ảnh camera mới sau khi robot về Home.')
            time.sleep(.05)
        frame = item.frame
        if intrinsics is not None:
            h, w = frame.shape[:2]
            if intrinsics['image_wh'] != [w, h]:
                raise ValueError('Intrinsics resolution mismatch')
            frame = cv2.undistort(frame, np.asarray(intrinsics['camera_matrix'], float),
                                  np.asarray(intrinsics['dist_coeffs'], float))
        corners, scores = detector.pred_keypoints(cv2.cvtColor(frame, cv2.COLOR_RGB2BGR))
        fixed.observe(frame, corners, scores, received_monotonic=item.received_monotonic)
        fixed.locked()
        return inspect_yolo(src, dst)[1]


def inspect_yolo(src,dst):
    global yolo
    with vision_lock:
        try:
            captured_monotonic,frame,_,_=fixed.require_fresh(); fixed.locked()
            if yolo is None:
                from vision.yolo_detector import YoloPieceDetector
                c=FIXED_CONFIG['yolo']; yolo=YoloPieceDetector(str(ROOT/c['weights']),c['confidence'],c['image_size'],augment=False)
            detections=yolo.detect(cv2.cvtColor(frame,cv2.COLOR_RGB2BGR))
            image=frame.copy(); raw=[]
            for d in detections:
                x1,y1,x2,y2=map(int,d.bbox_xyxy); u,v=map(int,d.center_uv)
                cv2.rectangle(image,(x1,y1),(x2,y2),(80,240,100),2); cv2.circle(image,(u,v),4,(255,70,70),-1)
                cv2.putText(image,f"{d.class_name} {d.confidence:.2f}",(x1,max(12,y1-5)),cv2.FONT_HERSHEY_SIMPLEX,.4,(80,240,100),1)
                raw.append({'class':d.class_name,'confidence':d.confidence,'pixel_uv':list(d.center_uv)})
            # Read-only result refers to the validated snapshot captured before inference.
            # vision_lock prevents a concurrent re-lock while inference runs.
            result={'motion_authorized':False,'raw_detections':raw,'snapshot_only':True,'captured_monotonic':captured_monotonic}
            try:
                preview=registration.piece_preview(detections,src,dst,intrinsics=intrinsics)
                result.update(preview)
                for item in preview['candidates']:
                    u,v=map(int,item['pixel_uv'])
                    label=f"{item['cell']} {item['offset_xy_mm']:.1f}mm"
                    if item['ambiguous']: label+=' ?'
                    cv2.putText(image,label,(u+5,v+15),cv2.FONT_HERSHEY_SIMPLEX,.48,(255,220,50),1)
            except Exception as e: result['mapping_blocked']=str(e)
            atomic_json(ROOT/'calibration_v7/export/piece_preview.json',result)
            return image,result
        except Exception as e: return None,{'error':str(e),'motion_authorized':False}





def dashboard_camera_status():
    if not vision_lock.acquire(blocking=False):
        return vision_service.status()
    try:
        return camera_health(fixed)
    finally:
        vision_lock.release()


def dashboard_tab(value):
    return gr.Tabs(selected=value)


























def grid_preview(cell,z):
    with vision_lock:
        try: return board_test.preview(cell,z)
        except Exception as e: return {'error':str(e)}


def grid_progress():
    with vision_lock:
        try: return board_test.progress()
        except Exception as e: return {'error':str(e)}


def live_robot_read(enabled):
    try:
        ip=robot_driver.direct_config_status()['robot_ip']
        return live_telemetry.read(enabled,ip,reference_z_mm())
    except Exception as e:return None,None,None,None,str(e)


def dashboard_telemetry(enabled):
    z, above, speed, scale, status = live_robot_read(enabled)
    if z is None:
        summary = "**RTDE:** " + ("Chưa có dữ liệu mới" if enabled else "Tắt theo dõi Z")
    else:
        summary = f"**Z Base:** {z:.3f} mm · **Z so với mốc dự án:** {above:.3f} mm · **TCP:** {speed:.4f} m/s · **Scaling:** {scale:.1f}%"
    return z, above, speed, scale, status, summary


def grid_summary(result):
    if not result: return "Chọn giao điểm, rồi lập tuyến."
    if result.get('error'):
        prefix = "**Chưa chạy:** " if not result.get('motion_command_attempted') else "**Đã dừng lượt chạy:** "
        details=list(dict.fromkeys(str(a['reason']) for a in result.get('height_attempts',[]) if a.get('reason')))
        note="\n\n**Nguyên nhân:** " + " · ".join(details[:3]) if details else ""
        if any('tool/plane' in x for x in details):note+="\n\nMô hình trung chuyển đang coi toàn bàn có quân. Dùng tab Gắp đặt → Xem trước Z thấp để chẩn đoán riêng (không chạy thật)."
        if result.get('alternate_error'):
            note+="\n\nTìm đường vòng: "+str(result['alternate_error'])
            extra=list(dict.fromkeys(str(a["reason"]) for a in result.get("alternate_attempts",[]) if a.get("reason")))
            if extra:note+=" · "+extra[-1]
        return prefix + str(result['error']) + note
    if result.get('reached'):
        return "**Đã đến đích.**" + (" Đã về Home." if result.get('home_reached') else "")
    if result.get('planned_route'):
        z=result.get('transit_z_add_mm'); work=result.get('selected_z_add_mm')
        msg=f"**{result.get('cell','')}" + (f" → {result['destination']} → Home" if result.get('destination') else "") + " | Đã lập tuyến.**"
        msg+=f"  Z thao tác: +{work:g} mm · Z trung chuyển: +{z:g} mm (Base {result['transit_z_m']*1000:.2f} mm)."
        if result.get('height_adjusted'):
            msg+=f"\n\nĐã đổi độ cao hover yêu cầu +{result['requested_z_add_mm']:g} → +{work:g} mm; không phải pose gắp/đặt."
        if result.get('alternate_preview_only'):
            gs=[l["precision_geometry"] for l in result["planned_route"] if l.get("precision_geometry")]
            if gs:
                g=min(gs,key=lambda x:x["estimated_gap_mm"])
                msg+=f"\n\nMô hình SUSGRIP tham chiếu: {g['estimated_gap_mm']:.2f} mm ({g['closest_pair']}); chưa đo độ mở thật, chưa xác minh vật cản."
            return msg+"\n\n**Tuyến thay thế chỉ mô phỏng.** Kiểm tra chi tiết hình học SUSGRIP và waypoint; không cấp quyền chạy thật."
        if result.get('speed_preview_only'):return msg+"\n\nTốc độ này chỉ xem trước; chọn mức chạy thử rồi lập lại tuyến."
        return msg+"\n\nKiểm tra hình và khoảng hở thực tế, rồi đánh dấu xác nhận để chạy."
    return "Chưa có tuyến."


def grid_plan_output(result):
    # The preview has a separate state; execution results never overwrite it.
    route=result if result.get('planned_route') else {}
    token=result.get('plan_id')
    return grid_summary(result),result,route,grid_route_frame(route,0),0,False,gr.update(visible=False),token,gr.update(interactive=bool(token))


def grid_run(cell,z,speed,joint_speed,home=False):
    with _try_work(task_lock, ROUTE_CONFLICT):
        board_test.clear()
        if game_bridge.reserved(): result={'error':'Trận đấu đang giữ quyền điều phối thiết bị.'}
        else: result=board_test.plan(cell,z,speed,home=home,joint_speed=joint_speed)
        return grid_plan_output(result)


def grid_home(cell,z,speed,joint_speed): return grid_run(cell,z,speed,joint_speed,True)


def grid_cycle(cell,dest,z,speed,joint_speed):
    with _try_work(task_lock, ROUTE_CONFLICT):
        board_test.clear()
        if game_bridge.reserved(): result={'error':'Trận đấu đang giữ quyền điều phối thiết bị.'}
        else: result=board_test.plan(cell,z,speed,destination=dest,joint_speed=joint_speed)
        return grid_plan_output(result)


def empty_tool_result(token,exc):
    return {'stage':'empty_tool_feedback','error':str(exc),'plan_id':token,'reached':False,'motion_command_attempted':False,'motion_accepted':False}


def grid_execute(token,ok):
    with _try_work(task_lock, ROUTE_CONFLICT):
        if game_bridge.reserved():
            board_test.clear(); result={'error':'Trận đấu đang giữ quyền điều phối thiết bị; lập tuyến mới sau khi kết thúc phiên.','reached':False,'motion_command_attempted':False}
        elif not board_test.can_review(token) or not ok:
            result=board_test.execute_reviewed(token,False)
        else:
            try:
                gripper.require_empty_idle_feedback()
            except Exception as exc:
                result=empty_tool_result(token,exc)
            else:
                result=board_test.execute_reviewed(token,ok)
        retained=token if board_test.can_review(token) else None
        return grid_summary(result),result,False,gr.update(visible=False),retained,gr.update(interactive=bool(retained))


def grid_route_frame(result,percent):
    if not result or not result.get('planned_route'):return '<p>Chưa có tuyến để xem.</p>'
    try:
        # Display only: the server-side plan object, not this JSON, authorizes reviewed execution.
        r={'source':result['cell'],'destination':result.get('destination'),'legs':[]}
        for leg in result['planned_route']:
            r['legs'].append({'name':leg['name'],'preview_q_rad':leg['sampled_q_rad']})
        rows=[{'cell':c['cell'],'z_add_mm':20,'pose_m_rad':c['reference_tcp_pose_m_rad']} for c in registration.load()['cells']]
        return draw_route(r,{'rows':rows},percent)
    except Exception as e:return '<p>Không hiển thị được tuyến.</p>'




def reset_grid():
    with task_lock: board_test.clear()
    return grid_plan_output({})
















def grip_action(action,*args):
    # A snapshot selects the physical path; GripperSession rechecks it under
    # its own local operation lock before any device write or disconnect.
    session_config = gripper.config
    physical_action = (action in ('move', 'disconnect') and
                       ((session_config is not None and session_config[0] != 'simulation')
                        or gripper.uncertain))
    plan_invalidated = False
    try:
        # Real physical tasks retain the reviewed route/environment contract.
        # Simulation, read-only connection and absent-session shutdown do not.
        with (_try_work(task_lock, ROUTE_CONFLICT) if physical_action else nullcontext()):
            if physical_action and game_bridge.reserved():
                raise RuntimeError('Trận đấu đang giữ quyền điều phối thiết bị; không chen lệnh tay gắp thủ công.')
            if action=='connect':
                info=gripper.connect(*args)
            elif action=='read':
                if gripper.driver is None:
                    session = gripper.session_status()
                    return session['blocker'] or 'Chưa kết nối', None, '--', {'session':session}
                info=gripper.inspect()
            elif action=='disconnect':
                info=gripper.disconnect(*args,task_preflight=robot_driver.require_stationary,
                                        expected_config=session_config)
            elif action=='move':
                target,confirmed,override_speed,speed,override_force,force,mode,port,slave,baud=args
                if session_config != (mode,str(port).strip(),slave,baud):
                    raise RuntimeError('Cấu hình trên giao diện khác phiên đã kết nối. Đọc trạng thái hoặc ngắt phiên rồi kết nối lại.')
                if physical_action:
                    board_test.clear()
                    plan_invalidated = True
                info=gripper.move(target,task_preflight=robot_driver.require_stationary,confirmed=confirmed,speed=speed if override_speed else None,force=force if override_force else None,expected_config=session_config)
                evidence=feedback_after_move(pick_place,info,target)
                if evidence is not None:info['grasp_evidence']=evidence
            else: raise ValueError('Unknown gripper action')
            info['plan_invalidated'] = plan_invalidated
            status=info.get('status',{}); connection=info.get('connection')
            if not connection:
                note = 'Đã dừng tự kết nối.' if info.get('outcome') == 'auto_connect_paused' else 'Đã ngắt kết nối (không phải lệnh dừng).'
                return note,None,'--',info
            label='THẬT' if connection[0]=='hardware' else 'MÔ PHỎNG'
            firmware='.'.join(map(str,info['firmware'][:3]))
            note=f"{label} | {connection[1]} / ID {connection[2]} | FW {firmware} | {info.get('outcome') or 'Đã đọc'}"
            note+=' | Sẵn sàng' if status.get('ready') else ' | Chưa sẵn sàng'
            note+=f" | Phạm vi danh định: {info['limits_mm'][0]}–{info['limits_mm'][1]} mm"
            if info.get('outcome') in ('contact','full_force'):note+=' | Tiếp xúc/lực đạt, chưa xác nhận giữ đúng quân.'
            if 'grasp_evidence' in info:note+=' | '+info['grasp_evidence']['classification']
            return note,status.get('position_mm'),status.get('object_state','--'),info
    except Exception as e:
        return 'Lỗi: '+str(e)+' | Không tự thử lại lệnh chuyển động. Nếu lệnh đã gửi, không suy ra đã dừng.',None,'--',{'error':str(e),'grasp_verified':False,'plan_invalidated':plan_invalidated}


def grip_plan_ui(info):
    # Server plans were already invalidated inside the physical command scope.
    # Update only display outputs; do not reset state or re-enter task admission.
    if isinstance(info,dict) and info.get('plan_invalidated') is True:
        return grid_plan_output({})
    return tuple(gr.skip() for _ in range(9))


def grip_move_ui(*args):
    result = grip_action('move', *args)
    return (*result, *grip_plan_ui(result[3]))


def initial_gripper_status():
    session = gripper.session_status()
    if session['driver_initialized']:
        return grip_action('read')
    note = session['blocker'] or 'Chưa kết nối'
    return note, None, '--', {'session': session}
















def clear_manual_cycle():
    return 'Chưa thực hiện chu trình.', {}


def execute_manual_cycle(src,dst,confirmed):
    with _try_work(task_lock, ROUTE_CONFLICT):
        try:
            if game_bridge.reserved():
                raise RuntimeError('Trận đấu đang giữ quyền điều phối thiết bị; không chen chu trình thủ công.')
            invalidate_manual_plans()
            result=hardware_cycle.execute_manual(src,dst,confirmed=confirmed)
            if result.get('completed') is True:
                return f'**Hoàn thành {src} → {dst}. Robot đã về Home.**', result
            msg='**Chu trình chưa hoàn thành:** '+str(result.get('error',result.get('status')))
            if result.get('motion_command_attempted') or result.get('gripper_command_attempted'):
                msg+=' Đã thử phát lệnh thiết bị; kiểm tra trạng thái thực tế, không tự chạy lại.'
            return msg, result
        except Exception as exc:
            return '**Lỗi chu trình:** '+str(exc), {'status':'error','error':str(exc),'completed':False}


def preview_precision(cell,z,opening,diameter,use_snapshot):
    with _try_work(task_lock, ROUTE_CONFLICT):
        board_test.clear()
        if game_bridge.reserved():return "Trận đấu đang giữ quyền điều phối thiết bị.",{}
        try:
            gripper.require_empty_idle_feedback()
        except Exception as exc:
            return str(exc),{'error':str(exc),'motion_command_attempted':False}
        other='E5' if cell!='E5' else 'E4'
        snapshot=inspect_yolo(cell,other)[1] if use_snapshot else None
        data=precision_preview.plan(cell,z,opening,diameter,snapshot)
        if data.get('error'):return '**Không lập được:** '+str(data['error']),data
        g=data['geometry']
        return (f"**IK đạt, Z đích Base {data['target_m_rad'][2]*1000:.3f} mm.** "
                f"Khoảng hở ước lượng {g['estimated_gap_mm']:.2f} mm ({g['closest_pair']}). "
                "Chỉ xem trước; không có lệnh chuyển động hoặc xác nhận va chạm."),data


def preview_fixed_cycle(src, dst):
    try:
        with _try_work(task_lock, ROUTE_CONFLICT):
            if game_bridge.reserved(): raise RuntimeError('Trận đấu đang giữ quyền điều phối thiết bị; chưa lập tuyến.')
            report = fixed_cycle.preview(src, dst)
        return '**Đã lập tuyến native; không gửi lệnh chuyển động.**', report
    except Exception as exc:
        return '**Lỗi lập tuyến:** '+str(exc), {'error':str(exc),'motion_authorized':False}


def execute_fixed_cycle(src, dst, op, cl, hold, release,confirmed):
    try:
        # Existing physical admission protects the other independently callable
        # app controls; the new cycle itself does not use this lock or game.
        with _try_work(task_lock, ROUTE_CONFLICT):
            if game_bridge.reserved(): raise RuntimeError('Trận đấu đang giữ quyền điều phối thiết bị; không chen chu trình thủ công.')
            invalidate_manual_plans()
            result = fixed_cycle.execute(src,dst,confirmed=confirmed,
                                         params=dict(open_mm=op,close_mm=cl,hold_mm=hold,release_mm=release))
        if result.get('completed') is True:
            return f'**Hoàn thành {src} → {dst}; đã về Home.**', result
        return '**Chưa hoàn thành:** '+str(result.get('error',result.get('status'))),result
    except Exception as exc:
        return '**Lỗi chu trình:** '+str(exc),{'error':str(exc),'completed':False}


DASHBOARD_CSS = (ROOT / "ui" / "dashboard.css").read_text(encoding="utf-8")
# UI presets only: do not write to the hardware on startup or on connect.
GRIPPER_PRESETS = json.loads((ROOT / "config" / "gripper_ui_presets.json").read_text(encoding="utf-8"))
IMAGE_VIEWER_JS = (ROOT / "ui" / "image_viewer.js").read_text(encoding="utf-8")

# Disable the in-component fullscreen layer, which can escape the image column.
# Gradio 4/5 and 6 expose different constructor options.
def dashboard_image(**kwargs):
    params = inspect.signature(gr.Image).parameters
    if "buttons" in params:
        kwargs["buttons"] = []
    elif "show_fullscreen_button" in params:
        kwargs["show_fullscreen_button"] = False
    return gr.Image(**kwargs)


def image_zoom(image_id):
    button = gr.Button("Phóng to ảnh", size="sm", variant="secondary", elem_classes=["image-zoom-button"])
    button.click(fn=None, inputs=None, outputs=None, js=IMAGE_VIEWER_JS.replace("__IMAGE_ID__", json.dumps(image_id)), queue=False)
    return button


def nav_handler(page_id):
    def select(evt: gr.SelectData):
        return dashboard_tab(page_id) if evt.selected else gr.skip()
    return select

# Gradio 4/5 accept CSS on Blocks; Gradio 6 moved it to launch().
CSS_AT_LAUNCH = "css" in inspect.signature(gr.Blocks.launch).parameters
BLOCK_STYLE = {} if CSS_AT_LAUNCH else {"css": DASHBOARD_CSS}
NAV_ITEMS = [("01 Camera", "camera"),
             ("03 Robot / Home", "robot"), ("04 Tay gắp", "gripper"),
             ("05 Gắp đặt", "pick"), ("07 Mô phỏng gắp đặt", "pick_demo"), ("08 Gắp đặt thật Z 5,75", "pick_fixed")]

with gr.Blocks(title="Xiangqi UR3e | Dashboard V7.27", fill_width=True, **BLOCK_STYLE) as demo:
    with gr.Column(elem_id="dashboard-header"):
        gr.Markdown("# XIANGQI · UR3e  /  V7.27\nĐiều khiển cục bộ · Một camera · Game Server điều phối", elem_id="dashboard-brand")
        telemetry_summary=gr.Markdown("**RTDE:** Tắt theo dõi Z",elem_id="telemetry-summary")
        # Real native tab bar in its own header, independent from the camera and controls.
        nav_tabs = []
        with gr.Tabs(selected="camera", elem_id="dashboard-nav"):
            for label, page_id in NAV_ITEMS:
                with gr.Tab(label, id=page_id) as nav_tab:
                    gr.Markdown("", visible=False)
                nav_tabs.append((nav_tab, page_id))
    with gr.Row(elem_id="dashboard-workspace", equal_height=False):
        with gr.Column(scale=5,min_width=320,elem_id="dashboard-camera"):
            gr.Markdown("### Quan sát & trạng thái", elem_classes=["section-title"])
            camera_health_status=gr.Markdown("Chưa nhận ảnh camera.",elem_id="camera-health")
            with gr.Accordion("Robot · RTDE (Z, tốc độ · chỉ đọc)",open=False,elem_id="robot-telemetry"):
                live_enabled=gr.Checkbox(value=False,label="Theo dõi Z và tốc độ thực qua RTDE (chỉ đọc)")
                with gr.Row():
                    live_z=gr.Number(label="Z Base (mm)",interactive=False)
                    live_above=gr.Number(label="Z so với mốc dự án (mm)",interactive=False)
                with gr.Row():
                    live_speed=gr.Number(label="TCP (m/s)",interactive=False)
                    live_scale=gr.Number(label="Speed scaling (%)",interactive=False)
                live_status=gr.Textbox(label="Trạng thái RTDE",interactive=False)
                live_outputs=[live_z,live_above,live_speed,live_scale,live_status,telemetry_summary]
            with gr.Accordion("Camera nguồn · webcam",open=True,elem_id="raw-camera-panel"):
                webcam=dashboard_image(label="Camera duy nhất (bật tại đây)",sources=["webcam"],type="numpy",streaming=True,height=180,elem_id="camera-input")
                image_zoom("camera-input")
            keypoints_output=dashboard_image(label="Ảnh camera + ONNX / lưới 90 điểm / A0",height=280,interactive=False,elem_id="camera-overlay")
            image_zoom("camera-overlay")
            gr.Markdown("A0 đỏ · Các góc khác xanh dương · Lưới xanh khi kiểm tra khóa đạt. Ảnh có thể bị che khi robot thao tác.",elem_classes=["small-note"])
            live_timer=gr.Timer(0.5,active=True)
            live_timer.tick(dashboard_telemetry,live_enabled,live_outputs,queue=False,show_progress="hidden")
            live_enabled.change(dashboard_telemetry,live_enabled,live_outputs,queue=False,show_progress="hidden")
            camera_timer=gr.Timer(1.0,active=True)
            camera_timer.tick(dashboard_camera_status,None,camera_health_status,queue=False,show_progress="hidden")
        with gr.Column(scale=7,min_width=320,elem_id="dashboard-controls"):
            with gr.Tabs(selected="camera",elem_id="dashboard-pages") as pages:
                with gr.Tab('01 · Camera / YOLO',id="camera"):
                    gr.Markdown("## 01 · Camera & nhận diện\nDữ liệu chuẩn chỉ đọc. Khi cần hiệu chuẩn, đóng ứng dụng và mở start_calibration.bat.")
                    with gr.Accordion("Nhận diện bàn cờ / game",open=True):
                        rectified_output=dashboard_image(label="Ảnh chỉnh phối cảnh",height=280,interactive=False,elem_id="camera-rectified")
                        image_zoom("camera-rectified")
                        board_output=gr.HTML(elem_id="recognized-board")
                        with gr.Accordion("Dữ liệu nhận diện / WebSocket",open=False):
                            labels_output=gr.Dataframe(headers=[f"Cột {i + 1}" for i in range(9)],interactive=False,wrap=True)
                            timing_output=gr.Textbox(label="Chẩn đoán",interactive=False)
                            socket_output=gr.Textbox(label="WebSocket",interactive=False)
                    with gr.Accordion("YOLO snapshot / tâm quân",open=True):
                        gr.Markdown("Quân cao 10 mm. Khi chưa có nội tham số camera hoặc dữ liệu mặt trên cũ, tọa độ XY chỉ là chiếu mặt bàn. Để dùng game thật, phải đo mặt trên và kiểm chứng độc lập. Kết quả chưa phải pose gắp.")
                        with gr.Row():
                            source=gr.Dropdown(choices=list(CELLS),value="E4",label="Ô nguồn")
                            destination=gr.Dropdown(choices=list(CELLS),value="E5",label="Ô đích")
                        yolo_btn=gr.Button("YOLO snapshot",variant="primary")
                        yolo_img=dashboard_image(label="YOLO / tâm và độ lệch",height=280,interactive=False,elem_id="camera-yolo")
                        image_zoom("camera-yolo")
                        yolo_json=gr.JSON(label="Tọa độ Base / sai lệch")
                        yolo_btn.click(inspect_yolo,[source,destination],[yolo_img,yolo_json])
                with gr.Tab('03 · Robot / Home',id="robot"):
                    gr.Markdown("## 03 · Robot / Home")
                    with gr.Accordion("Điều khiển chuyển động",open=True):
                        gr.Markdown("**1. Chọn điểm → 2. Lập tuyến → 3. Xem và xác nhận → 4. Chạy.** Chỉ thử tay gắp rỗng, giám sát tại chỗ. Mô hình gần đúng không bảo đảm tránh va chạm.")
                        with gr.Row():
                            gcell=gr.Dropdown(choices=list(CELLS),value="E4",label="Giao điểm / nguồn")
                            gz=gr.Number(value=50,label="Cộng Z mong muốn (mm)")
                            gs=gr.Dropdown(choices=LINEAR_CHOICES,value=0.1,label="MoveL (m/s)")
                            gjs=gr.Dropdown(choices=JOINT_CHOICES,value=0.15,label="MoveJ (rad/s)")
                        with gr.Row():
                            go=gr.Button("Lập tuyến đến điểm (tự chọn Z)",variant="primary")
                            gh=gr.Button("Lập tuyến về Home",variant="secondary")
                        with gr.Accordion("Thử cả lượt nguồn → đích → Home (không gắp)",open=False):
                            with gr.Row():
                                gdest=gr.Dropdown(choices=list(CELLS),value="E5",label="Ô đích")
                                gcycle=gr.Button("Lập tuyến cả lượt")
                        gsummary=gr.Markdown("Chọn giao điểm, rồi lập tuyến.")
                        groute=gr.State({})
                        gview=gr.HTML("<p>Chưa có tuyến để xem.</p>")
                        gpercent=gr.Slider(0,100,value=0,step=1,label="Xem từng bước (mô hình danh định, không phải mesh thật)")
                        gpercent.change(grid_route_frame,[groute,gpercent],gview)
                        gtoken=gr.State(None)
                        gok=gr.Checkbox(value=False,label="Đã kiểm tra tuyến, khoảng hở toàn thân/tay gắp rỗng, TCP/payload, vùng bảo vệ; có giám sát tại chỗ")
                        gexecute=gr.Button("Chạy tuyến (robot thật)",variant="primary",interactive=False)
                        gr.Markdown("Nút chạy sáng khi đã có tuyến hợp lệ. Nếu chưa xác nhận, chương trình chỉ báo lý do, không gửi lệnh và không xóa tuyến.")
                        gv=gr.Button("Xác nhận TCP đúng trên giao điểm",visible=False)
                        with gr.Accordion("Chi tiết kỹ thuật / JSON / tiến độ 90 điểm",open=False):
                            gr.Markdown("Tốc độ >0,1 m/s hoặc >0,15 rad/s chỉ xem trước. Max tham chiếu 3 m/s và 3,14 rad/s chưa được kiểm chứng. Không tự phục hồi khi lỗi.")
                            gtarget=gr.JSON(label="Pose đích yêu cầu (m, rad)")
                            gresult=gr.JSON(label="Kết quả / trạng thái robot")
                            progress=gr.JSON(label="Tiến độ kiểm chứng 90 điểm")
                        for component in (gcell,gz): component.change(grid_preview,[gcell,gz],gtarget)
                        demo.load(grid_preview,[gcell,gz],gtarget)
                        demo.load(grid_progress,None,progress)
                        plan_outputs=[gsummary,gresult,groute,gview,gpercent,gok,gv,gtoken,gexecute]
                        execute_outputs=[gsummary,gresult,gok,gv,gtoken,gexecute]
                        go.click(grid_run,[gcell,gz,gs,gjs],plan_outputs,queue=False)
                        gh.click(grid_home,[gcell,gz,gs,gjs],plan_outputs,queue=False)
                        gcycle.click(grid_cycle,[gcell,gdest,gz,gs,gjs],plan_outputs,queue=False)
                        gexecute.click(grid_execute,[gtoken,gok],execute_outputs,queue=False)
                        for component in (gcell,gz,gs,gjs,gdest): component.input(reset_grid,None,plan_outputs)

                with gr.Tab('04 · Tay gắp',id="gripper"):
                    gr.Markdown("## 04 · Tay gắp SUSGRIP-2F")
                    with gr.Accordion("Điều khiển SUSGRIP-2F",open=True):
                        gr.Markdown("Thử độc lập khi cánh tay đứng yên. Kết nối chỉ đọc, không tự đóng/mở. Tự thử kết nối ban đầu mỗi 3 giây khi rảnh; nút Ngắt phiên dừng tự kết nối. Bấm Đọc trạng thái để cập nhật tab này. Tắt AUC/GUI driver cũ để giải phóng COM. Không cần ngắt COM để chạy tuyến tay gắp rỗng; kiểm tra phản hồi tay gắp và xác nhận tuyến trước khi thực hiện. Dừng vật lý phải sẵn sàng; ngắt COM không phải lệnh dừng.")
                        with gr.Row():
                            grip_mode=gr.Dropdown(choices=[('Robot thật','hardware'),('Mô phỏng','simulation')],value='hardware',label='Chế độ')
                            grip_port=gr.Textbox(value=gripper_settings['port'],label='Cổng COM')
                            grip_id=gr.Number(value=gripper_settings['slave'],precision=0,label='ID Modbus')
                            grip_baud=gr.Number(value=gripper_settings['baud'],precision=0,label='Baud')
                        with gr.Row():
                            grip_connect=gr.Button('Kết nối',variant='primary')
                            grip_read=gr.Button('Đọc trạng thái')
                            grip_disconnect=gr.Button('Ngắt phiên')
                        grip_note=gr.Textbox(value='Chưa kết nối',label='Trạng thái',interactive=False)
                        with gr.Row():
                            grip_position=gr.Number(label='Độ mở đọc từ driver (mm)',interactive=False)
                            grip_obj=gr.Textbox(label='Mã trạng thái vật',interactive=False)
                        with gr.Row():
                            grip_open=gr.Number(value=GRIPPER_PRESETS['open_mm'],precision=0,label='Vị trí mở (mm)')
                            grip_close=gr.Number(value=GRIPPER_PRESETS['close_mm'],precision=0,label='Vị trí đóng (mm)')
                            grip_target=gr.Number(value=GRIPPER_PRESETS['custom_mm'],precision=0,label='Vị trí tùy chọn (mm)')
                        gr.Markdown('Preset mặc định 130 / 1 / 40 mm theo yêu cầu. Không tự gửi lệnh khi mở giao diện hoặc kết nối. Vị trí đóng hết không phải thông số gắp quân đã hiệu chuẩn; chỉ thử khi vùng kẹp thông thoáng.')
                        grip_ok=gr.Checkbox(value=False,label='Đã kiểm tra vùng kẹp, thông số, cánh tay đứng yên và có giám sát')
                        with gr.Row():
                            grip_open_btn=gr.Button('Mở',variant='primary')
                            grip_close_btn=gr.Button('Đóng',variant='primary')
                            grip_go=gr.Button('Đến vị trí')
                        grip_empty=gr.Checkbox(value=False,label='Tay gắp rỗng, không còn chuyển động (để ngắt phiên thật)')
                        with gr.Accordion('Thông số tùy chọn / JSON',open=False):
                            with gr.Row():
                                grip_os=gr.Checkbox(value=False,label='Ghi tốc độ')
                                grip_speed=gr.Number(value=10,precision=0,label='Tốc độ (mm/s)')
                                grip_of=gr.Checkbox(value=False,label='Ghi lực')
                                grip_force=gr.Number(value=10,precision=0,label='Lực (%)')
                            gr.Markdown('Không đánh dấu = giữ nguyên tham số đang có trên thiết bị. Không tự ghi offset, mode hoặc cấu hình bảo vệ.')
                            grip_json=gr.JSON(label='Dữ liệu driver / lỗi')
                        grip_outputs=[grip_note,grip_position,grip_obj,grip_json]
                        demo.load(initial_gripper_status,None,grip_outputs)
                        for component in (grip_mode,grip_port,grip_id,grip_baud):
                            component.change(lambda: (False,False),None,[grip_ok,grip_empty])
                        grip_connect.click(lambda *a:grip_action('connect',*a),[grip_mode,grip_port,grip_id,grip_baud],grip_outputs,queue=False)
                        grip_read.click(lambda:grip_action('read'),None,grip_outputs,queue=False)
                        grip_disconnect.click(lambda x:grip_action('disconnect',x),grip_empty,grip_outputs,queue=False).success(lambda:False,None,grip_empty)
                        for btn,target in [(grip_open_btn,grip_open),(grip_close_btn,grip_close),(grip_go,grip_target)]:
                            btn.click(grip_move_ui,[target,grip_ok,grip_os,grip_speed,grip_of,grip_force,grip_mode,grip_port,grip_id,grip_baud],grip_outputs+plan_outputs,queue=False)
                with gr.Tab("05 · Gắp đặt",id="pick"):
                    gr.Markdown("## 05 · Gắp đặt")
                    with gr.Accordion("0. Chẩn đoán Z thấp (không di chuyển)",open=False):
                        gr.Markdown("Đưa robot tới phía trên đúng ô bằng chế độ Robot / Home hoặc Pendant. Chỉ truy vấn đoạn Z tại XY hiện tại, giữ nguyên hướng. Mô hình nhiều khối là tham chiếu, không cấp quyền chạy.")
                        with gr.Row():
                            precision_cell=gr.Dropdown(choices=list(CELLS),value="D4",label="Ô hiện tại")
                            precision_z=gr.Number(value=0,label="Cộng Z từ mốc dự án (mm; 0 = 5,75 Base)")
                            precision_opening=gr.Number(value=40,label="Độ mở giả lập (mm)")
                        with gr.Row():
                            precision_diameter=gr.Number(value=PIECE_DIAMETER_MM,label="Đường kính quân đã đo (mm)")
                            precision_camera=gr.Checkbox(value=False,label="Lấy snapshot YOLO mới (chỉ khi camera thấy rõ bàn)")
                        precision_btn=gr.Button("Kiểm tra nâng/hạ Z (chỉ xem trước)",variant="primary")
                        precision_status=gr.Markdown("Chưa kiểm tra.")
                        with gr.Accordion("Chi tiết mô hình / IK",open=False):
                            precision_json=gr.JSON()
                        precision_btn.click(preview_precision,[precision_cell,precision_z,precision_opening,precision_diameter,precision_camera],[precision_status,precision_json],queue=False)
                        for comp in (precision_cell,precision_z,precision_opening,precision_diameter,precision_camera):
                            comp.change(lambda: ("Thông số thay đổi; kiểm tra lại.",{}),None,[precision_status,precision_json])
                    with gr.Accordion("2. Gắp–đặt giữa hai ô",open=True):
                        gr.Markdown("Chọn nguồn và đích. Thực thi trực tiếp tuyến vật lý đã được nghiệm thu, không dùng tuyến xem trước. Vận hành có giám sát; nguồn có quân, đích trống, tay gắp rỗng và robot ở Home.")
                        with gr.Row():
                            pp_src=gr.Dropdown(choices=list(CELLS),value="E4",label="Nguồn")
                            pp_dst=gr.Dropdown(choices=list(CELLS),value="E5",label="Đích")
                        pp_ok=gr.Checkbox(label="Xác nhận vận hành có giám sát, khu vực thông thoáng và tay gắp rỗng",value=False)
                        pp_btn=gr.Button("Gắp–đặt nguồn → đích",variant="primary")
                        pp_status=gr.Markdown("Chưa thực hiện chu trình.")
                        with gr.Accordion("Nhật ký chu trình",open=False):
                            pp_json=gr.JSON()
                        pp_outputs=[pp_status,pp_json]
                        pp_event=pp_btn.click(execute_manual_cycle,[pp_src,pp_dst,pp_ok],pp_outputs,api_name=False,queue=False)
                        for comp in (pp_src,pp_dst):
                            comp.change(clear_manual_cycle,None,pp_outputs)
                    pp_event.success(reset_grid,None,plan_outputs)
                with gr.Tab("07 · Mô phỏng gắp đặt độc lập",id="pick_demo"):
                    gr.Markdown("### Mô phỏng cơ bản · Dijkstra\nTìm đường ngắn nhất trên lưới minh họa, gắp và đặt quân. Không kết nối thiết bị; không dùng hiệu chuẩn hoặc mô hình hình học cũ. E5 là vật cản minh họa ở tầng di chuyển.")
                    with gr.Row():
                        demo_source=gr.Dropdown(choices=[c for c in DEMO_CELLS if c!=DEMO_OBSTACLE],value="E4",label="Nguồn")
                        demo_destination=gr.Dropdown(choices=[c for c in DEMO_CELLS if c!=DEMO_OBSTACLE],value="E6",label="Đích")
                    demo_run=gr.Button("Chạy mô phỏng",variant="primary")
                    demo_view=gr.HTML("Chọn nguồn và đích rồi bấm Chạy mô phỏng.")
                    demo_run.click(simulate_pick_place,[demo_source,demo_destination],demo_view,concurrency_limit=1)
                with gr.Tab("08 · Gắp đặt thật Z 5,75",id="pick_fixed"):
                    gr.Markdown("## 08 · Gắp đặt độc lập · Z Base 5,75 mm")
                    gr.Markdown("Chu trình mới, dùng tọa độ bàn và hai thiết bị hiện có. Không dùng hồ sơ tuyến hoặc mẫu dạy của chu trình cũ. Tốc độ, TCP và Home giữ nguyên.")
                    with gr.Row():
                        fixed_src=gr.Dropdown(choices=list(CELLS),value="E4",label="Ô nguồn")
                        fixed_dst=gr.Dropdown(choices=list(CELLS),value="E5",label="Ô đích")
                        gr.Number(value=5.75,interactive=False,label="Z Base gắp/thả (mm)")
                    gr.Markdown("Nhập thông số SUSGRIP đã kiểm chứng thực tế. Không tự ghi tốc độ/lực; không lấy mẫu dạy cũ.")
                    with gr.Row():
                        fixed_open=gr.Number(value=None,precision=0,label="Lệnh mở (mm)")
                        fixed_close=gr.Number(value=None,precision=0,label="Lệnh đóng (mm)")
                    with gr.Row():
                        fixed_hold=gr.Number(value=None,precision=0,label="Độ mở khi giữ quân đã đo (mm)")
                        fixed_release=gr.Number(value=None,precision=0,label="Độ mở khi đã thả đã đo (mm)")
                    gr.Markdown("Lập tuyến là tùy chọn, chỉ truy vấn native, không phát lệnh. Chạy thật tự lập tuyến mới; hiện chưa tích hợp bộ đánh giá độc lập tuyến mang quân nên không cấp quyền chuyển động. Không yêu cầu định dạng file của chu trình cũ.")
                    fixed_ok=gr.Checkbox(value=False,label="Xác nhận bố trí và giám sát tại chỗ")
                    with gr.Row():
                        fixed_preview=gr.Button("Lập tuyến Z 5,75 (không di chuyển)")
                        fixed_run=gr.Button("Chạy gắp đặt thật",variant="primary")
                    fixed_preview_status=gr.Markdown("Chưa lập tuyến.")
                    fixed_preview_json=gr.JSON(label="Tuyến native / không phải xác minh vật lý")
                    fixed_status=gr.Markdown("Chưa chạy.")
                    fixed_json=gr.JSON(label="Nhật ký chu trình mới")
                    fixed_preview.click(preview_fixed_cycle,[fixed_src,fixed_dst],[fixed_preview_status,fixed_preview_json],queue=False,api_name=False)
                    fixed_run.click(execute_fixed_cycle,[fixed_src,fixed_dst,fixed_open,fixed_close,fixed_hold,fixed_release,fixed_ok],[fixed_status,fixed_json],queue=False,api_name=False)
                    for comp in (fixed_src,fixed_dst,fixed_open,fixed_close,fixed_hold,fixed_release):
                        comp.change(lambda: (False,"Chưa lập tuyến.",{},"Chưa chạy.",{}),None,[fixed_ok,fixed_preview_status,fixed_preview_json,fixed_status,fixed_json],queue=False)
    for nav_tab, page_id in nav_tabs:
        nav_tab.select(nav_handler(page_id),None,pages,queue=False,show_progress="hidden",trigger_mode="always_last")
    webcam.stream(fn=detect_frame,inputs=[webcam],outputs=[keypoints_output,rectified_output,labels_output,board_output,timing_output,socket_output],stream_every=0.5,concurrency_limit=1)

if __name__ == "__main__":
    gripper.connect_at_startup(gripper_settings, config_error=gripper_config_error)
    print('SUSGRIP startup:', gripper.session_status(), flush=True)
    game_bridge.start()
    demo.queue()
    demo.launch(server_name="127.0.0.1",server_port=int(os.getenv("GRADIO_PORT","7860")), **({"css": DASHBOARD_CSS} if CSS_AT_LAUNCH else {}))

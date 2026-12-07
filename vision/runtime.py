"""ONNX recognition and registered observation lifecycle, independent of Gradio.
Presentation helpers below retain the old cached board preview format; no Gradio dependency.
"""
import base64
import os
import threading
import time
from pathlib import Path
import cv2
import numpy as np
from camera.fixed_camera import CELLS, CORNERS, grid_pixels, matrix
from vision.recognition.helper_4_kpt import extract_chessboard
from vision.temporal_stabilizer import TemporalBoardStabilizer
from vision.a0_focus import highlight_a0
from game_bridge.supervised_game import FullBoardConsensus
from vision.worker import YoloRuntime

ROOT = Path(__file__).resolve().parents[1]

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


class VisionRuntime:
    def __init__(self, root, config, raw, fixed, registration, intrinsics, task_lock, vision_lock, publisher, stable_frames):
        self.root, self.config = root, config
        self.vision_service, self.fixed, self.registration = raw, fixed, registration
        self.intrinsics, self.task_lock, self.vision_lock, self.publisher = intrinsics, task_lock, vision_lock, publisher
        self.stabilizer = TemporalBoardStabilizer(
            window_size=int(os.getenv('BOARD_STABLE_WINDOW','7')),
            min_votes=int(os.getenv('BOARD_STABLE_MIN_VOTES',str(stable_frames))),
            min_ratio=float(os.getenv('BOARD_STABLE_MIN_RATIO','0.55')),
            min_known_cells=int(os.getenv('BOARD_MIN_KNOWN_CELLS','72')),
            republish_seconds=float(os.getenv('BOARD_REPUBLISH_SECONDS','4.0')))
        self.full_consensus = FullBoardConsensus(stable_frames)
        self.last_consensus_epoch = None
        self.detector = None
        self.yolo = YoloRuntime(root, config, intrinsics)
        self._generation = None
        self._frame_item = None
        self._report = {'state':'waiting','note':'Chờ ONNX'}

    def _ensure_detector(self):
        if self.detector is None:
            from vision.recognition.chessboard_detector import ChessboardDetector
            pose = self.root/'onnx/pose/4_v6-0301.onnx'
            classifier = self.root/'onnx/layout_recognition/nano_v3-0319.onnx'
            self.detector = ChessboardDetector(pose_model_path=str(pose),full_classifier_model_path=str(classifier))

    def missing(self):
        self.publisher.clear()
        if not self.vision_lock.acquire(blocking=False):
            return
        try:
            if self._generation is not None:
                self.fixed.raw = None
                self.fixed.invalidate()
                self.reset_game_vision()
                self._generation = None
        finally:
            self.vision_lock.release()

    def process(self, item):
        if not self.vision_lock.acquire(blocking=False):
            return {'state':'busy','note':'Bộ nhận dạng đang bận'}, None
        try:
            if not self.vision_service.valid(item):
                return {'state':'waiting','note':'Ảnh đã cũ'}, None
            if self._generation != item.generation:
                self.fixed.raw = None
                self.fixed.invalidate()
                self.reset_game_vision()
                self._generation = item.generation
            self._ensure_detector()
            self._frame_item = item
            self._report = {'state':'processing','note':'Đang nhận diện'}
            result = self._detect_frame(item.frame, item.received_ms, received_monotonic=item.received_monotonic)
            if not self.vision_service.valid(item):
                self.fixed.raw = None
                self.fixed.invalidate()
                self.reset_game_vision()
                return {'state':'waiting','note':'Ảnh quá hạn hoặc mất phiên camera trong lúc nhận diện'}, None
            return dict(self._report), result
        finally:
            self._frame_item = None
            self.vision_lock.release()

    def _read_piece_occupancy(self, src, dst):
        """Existing manual observation, using independent YOLO model; no motion permission."""
        with self.vision_lock:
            try:
                captured_monotonic,frame,_,_=self.fixed.require_fresh(); self.fixed.locked()
                detections=self.yolo.detect(cv2.cvtColor(frame,cv2.COLOR_RGB2BGR))
                self.fixed.require_fresh()
                raw=[{'class':d.class_name,'confidence':d.confidence,'pixel_uv':list(d.center_uv)} for d in detections]
                result={'motion_authorized':False,'raw_detections':raw,'snapshot_only':True,'captured_monotonic':captured_monotonic}
                try:
                    result.update(self.registration.map_piece_centers(detections,src,dst))
                except Exception as e:
                    result['mapping_blocked']=str(e)
                return result
            except Exception as e:
                return {'error':str(e),'motion_authorized':False}

    def reset_game_vision(self):
        with self.vision_lock:
            self.stabilizer.reset()
            self.full_consensus.reset()
            self.publisher.clear()

    def commit_game_frame(self, board, received_ms, received_monotonic, enabled):
        """Only idle, fresh observations may affect game consensus or publication.

        Called with vision_lock held.
        """
        with self.vision_service.current(self._frame_item) as current, self.task_lock.observation(received_monotonic) as epoch:
            if not current or epoch is None:
                return False
            if self.last_consensus_epoch != epoch:
                self.reset_game_vision()
                self.last_consensus_epoch = epoch
            if not enabled or not 0 <= int(time.time() * 1000) - received_ms <= 5000:
                self.reset_game_vision()
                return False
            strict = self.full_consensus.observe(board, received_ms)
            stable_result = self.stabilizer.observe(board)
            publish_due = strict and received_ms - self.full_consensus.last_sent >= 2000
            if not publish_due:
                if stable_result is not None and (not strict):
                    self.publisher.publish({'type': 'BOARD_SNAPSHOT', 'source': 'realsense_d435i', 'sequence': received_ms, 'timestamp': received_ms, 'stable': True, 'hardwareVerified': False, 'knownCells': stable_result['known_cells'], 'confidence': stable_result['confidence'], 'board': stable_result['board']}, self._frame_item.generation)
                return True
            self.full_consensus.last_sent = received_ms
            self.publisher.publish({'type': 'BOARD_SNAPSHOT', 'source': 'realsense_d435i', 'sequence': received_ms, 'timestamp': received_ms, 'stable': True, 'hardwareVerified': True, 'yoloVerified': False, 'knownCells': 90, 'board': board}, self._frame_item.generation)
            return True

    def _detect_frame(self, frame, received_ms=None, *, received_monotonic=None):
        received_ms = received_ms or int(time.time() * 1000)
        received_monotonic = time.monotonic() if received_monotonic is None else received_monotonic
        if frame is None:
            self.fixed.raw = None
            with self.task_lock.observation(received_monotonic) as epoch:
                if epoch is not None:
                    self.fixed.invalidate()
                    self.reset_game_vision()
            return (None, None, [], '<p>Đang chờ camera...</p>', '', self.publisher.status_text())
        started = time.perf_counter()
        diagnostic_img = None
        diagnostic_scores = ''
        rectified_preview = None
        geometry_observed = False
        try:
            if self.intrinsics is not None:
                h, w = frame.shape[:2]
                if self.intrinsics['image_wh'] != [w, h]:
                    raise ValueError('Intrinsics resolution mismatch')
                frame = cv2.undistort(frame, np.asarray(self.intrinsics['camera_matrix'], float), np.asarray(self.intrinsics['dist_coeffs'], float))
            self.fixed.remember_raw(frame, received_monotonic=received_monotonic)
            bgr = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
            try:
                corners, corner_scores = self.detector.pred_keypoints(bgr)
            except Exception:
                corners, corner_scores = (np.full((4, 2), np.nan), np.zeros(4))
            diagnostic_img = frame.copy()
            points = np.asarray(corners, dtype=float)
            raw_scores = np.asarray(corner_scores, dtype=float).reshape(-1)
            diagnostic_scores = 'Score (tham khao) | ' + ' | '.join((f'{cell}={score:.4f}' for cell, score in zip(CORNERS, raw_scores)))
            if points.shape == (4, 2) and raw_scores.shape == (4,):
                h, w = frame.shape[:2]
                for cell, uv, score in zip(CORNERS, points, raw_scores):
                    if not np.isfinite(uv).all():
                        continue
                    u, v = map(int, np.clip(uv, [0, 0], [w - 1, h - 1]))
                    color = (40, 220, 90)
                    cv2.circle(diagnostic_img, (u, v), 7, color, 2)
                    cv2.putText(diagnostic_img, f'{cell} {score:.3f}', (max(0, min(u + 8, w - 125)), max(16, min(v - 8, h - 5))), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2, cv2.LINE_AA)
            has_lock = self.fixed.data.get('corners') is not None
            try:
                with self.task_lock.observation(received_monotonic) as epoch:
                    if epoch is not None:
                        live = self.fixed.observe(frame, points, raw_scores, received_monotonic=received_monotonic)
                        geometry_observed = True
                        live_error = None
                    else:
                        live = matrix(points, frame.shape)
                        live_error = 'Tác vụ vật lý đang chạy hoặc ảnh thuộc tác vụ trước.'
            except ValueError as exc:
                live = None
                live_error = str(exc)
            lock_ok = False
            h, w = frame.shape[:2]
            resolution_changed = has_lock and self.fixed.data.get('image_wh') != [w, h]
            if has_lock and (not resolution_changed):
                used_corners = np.asarray(self.fixed.data['corners'], dtype=float)
                draw_m = matrix(used_corners, frame.shape)
                try:
                    if not geometry_observed:
                        raise ValueError(live_error or 'Chỉ xem trước; chưa có ảnh xác minh mới.')
                    self.fixed.locked()
                    lock_ok = True
                    lock_note = 'LOCK OK / FIXED perspective'
                except ValueError as exc:
                    lock_note = 'LOCK WARNING / FIXED preview only: ' + (live_error or str(exc))
            else:
                if live is None:
                    raise ValueError(live_error or 'Invalid corner prediction')
                used_corners = points
                draw_m = live
                lock_note = f"PREVIEW ONLY / Do phan giai cu {self.fixed.data.get('image_wh')} -> moi {[w, h]}; mo start_calibration.bat de khoa lai" if resolution_changed else 'PREVIEW ONLY / Chua khoa 4 goc; mo start_calibration.bat'
            rectified_preview, _, _ = extract_chessboard(frame, used_corners)
            overlay = frame.copy()
            grid_color = (40, 230, 90) if lock_ok else (255, 175, 40)
            for cell, uv in zip(CELLS, grid_pixels(draw_m)):
                u, v = map(int, np.round(uv))
                cv2.circle(overlay, (u, v), 3, grid_color, -1)
                cv2.putText(overlay, cell, (u + 4, v - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.35, grid_color, 1, cv2.LINE_AA)
            for cell, uv in zip(CORNERS, used_corners):
                u, v = map(int, uv)
                cv2.circle(overlay, (u, v), 6, grid_color, 2)
                cv2.putText(overlay, cell, (u + 6, v + 14), cv2.FONT_HERSHEY_SIMPLEX, 0.5, grid_color, 2)
            if has_lock and (not resolution_changed) and (points.shape == (4, 2)):
                for uv in points:
                    if np.isfinite(uv).all() and 0 <= uv[0] < frame.shape[1] and (0 <= uv[1] < frame.shape[0]):
                        cv2.drawMarker(overlay, tuple(np.round(uv).astype(int)), (255, 65, 65), cv2.MARKER_CROSS, 9, 1)
            highlight_a0(overlay, used_corners)
            diagnostic_img = overlay
            rectified_img, labels_text, scores = self.detector.extract_chessboard_and_classifier_layout(frame, used_corners)
            labels, board = parse_detector_output(labels_text)
            frame_known_cells = sum((1 for row in board for cell in row if cell != 'UNKNOWN'))
            snapshot_eligible = self.commit_game_frame(board, received_ms, received_monotonic, lock_ok)
            table = [[LABEL_TO_CHINESE.get(ch, ch) for ch in row] for row in labels]
            elapsed = time.perf_counter() - started
            timing = f"{lock_note} | Nguon khoa: {(self.fixed.data.get('corner_source', 'cu') if has_lock and (not resolution_changed) else 'ONNX xem truoc')} | {w}x{h} px | {frame_known_cells}/90 | {elapsed:.2f}s | Game snapshot eligible: {snapshot_eligible}"
            html = board_html(labels)
            if not lock_ok:
                html = '<p style="color:#a65b00;font-weight:bold">Chỉ xem trước: chưa khóa góc hoặc kiểm tra góc hiện tại không đạt; không gửi game, không xuất tọa độ Base. Nếu đã khóa và ghép Base, vẫn có thể thử robot theo lưới đã lưu khi camera bị che.</p>' + html
            timing += ' | ' + diagnostic_scores + ' | ' + 'Fixed geometry after lock'
            self._report = {'state': 'recognized', 'known_cells': frame_known_cells, 'lock_ok': bool(lock_ok), 'snapshot_eligible': bool(snapshot_eligible), 'note': lock_note, 'elapsed_s': round(elapsed, 2)}
            return (overlay, rectified_img, table, html, timing, self.publisher.status_text())
        except Exception as exc:
            with self.task_lock.observation(received_monotonic) as epoch:
                if epoch is not None:
                    if not geometry_observed:
                        self.fixed.invalidate()
                    self.reset_game_vision()
            message = f'{type(exc).__name__}: {exc}'
            if diagnostic_scores:
                message += ' | ' + diagnostic_scores
            self._report = {'state': 'error', 'note': message, 'lock_ok': False, 'snapshot_eligible': False}
            return (diagnostic_img, rectified_preview, [], '<p>Không có kết quả hợp lệ. Không dùng điểm dự đoán bị từ chối để hiệu chuẩn.</p>', message, self.publisher.status_text())

    def manual_cycle_snapshot(self, src, dst, *, after=None):
        """Revalidate latest raw acquisition under task + vision locks; no game publish."""
        with self.task_lock, self.vision_lock:
            self._ensure_detector()
            deadline = time.monotonic() + 5.0
            while True:
                item = self.vision_service.fresh()
                if after is None or item.received_monotonic > after:
                    break
                if time.monotonic() >= deadline:
                    raise RuntimeError('Không có ảnh camera mới sau khi robot về Home.')
                time.sleep(0.05)
            frame = item.frame
            if self.intrinsics is not None:
                h, w = frame.shape[:2]
                if self.intrinsics['image_wh'] != [w, h]:
                    raise ValueError('Intrinsics resolution mismatch')
                frame = cv2.undistort(frame, np.asarray(self.intrinsics['camera_matrix'], float), np.asarray(self.intrinsics['dist_coeffs'], float))
            corners, scores = self.detector.pred_keypoints(cv2.cvtColor(frame, cv2.COLOR_RGB2BGR))
            self.fixed.observe(frame, corners, scores, received_monotonic=item.received_monotonic)
            self.fixed.locked()
            result = self._read_piece_occupancy(src, dst)
            if not self.vision_service.valid(item):
                raise ValueError('Camera observation expired or disconnected')
            return result


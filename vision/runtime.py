"""Live ONNX recognition and optional physical registration. No UI or network."""
from dataclasses import dataclass
import threading
import time
import cv2
import numpy as np
from camera.fixed_camera import CORNERS, matrix, corner_alignment
from vision.worker import YoloRuntime

@dataclass(frozen=True)
class BoardObservation:
    sequence: int
    generation: int
    received_monotonic: float
    received_ms: int
    rgb: object
    rectified: object
    labels: list
    board: list
    corners: list
    scores: list
    registered_board: object
    report: dict

LABEL_TO_CODE = {
    "K": "r_k", "A": "r_a", "B": "r_b", "N": "r_n",
    "R": "r_r", "C": "r_c", "P": "r_p",
    "k": "b_k", "a": "b_a", "b": "b_b", "n": "b_n",
    "r": "b_r", "c": "b_c", "p": "b_p", ".": None,
}
def parse_detector_output(labels_text: str):
    lines = ["".join(line.split()) for line in labels_text.strip().splitlines() if line.strip()]
    labels = [list(line) for line in lines]
    if len(labels) != 10 or any(len(row) != 9 for row in labels):
        raise ValueError("Kết quả không phải ma trận 10x9; độ dài từng hàng: " + str([len(row) for row in labels]))
    unknown = sorted({char for row in labels for char in row if char not in LABEL_TO_CODE and char != "x"})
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


class OnnxRecognizer:
    """Pure image-to-board service; no saved geometry, task state, network or UI."""
    def __init__(self, root, intrinsics):
        self.root, self.intrinsics = root, intrinsics
        self._model_lock = threading.RLock()
        self.detector = None

    def _ensure_detector(self):
        if self.detector is None:
            from vision.recognition.chessboard_detector import ChessboardDetector
            self.detector = ChessboardDetector(pose_model_path=str(self.root/'onnx/pose/4_v6-0301.onnx'),
                full_classifier_model_path=str(self.root/'onnx/layout_recognition/nano_v3-0319.onnx'))

    def preprocess(self, frame):
        if self.intrinsics is not None:
            h,w = frame.shape[:2]
            if self.intrinsics['image_wh'] != [w,h]:
                raise ValueError('Intrinsics resolution mismatch')
            return cv2.undistort(frame,np.asarray(self.intrinsics['camera_matrix'],float),np.asarray(self.intrinsics['dist_coeffs'],float))
        return frame

    def keypoints(self, rgb):
        with self._model_lock:
            self._ensure_detector()
            return self.detector.pred_keypoints(cv2.cvtColor(rgb,cv2.COLOR_RGB2BGR))

    def classify(self, rgb, corners):
        with self._model_lock:
            self._ensure_detector()
            rectified,text,_ = self.detector.extract_chessboard_and_classifier_layout(rgb,corners)
            labels,board = parse_detector_output(text)
            return rectified,labels,board

    def recognize(self, frame):
        frame = self.preprocess(frame)
        with self._model_lock:
            points,scores = self.keypoints(frame)
            points = np.asarray(points,dtype=float)
            scores = np.asarray(scores,dtype=float).reshape(-1)
            matrix(points,frame.shape)  # current quadrilateral must be valid
            if scores.shape != (4,):
                raise ValueError('Expected four diagnostic scores')
            rectified,labels,board = self.classify(frame,points)
            return frame,rectified,labels,board,points,scores


class VisionRuntime:
    """Read latest camera result and optionally validate existing physical registration."""
    def __init__(self, root, config, raw, fixed, registration, intrinsics, task_lock, vision_lock):
        self.root,self.config = root,config
        self.vision_service,self.fixed,self.registration = raw,fixed,registration
        self.intrinsics,self.task_lock,self.vision_lock = intrinsics,task_lock,vision_lock
        self.onnx = OnnxRecognizer(root,intrinsics)
        self.yolo = YoloRuntime(root,config,intrinsics)
        self._generation = None

    def missing(self):
        if not self.vision_lock.acquire(blocking=False):
            return
        try:
            if self._generation is not None:
                self.fixed.raw = None
                self.fixed.invalidate()
                self._generation = None
        finally:
            self.vision_lock.release()

    def process(self, item):
        """Live recognition first, optional registration second; returns data, not commands."""
        if not self.vision_service.valid(item):
            return {'state':'waiting','note':'Ảnh đã cũ'},None
        started = time.perf_counter()
        try:
            frame,rectified,labels,board,points,scores = self.onnx.recognize(item.frame)
        except Exception as exc:
            if self.vision_lock.acquire(blocking=False):
                try:
                    with self.task_lock.observation(item.received_monotonic) as epoch:
                        if epoch is not None:
                            self.fixed.invalidate()
                finally:
                    self.vision_lock.release()
            return {'state':'error','note':f'{type(exc).__name__}: {exc}','lock_ok':False},None
        lock_ok = False
        lock_note = 'Hiệu chuẩn đang bận; nhận diện ảnh trực tiếp vẫn hoạt động.'
        saved_points,drift,registered_board = None,None,None
        comparison = None
        # Optional nonblocking geometry branch. No shared calibration lock during live inference.
        if self.vision_lock.acquire(blocking=False):
            try:
                if self._generation != item.generation:
                    self.fixed.raw = None
                    self.fixed.invalidate()
                    self._generation = item.generation
                saved = self.fixed.data.get('corners')
                try:
                    if saved is not None:
                        candidate = np.asarray(saved,dtype=float)
                        if candidate.shape == (4,2) and np.isfinite(candidate).all():
                            saved_points = candidate.tolist()
                            if self.fixed.data.get('image_wh') == [frame.shape[1],frame.shape[0]]:
                                matrix(candidate,frame.shape)
                                comparison = corner_alignment(points,candidate,self.fixed.drift_px)
                                drift = comparison['drift_px']
                except (ValueError,TypeError):
                    pass
                with self.vision_service.current(item) as current, self.task_lock.observation(item.received_monotonic) as epoch:
                    if current:
                        self.fixed.remember_raw(frame,received_monotonic=item.received_monotonic)
                    if current and epoch is not None:
                        try:
                            self.fixed.observe(frame,points,scores,received_monotonic=item.received_monotonic)
                            self.fixed.locked()
                            lock_ok = True
                            lock_note = 'LOCK OK / FIXED perspective'
                            if comparison and comparison['status'] == 'ORIENTATION_CORRECTED':
                                lock_note += ' / ORIENTATION_CORRECTED (180°)'
                        except Exception as exc:
                            lock_note = str(exc)
                    else:
                        lock_note = 'Tác vụ vật lý đang chạy hoặc ảnh thuộc phiên/tác vụ trước.'
                if lock_ok:
                    try:
                        # Preserve the fixed-perspective evidence contract, separate from live board.
                        registered_points = np.asarray(saved_points,dtype=float)
                        if np.array_equal(registered_points,points):
                            registered_board = board
                        else:
                            _,_,registered_board = self.onnx.classify(frame,registered_points)
                    except Exception as exc:
                        lock_note += '; classifier cố định: '+str(exc)
            finally:
                self.vision_lock.release()
        if comparison and comparison['order'] == 'rot180':
            raw_max = max(comparison['raw_drift_px'].values())
            lock_note += f" | raw max {raw_max:.1f}px / aligned {comparison['max_px']:.1f}px (diagnostic)"
        if not self.vision_service.valid(item):
            self.missing()
            return {'state':'waiting','note':'Kết quả quá hạn hoặc mất phiên camera'},None
        known = sum(c != 'UNKNOWN' for row in board for c in row)
        report = {'state':'recognized','known_cells':known,'lock_ok':lock_ok,'registered_result':registered_board is not None,
                  'note':lock_note,'corners':points.tolist(),'saved_corners':saved_points,'drift_px':drift,
                  'corner_alignment':comparison,'raw_drift_px':comparison['raw_drift_px'] if comparison else None,
                  'drift_limit_px':self.fixed.drift_px,'elapsed_s':round(time.perf_counter()-started,2)}
        return report, BoardObservation(item.sequence,item.generation,item.received_monotonic,item.received_ms,
                                        frame,rectified,labels,board,points.tolist(),scores.tolist(),registered_board,report)

    def _read_piece_occupancy(self, src, dst, *, frame_item, board):
        """Existing manual observation, using independent YOLO model; no motion permission."""
        with self.vision_lock:
            try:
                captured_monotonic,frame,_,_=self.fixed.require_fresh(); self.fixed.locked()
                detections=self.yolo.detect(cv2.cvtColor(frame,cv2.COLOR_RGB2BGR), captured_monotonic=captured_monotonic, source="task")
                self.fixed.require_fresh()
                raw=[{'class':d.class_name,'confidence':d.confidence,'pixel_uv':list(d.center_uv)} for d in detections]
                result={'motion_authorized':False,'raw_detections':raw,'snapshot_only':True,'captured_monotonic':captured_monotonic}
                try:
                    if not self.vision_service.generation_valid(frame_item.generation):
                        raise ValueError('Camera generation lost during YOLO inference')
                    result.update(self.registration.map_piece_centers(detections,src,dst,board=board,frame=frame,
                                         color_profile=frame_item.color_profile,generation=frame_item.generation))
                    if not self.vision_service.generation_valid(frame_item.generation):
                        raise ValueError('Camera generation lost during source localization')
                except Exception as e:
                    result['mapping_blocked']=str(e)
                return result
            except Exception as e:
                return {'error':str(e),'motion_authorized':False}

    def manual_cycle_snapshot(self, src, dst, *, after=None):
        """Revalidate latest raw acquisition under task + vision locks; no game publish."""
        with self.task_lock, self.vision_lock:
            snapshot_started = time.perf_counter()
            deadline = time.monotonic() + 5.0
            while True:
                item = self.vision_service.fresh()
                if after is None or item.received_monotonic > after:
                    break
                if time.monotonic() >= deadline:
                    raise RuntimeError('Không có ảnh camera mới sau khi robot về Home.')
                time.sleep(0.05)
            acquisition_done = time.perf_counter()
            frame = item.frame
            if self.intrinsics is not None:
                h, w = frame.shape[:2]
                if self.intrinsics['image_wh'] != [w, h]:
                    raise ValueError('Intrinsics resolution mismatch')
                frame = cv2.undistort(frame, np.asarray(self.intrinsics['camera_matrix'], float), np.asarray(self.intrinsics['dist_coeffs'], float))
            corners, scores = self.onnx.keypoints(frame)
            self.fixed.observe(frame, corners, scores, received_monotonic=item.received_monotonic)
            self.fixed.locked()
            # Classify the same frame using the saved board order (including 180° alignment).
            # YOLO provides positions; ONNX provides identities. No device command.
            _,_,board = self.onnx.classify(frame,np.asarray(self.fixed.data['corners'],dtype=float))
            onnx_done = time.perf_counter()
            result = self._read_piece_occupancy(src, dst, frame_item=item, board=board)
            yolo_done = time.perf_counter()
            result['vision_timing_s'] = {'wait_frame':round(acquisition_done-snapshot_started,3), 'onnx_and_preprocess':round(onnx_done-acquisition_done,3), 'yolo_and_mapping':round(yolo_done-onnx_done,3), 'total':round(yolo_done-snapshot_started,3)}
            print('VISION_TASK_SNAPSHOT',src,dst,result['vision_timing_s'],flush=True)
            result['board'] = board
            # if not self.vision_service.valid(item):
            #     raise ValueError('Camera observation expired or disconnected')
            return result


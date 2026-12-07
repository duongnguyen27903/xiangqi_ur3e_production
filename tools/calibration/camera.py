"""Explicit camera calibration and persisted measurements; not imported by runtime."""
import csv
import time
import hashlib
from collections import deque
from copy import deepcopy
from uuid import uuid4
import cv2
from pathlib import Path
import numpy as np
from camera.fixed_camera import FixedCamera, CELLS, FIT, CHECK, rc, matrix, transform, grid_pixels, geometry, assess, atomic_json, corner_alignment, CORNERS

class CalibrationCamera(FixedCamera):
    def attach_source(self, source, *, stable_count=3, jitter_px=25, review_seconds=120, camera_profile=None):
        if type(stable_count) is not int or stable_count < 2:
            raise ValueError('lock_stable_frames must be an integer >= 2')
        if not np.isfinite(jitter_px) or not 0 < jitter_px <= self.drift_px:
            raise ValueError('lock_jitter_px must be positive and <= max_corner_drift_px')
        if not np.isfinite(review_seconds) or review_seconds <= 0:
            raise ValueError('Invalid lock review timeout')
        self.source = source
        self.source_item = None
        self._lock_samples = deque(maxlen=stable_count)
        self._lock_jitter_px = float(jitter_px)
        self._review_seconds = float(review_seconds)
        self._camera_profile = deepcopy(camera_profile)
        self._pending_lock = None

    def invalidate(self):
        super().invalidate()
        self.source_item = None
        if hasattr(self, '_lock_samples'):
            self._lock_samples.clear()
        self._pending_lock = None

    def _check_source(self):
        source = getattr(self,'source',None)
        if source is not None:
            item = getattr(self,'source_item',None)
            if item is None or not source.valid(item):
                raise ValueError('No fresh calibration observation from current D435i session')

    def require_fresh(self):
        self._check_source()
        return super().require_fresh()

    def raw_frame(self):
        self._check_source()
        return super().raw_frame()

    def record_native_sample(self, item, frame, corners, scores):
        """Called under calibration data lock; raw acquisition is not owned here."""
        if not self.source.valid(item):
            raise ValueError('Mất phiên camera hoặc ảnh đã cũ')
        previous = self.source_item
        if previous is not None and previous.generation != item.generation:
            self.invalidate()
            previous = None
        if previous is not None and item.sequence <= previous.sequence:
            raise ValueError('Calibration requires distinct new camera frames')
        self.remember_raw(frame, received_monotonic=item.received_monotonic)
        self.observe(frame, corners, scores, received_monotonic=item.received_monotonic)
        self.source_item = item
        self._lock_samples.append((item.sequence, item.generation, item.received_monotonic,
                                   frame.shape[:2], np.asarray(corners,float).copy()))

    def _stable_against(self, reference):
        _, frame, _, _ = self.require_fresh()
        item = self.source_item
        rows = list(self._lock_samples)
        if len(rows) != self._lock_samples.maxlen:
            raise ValueError(f'Chưa đủ {self._lock_samples.maxlen} khung hình độc lập để khóa')
        if len({row[0] for row in rows}) != len(rows) or rows[-1][0] != item.sequence:
            raise ValueError('Mẫu hiệu chuẩn không đồng bộ')
        now = time.monotonic()
        maxima = []
        for _, generation, stamp, shape, corners in rows:
            if generation != item.generation or shape != frame.shape[:2] or not 0 <= now-stamp <= 5.0:
                raise ValueError('Mẫu ổn định khác phiên, kích thước hoặc quá hạn')
            comparison = corner_alignment(corners, reference, self._lock_jitter_px)
            if not comparison['accepted']:
                raise ValueError(f"Góc chưa ổn định: lệch {comparison['max_px']:.1f}px, ngưỡng {self._lock_jitter_px:g}px")
            maxima.append(comparison['max_px'])
        return max(maxima)

    def prepare_lock(self, orientation, intrinsics):
        """Stage one exact RGB image and chosen physical labeling; no disk writes."""
        self._pending_lock = None
        if getattr(self,'source',None) is None:
            raise ValueError('Lock requires the native camera source')
        stamp, frame, raw, scores = self.require_fresh()
        if orientation not in ('onnx','rot180'):
            raise ValueError('Chọn hướng nhãn trên ảnh; phải đối chiếu A0 vật lý')
        order = [0,1,2,3] if orientation == 'onnx' else [3,2,1,0]
        points = np.asarray(raw,float)[order].copy()
        matrix(points, frame.shape)
        jitter = self._stable_against(points)
        item = self.source_item
        token = uuid4().hex
        old = self.data.get('corners')
        comparison = None
        if old is not None and self.data.get('image_wh') == [frame.shape[1],frame.shape[0]]:
            try:
                matrix(old, frame.shape)
                comparison = dict(zip(CORNERS, np.linalg.norm(points-np.asarray(old,float),axis=1).tolist()))
            except (TypeError, ValueError):
                pass
        self._pending_lock = {'token':token,'frame':frame.copy(),'corners':points,'raw_corners':np.asarray(raw,float).copy(),
                              'scores':np.asarray(scores,float)[order].copy(), 'orientation':orientation,
                              'intrinsics':deepcopy(intrinsics),'generation':item.generation,'sequence':item.sequence,
                              'captured_ms':item.received_ms,'capture_stamp':stamp,'prepared':time.monotonic(),
                              'jitter_px':jitter,'previous_label_delta_px':comparison}
        return token, frame.copy(), points.copy(), {'sequence':item.sequence,'generation':item.generation,
                 'captured_ms':item.received_ms,'orientation':orientation,'jitter_px':jitter,
                 'previous_label_delta_px':comparison, 'corners':dict(zip(CORNERS,points.tolist()))}

    def save(self): atomic_json(self.path,self.data)

    def freeze(self, confirmed, token):
        """Commit only the staged/visually reviewed sample, not the worker's latest."""
        pending = getattr(self,'_pending_lock',None)
        if not confirmed or pending is None or not isinstance(token,str) or token != pending['token']:
            raise ValueError('Chụp mẫu, kiểm tra đúng A0 vật lý và xác nhận mẫu đó trước khi khóa')
        if not 0 <= time.monotonic()-pending['prepared'] <= self._review_seconds:
            self._pending_lock = None
            raise ValueError('Mẫu xác nhận đã hết hạn; chụp mẫu mới')
        self.require_fresh()
        if self.source_item.generation != pending['generation']:
            self._pending_lock = None
            raise ValueError('Phiên D435i đã đổi; chụp mẫu mới')
        if self.latest[1].shape != pending['frame'].shape:
            raise ValueError('Kích thước ảnh đã đổi; chụp mẫu mới')
        self._stable_against(pending['corners'])
        # Persist lossless exact reviewed (preprocessed) RGB image as evidence.
        ok, encoded = cv2.imencode('.png',cv2.cvtColor(pending['frame'],cv2.COLOR_RGB2BGR))
        if not ok:
            raise ValueError('Không mã hóa được ảnh xác nhận')
        content = encoded.tobytes()
        rel = Path('lock_evidence') / (token+'.png')
        path = self.path.parent / rel
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('xb') as f:
            f.write(content)
        try:
            # Check again after encoding/IO. Never hold the raw acquisition lock for disk IO.
            self.require_fresh()
            if self.source_item.generation != pending['generation']:
                raise ValueError('Phiên D435i đã đổi trước khi lưu')
            self._stable_against(pending['corners'])
            evidence = {'token':token,'image':rel.as_posix(),'sha256':hashlib.sha256(content).hexdigest(),
                        'sequence':pending['sequence'],'generation':pending['generation'],
                        'captured_ms':pending['captured_ms'],'orientation':pending['orientation'],
                        'raw_corners':pending['raw_corners'].tolist(),
                        'review_jitter_px':pending['jitter_px'],'image_kind':'preprocessed_rgb_png',
                        'configured_camera_profile':deepcopy(self._camera_profile),
                        'previous_label_delta_px':pending['previous_label_delta_px']}
            self.save_corners(pending['frame'],pending['corners'],'onnx',
                              intrinsics=pending['intrinsics'],evidence=evidence)
        except Exception:
            path.unlink(missing_ok=True)
            raise
        self._pending_lock = None
        return evidence

    def save_corners(self, frame, corners, source, *, intrinsics=None, evidence=None):
        if source != 'onnx' or evidence is None:
            raise ValueError('Only an explicitly reviewed ONNX sample can be saved')
        med=np.asarray(corners,float)
        h,w=frame.shape[:2]; matrix(med,(h,w))
        updated=deepcopy(self.data)
        updated.update(corners=med.tolist(),image_wh=[w,h],corner_source=source,samples={},
                       board_pixel_checks={},camera_profile_confirmed=True,tcp_datum_confirmed=False,
                       intrinsics=deepcopy(intrinsics),lock_evidence=deepcopy(evidence))
        if self.data.get('corners') is not None:
            atomic_json(self.path.with_name('board_session_backup.json'),self.data)
        atomic_json(self.path,updated)
        self.data=updated

    def record_pose(self,cell,pose,confirmed):
        self.saved_lock()
        if not confirmed: raise ValueError('Confirm same active TCP, fixed orientation and verified board-contact datum')
        if cell not in FIT+CHECK: raise ValueError('Select calibration or validation cell')
        p=np.asarray(pose,float)
        if p.shape!=(6,) or not np.isfinite(p).all(): raise ValueError('Need 6 finite pose values in m/rad')
        self.data['samples'][cell]=p.tolist(); self.data['tcp_datum_confirmed']=True
        if cell in FIT:
            for c in CHECK: self.data['samples'].pop(c,None)
        self.save()

    def record_board_pixel(self,cell,uv,confirmed):
        self.locked()
        if not confirmed or cell not in ('E4','B7','I1'): raise ValueError('Confirm actual board intersection pixel; use E4/B7/I1')
        u,v=map(float,uv); w,h=self.data['image_wh']
        if not (0<=u<w and 0<=v<h): raise ValueError('Pixel outside frame')
        self.data['board_pixel_checks'][cell]=[u,v]; self.save()

    def board_pixel_report(self):
        m=self.locked(); g=geometry(self.data['samples']); errs={}
        for c,uv in self.data['board_pixel_checks'].items():
            col,row=transform(m,[uv])[0]; r,k=rc(c)
            e=(col-k)*np.asarray(g.col_step)+(row-r)*np.asarray(g.row_step)
            errs[c]=float(np.linalg.norm(e)*1000)
        return {'errors_mm':errs,'pass':all(c in errs for c in ('E4','B7','I1')) and max(errs.values(),default=999)<=3}

    def report(self):
        result={'mode':'READ_ONLY','motion_authorized':False,'locked':False,'samples':self.data['samples'],'camera_wh':self.data['image_wh']}
        result['saved_lock']=False
        result['corners']=self.data.get('corners')
        result['lock_evidence']=self.data.get('lock_evidence')
        try: self.saved_lock(); result['saved_lock']=True
        except ValueError as e: result['saved_lock_error']=str(e)
        result['pose_capture_available']=result['saved_lock']
        try: self.locked(); result['locked']=True
        except ValueError as e: result['lock_error']=str(e)
        try: result['board_validation']=assess(self.data['samples'])
        except (KeyError,ValueError) as e: result['board_validation']={'pass':False,'error':str(e)}
        try: result['board_pixel_validation']=self.board_pixel_report()
        except (KeyError,ValueError) as e: result['board_pixel_validation']={'pass':False,'error':str(e)}
        return result

    def cell_table(self):
        m=self.locked(); pixels=grid_pixels(m); samples=self.data['samples']; g=geometry(samples) if all(c in samples for c in FIT) else None
        return [{'cell':c,'row':rc(c)[0],'col':rc(c)[1],'pixel_uv':uv.tolist(),'board_reference_tcp_pose_m_rad':g.cell_pose(*rc(c)) if g else None} for c,uv in zip(CELLS,pixels)]

    def export(self, directory):
        rows=self.cell_table(); report=self.report(); directory=Path(directory); directory.mkdir(parents=True,exist_ok=True)
        payload={'version':1,'units':'m/rad, px','created_unix':time.time(),'motion_authorized':False,'coordinate_validation_pass':report['locked'] and report['board_validation']['pass'] and report['board_pixel_validation']['pass'],'report':report,'calibration':self.data,'cells':rows}
        out=directory/'board_coordinates.json'; atomic_json(out,payload)
        csv_path=directory/'board_coordinates.csv'
        with csv_path.open('w',newline='',encoding='utf-8') as f:
            w=csv.writer(f); w.writerow(['cell','row','col','u_px','v_px','x_m','y_m','z_m','rx_rad','ry_rad','rz_rad'])
            for x in rows: w.writerow([x['cell'],x['row'],x['col'],*x['pixel_uv'],*(x['board_reference_tcp_pose_m_rad'] or ['']*6)])
        return str(out),str(csv_path)

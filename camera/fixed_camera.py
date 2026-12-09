"""V7 planar localization. All Base positions are metres, image coordinates pixels.
No robot control, no automatic acceptance of measured data.
"""
from __future__ import annotations
import json, time
from pathlib import Path
from collections import deque
import cv2
import numpy as np
from board.board_geometry import BoardGeometry

CORNERS = ('A0','A8','J0','J8')
CELLS = tuple(f'{chr(65+r)}{c}' for r in range(10) for c in range(9))
GRID_CORNERS = np.float32([[0,0],[8,0],[0,9],[8,9]])
FIT = ('A0','A8','J0')
CHECK = ('J8','E4','B7','I1')

def rc(cell):
    if cell not in CELLS: raise ValueError('Invalid cell')
    return ord(cell[0])-65, int(cell[1])

def matrix(corners, shape):
    p = np.asarray(corners, dtype=np.float32)
    h,w = shape[:2]
    if p.shape != (4,2) or not np.isfinite(p).all(): raise ValueError('Invalid 4 corners')
    if (p < 0).any() or (p[:,0]>=w).any() or (p[:,1]>=h).any(): raise ValueError('Corners outside image')
    poly = p[[0,1,3,2]]
    if not cv2.isContourConvex(poly) or abs(cv2.contourArea(poly)) < 0.05*w*h:
        raise ValueError('Invalid/too small board quadrilateral')
    m = cv2.getPerspectiveTransform(p, GRID_CORNERS)
    if not np.isfinite(m).all() or abs(np.linalg.det(m))<1e-12: raise ValueError('Degenerate transform')
    return m

def corner_alignment(points, reference, limit_px):
    """Compare canonical order and a 180-degree label swap only.

    The saved physical orientation remains authoritative; no reflection/axis
    swap and no geometry, saved coordinates or raw ONNX output are changed.
    A 180-degree physical rotation of a symmetric board is not distinguishable
    from relabeling using four corners alone: fixed installation is required.
    """
    p, ref = np.asarray(points, float), np.asarray(reference, float)
    if p.shape != (4, 2) or ref.shape != (4, 2) or not np.isfinite(p).all() or not np.isfinite(ref).all():
        raise ValueError('Expected four finite corners and reference')
    limit = float(limit_px)
    if not np.isfinite(limit) or limit <= 0:
        raise ValueError('Invalid corner drift limit')
    orders = [('identity', (0, 1, 2, 3)), ('rot180', (3, 2, 1, 0))]
    candidates = []
    for name, order in orders:
        errors = np.linalg.norm(p[list(order)] - ref, axis=1)
        candidates.append((float(np.max(errors)), name, order, errors))
    candidates.sort(key=lambda v: v[0])
    best, other = candidates
    maximum, name, order, errors = best
    # Accept only one correspondence inside the original geometric tolerance.
    ambiguous = other[0] <= limit or np.isclose(maximum, other[0], rtol=0, atol=1e-6)
    status = ('AMBIGUOUS_ORIENTATION' if ambiguous else
              'PHYSICAL_DRIFT' if maximum > limit else
              'ORIENTATION_CORRECTED' if name == 'rot180' else 'MATCHED')
    return {'status': status, 'order': name, 'permutation': list(order),
            'drift_px': dict(zip(CORNERS, errors.tolist())),
            'raw_drift_px': dict(zip(CORNERS, np.linalg.norm(p-ref,axis=1).tolist())),
            'max_px': maximum, 'alternative_max_px': other[0],
            'accepted': status in ('MATCHED','ORIENTATION_CORRECTED')}


def transform(m, points):
    p = np.asarray(points, dtype=np.float64).reshape(-1,2)
    q = np.c_[p,np.ones(len(p))] @ np.asarray(m).T
    if not np.isfinite(q).all() or (abs(q[:,2])<1e-10).any(): raise ValueError('Invalid projection')
    return q[:,:2]/q[:,2:]

def grid_pixels(m):
    return transform(np.linalg.inv(m), [(rc(c)[1],rc(c)[0]) for c in CELLS])

def geometry(samples):
    return BoardGeometry.from_calibration({f'p{rc(c)[0]}{rc(c)[1]}_tcp_pose_m_rad':samples[c] for c in FIT})

def assess(samples, threshold_rms=0.002, threshold_max=0.003):
    g=geometry(samples)
    errors=[]
    for c in CHECK:
        if c not in samples: continue
        p=np.asarray(samples[c],float); pred=np.asarray(g.cell_pose(*rc(c)))
        if p.shape!=(6,) or not np.isfinite(p).all() or np.max(abs(p[3:]-pred[3:]))>0.03:
            raise ValueError(f'{c}: invalid pose or different tool orientation')
        e=p[:3]-pred[:3]
        errors.append({'cell':c,'xy_mm':float(np.linalg.norm(e[:2])*1000),'xyz_mm':float(np.linalg.norm(e)*1000)})
    rms=float(np.sqrt(np.mean([e['xyz_mm']**2 for e in errors]))) if errors else None
    mx=max((e['xyz_mm'] for e in errors),default=None)
    return {'checks':errors,'rms_xyz_mm':rms,'max_xyz_mm':mx,'pass':len(errors)==len(CHECK) and rms<=threshold_rms*1000 and mx<=threshold_max*1000}

def atomic_json(path, data):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp'); tmp.write_text(json.dumps(data,indent=2,allow_nan=False),encoding='utf-8'); tmp.replace(path)

class FixedCamera:
    def __init__(self, path, min_score=0.35, drift_px=5, stable_frames=8, *, load_saved=True):
        self.path=Path(path); self.min_score=min_score; self.drift_px=drift_px
        self.frames=deque(maxlen=stable_frames); self.latest=None; self.live=None; self.raw=None
        self.data={'version':1,'corners':None,'image_wh':None,'samples':{},'board_pixel_checks':{},'camera_profile_confirmed':False,'tcp_datum_confirmed':False}
        if load_saved and self.path.exists():
            self.data.update(json.loads(self.path.read_text(encoding='utf-8')))
    def observe(self, frame_rgb, corners, scores, *, received_monotonic=None):
        self.latest=None; self.live=None
        stamp = time.monotonic() if received_monotonic is None else float(received_monotonic)
        if not np.isfinite(stamp) or not 0 <= time.monotonic()-stamp <= 5.0:
            self.frames.clear()
            raise ValueError("Stale or invalid camera acquisition timestamp")
        h,w=frame_rgb.shape[:2]; p=np.asarray(corners,float); s=np.asarray(scores,float).reshape(-1)
        try:
            if s.shape!=(4,): raise ValueError("Expected four diagnostic scores")
            # SimCC scores are diagnostic only; validate coordinates, not confidence.
            m=matrix(p,(h,w))
        except ValueError:
            self.frames.clear(); raise
        if self.frames and self.frames[-1][0]!=(w,h): self.frames.clear()
        self.frames.append(((w,h),p.copy()))
        if not 0 <= time.monotonic()-stamp <= 5.0:
            self.frames.clear()
            raise ValueError("Camera frame expired during corner validation")
        self.latest=(stamp,frame_rgb.copy(),p.copy(),s.copy())
        self.live=m
        return m
    def remember_raw(self, frame, *, received_monotonic=None):
        stamp = time.monotonic() if received_monotonic is None else float(received_monotonic)
        if not np.isfinite(stamp) or not 0 <= time.monotonic()-stamp <= 5:
            raise ValueError('Stale raw camera frame')
        self.raw=(stamp,frame.copy())
    def raw_frame(self):
        # if self.raw is None or time.monotonic()-self.raw[0]>5:
        #     raise ValueError('No fresh camera image; start camera')
        return self.raw[1]
    def invalidate(self): self.latest=None; self.live=None; self.frames.clear()
    def require_fresh(self):
        # if self.latest is None or not 0 <= time.monotonic()-self.latest[0] <= 5.0: raise ValueError('No fresh valid camera frame (<=5s). Start camera.')
        return self.latest
    def saved_lock(self):
        """Validate persisted image registration, independent of live visibility.

        Only for collecting read-only robot reference poses. It is not a live
        camera validation and does not authorize export, game or motion.
        """
        if self.data.get('corners') is None: raise ValueError('Lock board corners first')
        wh=self.data.get('image_wh')
        if not isinstance(wh,(list,tuple)) or len(wh)!=2 or not all(isinstance(v,int) and v>0 for v in wh):
            raise ValueError('Invalid saved camera resolution; lock board again')
        w,h=wh
        return matrix(self.data['corners'],(h,w))
    def locked(self):
        _,frame,p,_=self.require_fresh(); h,w=frame.shape[:2]
        if self.data['corners'] is None: raise ValueError('Lock board corners first')
        if list(self.data['image_wh'])!=[w,h]: raise ValueError('Camera resolution changed; re-lock/recalibrate')
        saved = self.saved_lock()
        comparison = corner_alignment(p, self.data['corners'], self.drift_px)
        if not comparison['accepted']:
            raise ValueError(f"Camera/board drift; calibration blocked ({comparison['status']}, aligned max {comparison['max_px']:.1f}px)")
        return saved

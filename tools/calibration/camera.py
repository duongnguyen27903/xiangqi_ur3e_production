"""Explicit camera calibration and persisted measurements; not imported by runtime."""
import csv
import time
from pathlib import Path
import numpy as np
from camera.fixed_camera import FixedCamera, CELLS, FIT, CHECK, rc, matrix, transform, grid_pixels, geometry, assess, atomic_json

class CalibrationCamera(FixedCamera):
    def attach_source(self, source):
        self.source = source
        self.source_item = None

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

    def save(self): atomic_json(self.path,self.data)

    def freeze(self, confirmed):
        self.require_fresh()
        if not confirmed: raise ValueError('Confirm camera/board rigid and corner labels correct first')
        # Freeze the latest valid frame immediately, regardless of score/history.
        _, frame, med, _ = self.require_fresh()
        self.save_corners(frame, med, 'onnx')

    def save_corners(self, frame, corners, source):
        if source != "onnx": raise ValueError("Only ONNX corner locking is supported")
        med=np.asarray(corners,float)
        h,w = frame.shape[:2]; wh=(w,h); matrix(med,(h,w))
        if self.data.get("corners") is not None:
            atomic_json(self.path.with_name("board_session_backup.json"), self.data)
        # A new lock invalidates the old physical registration.
        self.data.update(corners=med.tolist(),image_wh=list(wh),corner_source=source,samples={},board_pixel_checks={},camera_profile_confirmed=True,tcp_datum_confirmed=False)
        self.save()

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

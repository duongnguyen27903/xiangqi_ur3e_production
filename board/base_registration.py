"""Persistent, read-only registration of saved ONNX pixels to measured TCP references."""
from calibration_data.identity import digest as fingerprint, registration_scopes
import numpy as np
import cv2
from system.project_config import board_settings
from calibration_data.store import read_mapping, historical_registration
from pathlib import Path
from camera.fixed_camera import CELLS, CORNERS, transform, matrix
from board.project_datum import project_datum


class BaseRegistration:
    def __init__(self, root, fixed, profile_id):
        self.fixed = fixed
        self.profile_id = profile_id
        self.root = Path(root)
        self.dataset_path = self.root / 'config/pendant_corners_20261203.json'
        self.directory = self.root / 'calibration_v7/base_registration'
        self.binding = self.directory / 'binding.json'
        self.json_path = self.directory / 'board_reference_90.json'
        self.csv_path = self.directory / 'board_reference_90.csv'

    def identity(self):
        self.fixed.saved_lock()
        d = self.fixed.data
        if d.get('corner_source') != 'onnx':
            raise ValueError('Cần khóa 4 góc bằng ONNX; không dùng khóa thủ công/cũ không rõ nguồn.')
        if d.get('profile_id') != self.profile_id:
            raise ValueError('Cấu hình ảnh thay đổi; cần khóa lại bằng ONNX.')
        return {k:d.get(k) for k in ('corners','image_wh','corner_source','profile_id','lock_id')}

    def dataset(self):
        return read_mapping(self.dataset_path)

    def board_settings(self):
        return board_settings(self.root)






    def historical_pair(self, target_id, reg, binding):
        """Read the original stored pair, never reconstruct or write in runtime."""
        return historical_registration(self.json_path, self.binding, target_id)

    def camera_status(self):
        """Separate registered camera diagnostics; never open a robot driver."""
        result = {'live_camera_check': None, 'mapping_mode': None,
                  'top_check_complete': None, 'top_check_errors_mm': None, 'reasons': []}
        try:
            reg = self.load()
            result['live_camera_check'] = bool(reg.get('live_camera_check'))
            # if not result['live_camera_check']:
            #     result['reasons'].append('Camera lock chưa được xác nhận trực tiếp.')
            #     result['live_camera_warning'] = reg.get('live_camera_warning')
        except Exception as exc:
            result['reasons'].append('Camera registration: '+str(exc))
        try:
            top = self.piece_preview([], 'A0', 'A1')
            for key in ('mapping_mode', 'top_check_complete', 'top_check_errors_mm'):
                result[key] = top.get(key)
            
        except Exception as exc:
            result['reasons'].append('Camera piece-top mapping: '+str(exc))
        return result

    def load(self):
        """Read the explicitly exported 90-cell reference; never rebuild or write it."""
        identity = self.identity()
        if not self.binding.is_file():
            raise ValueError('Thiếu binding hiệu chuẩn. Chạy công cụ hiệu chuẩn riêng.')
        binding = read_mapping(self.binding)
        if binding.get('image_lock') != identity or binding.get('dataset_sha256') != fingerprint(self.dataset()):
            raise ValueError('Khóa ảnh hoặc dữ liệu pose đã đổi: cần xác nhận lại gốc Base.')
        if not self.json_path.is_file():
            raise ValueError('Thiếu bảng chuẩn 90 ô. Chạy tools.calibration.board_reference --export --runtime-stopped khi dừng runtime.')
        result = read_mapping(self.json_path)
        settings = self.board_settings()
        if any(result.get(k) != v for k, v in settings.items()):
            raise ValueError('Cấu hình bàn đã đổi: cần xuất lại bảng chuẩn.')
        if (result.get('mode') != 'READ_ONLY_REFERENCE' or
                any(result.get(k) is not False for k in ('datum_verified', 'coordinate_validation_pass', 'motion_authorized'))):
            raise ValueError('Bảng chuẩn không đúng chế độ tham chiếu.')
        if result.get('project_datum') != project_datum():
            raise ValueError('Datum đã đổi: cần xuất lại bảng chuẩn.')
        scopes = registration_scopes(result, binding)
        if result.get('calibration_ids') != scopes:
            raise ValueError('Định danh bảng chuẩn không khớp.')
        h = np.asarray(result['pixel_to_grid_h'], dtype=float)
        if h.shape != (3, 3) or not np.isfinite(h).all() or not np.allclose(h, self.fixed.saved_lock(), rtol=0, atol=1e-9):
            raise ValueError('Ma trận ảnh không khớp khóa đã lưu.')
        for row in result['cells']:
            pose = np.asarray(row['reference_tcp_pose_m_rad'], dtype=float)
            xyz = np.asarray(row['reference_xyz_mm'], dtype=float)
            uv = np.asarray(row['pixel_uv'], dtype=float)
            project_xyz = np.asarray(row['project_reference_xyz_mm'], dtype=float)
            if (xyz.shape != (3,) or uv.shape != (2,) or project_xyz.shape != (3,) or
                    not np.isfinite(xyz).all() or not np.isfinite(uv).all() or not np.isfinite(project_xyz).all() or
                    not np.allclose(xyz, pose[:3]*1000, rtol=0, atol=1e-8) or
                    not np.allclose(project_xyz[:2], xyz[:2], rtol=0, atol=1e-8) or
                    row.get('motion_authorized') is not False):
                raise ValueError('Dòng tọa độ chuẩn không nhất quán: '+str(row.get('cell')))
        # Never trust the old export's transient camera visibility flag.
        result.pop('live_camera_warning', None)
        try:
            self.fixed.locked()
            result['live_camera_check'] = True
        except ValueError as exc:
            result.update(live_camera_check=False, live_camera_warning=str(exc))
        return result


    def cell(self, cell):
        if cell not in CELLS: raise ValueError('Invalid cell')
        result=self.load()
        return {**next(x for x in result['cells'] if x['cell']==cell),
                'registration_id':result['registration_id'], 'calibration_ids':result['calibration_ids'], 'live_camera_check':result['live_camera_check'],
                'coordinate_validation_pass':False,'motion_authorized':False}

    def move(self, src, dst):
        if src not in CELLS or dst not in CELLS or src==dst: raise ValueError('Invalid source/destination')
        result=self.load(); rows={x['cell']:x for x in result['cells']}
        return {'from':rows[src],'to':rows[dst],'registration_id':result['registration_id'],
                'calibration_ids':result['calibration_ids'],
                'live_camera_check':result['live_camera_check'],'coordinate_validation_pass':False,'motion_authorized':False,
                'note':'TCP reference only; not pick/place poses or a motion plan.'}

    def pixel_mapper(self, use_top=False):
        """Continuous pixel-to-Base reference mapping, never a motion command."""
        result=self.load()
        m=self.fixed.saved_lock()
        if use_top:
            w,h=self.fixed.data['image_wh']
            top=self.fixed.data.get('top_pixels',{})
            if not all(c in top for c in CORNERS):
                raise ValueError('Chưa đủ 4 pixel mặt trên quân cờ.')
            m=matrix([top[c] for c in CORNERS],(h,w))
        return result,m

    @staticmethod
    def project(result,m,uv):
        col,row=transform(m,[uv])[0]
        g=result['grid_to_base_mm']
        xyz=np.asarray(g['origin'])+col*np.asarray(g['col_step'])+row*np.asarray(g['row_step'])
        return float(col),float(row),xyz

    def height_mapper(self, result, intrinsics):
        # Input images are already undistorted by app.py. Use the same K and no distortion.
        K=np.asarray(intrinsics['camera_matrix'],float)
        if K.shape!=(3,3) or not np.isfinite(K).all() or intrinsics['image_wh']!=result['image_lock']['image_wh']:
            raise ValueError('Camera intrinsics do not match locked image')
        xyz=np.array([result['corrected_corners_xyz_mm'][c] for c in CORNERS],float)
        # Solve in Base XYZ using planar points; translate board Z to zero.
        obj=xyz.copy(); obj[:,2]=0
        pixels=np.asarray(result['image_lock']['corners'],float)
        ok,rvec,tvec=cv2.solvePnP(obj,pixels,K,None,flags=cv2.SOLVEPNP_ITERATIVE)
        if not ok: raise ValueError('Cannot estimate camera pose')
        R=cv2.Rodrigues(rvec)[0]; camera=(-R.T@tvec).ravel()
        h=result['piece_height_mm']
        if camera[2]<=h or np.any((obj@R.T+tvec.ravel())[:,2]<=0): raise ValueError('Camera pose not above board')
        top=obj.copy();top[:,2]=h
        uv=cv2.projectPoints(top,rvec,tvec,K,None)[0].reshape(4,2)
        projected=cv2.projectPoints(obj,rvec,tvec,K,None)[0].reshape(4,2)
        rms=float(np.sqrt(np.mean(np.sum((projected-pixels)**2,axis=1))))
        if np.any((top@R.T+tvec.ravel())[:,2]<=0): raise ValueError('Invalid projected piece plane')
        w,hh=result['image_lock']['image_wh']
        return matrix(uv,(hh,w)),rms

    def piece_preview(self,detections,src,dst,intrinsics=None):
        if src not in CELLS or dst not in CELLS or src==dst:
            raise ValueError('Nguồn và đích phải là hai giao điểm khác nhau.')
        result,m=self.pixel_mapper()
        top_available=all(c in self.fixed.data.get('top_pixels',{}) for c in CORNERS)
        if top_available:
            result,m=self.pixel_mapper(True)
        mode='piece_top_plane' if top_available else 'board_plane_approximation'
        height_diagnostic=None
        if intrinsics is not None and not top_available:
            try:
                m,rms=self.height_mapper(result,intrinsics)
                mode='calibrated_piece_height'; height_diagnostic={'reprojection_rms_px':rms}
            except (ValueError,KeyError,cv2.error) as e:
                height_diagnostic={'error':str(e)}
        errors={}
        if top_available:
            for c,uv in self.fixed.data.get('top_checks',{}).items():
                if c not in ('E4','B7','I1'): continue
                _,_,xyz=self.project(result,m,uv)
                ref=next(x for x in result['cells'] if x['cell']==c)
                errors[c]=float(np.linalg.norm(xyz-np.asarray(ref['reference_xyz_mm'])))
        rows={x['cell']:x for x in result['cells']}
        candidates=[]; unassigned=[]
        for d in detections:
            col,row,xyz=self.project(result,m,d.center_uv)
            r,k=int(round(row)),int(round(col))
            item={'piece':d.piece_code,'class':d.class_name,'confidence':d.confidence,
                  'pixel_uv':list(d.center_uv),'grid_col_row':[col,row],
                  'reference_xyz_mm':xyz.tolist(),'nominal_piece_top_xyz_mm':[float(xyz[0]),float(xyz[1]),float(xyz[2]+result['piece_height_mm'])],'motion_authorized':False}
            if not (0<=r<10 and 0<=k<9) or np.hypot(row-r,col-k)>0.5:
                unassigned.append(item); continue
            cell=f'{chr(65+r)}{k}'; ref=rows[cell]
            delta=xyz-np.asarray(ref['reference_xyz_mm'])
            item.update(cell=cell,offset_xyz_mm=delta.tolist(),offset_xy_mm=float(np.linalg.norm(delta[:2])))
            candidates.append(item)
        counts={c:sum(x['cell']==c for x in candidates) for c in {x['cell'] for x in candidates}}
        for item in candidates: item['ambiguous']=counts[item['cell']]>1
        source=[x for x in candidates if x['cell']==src]
        return {'registration_id':result['registration_id'],'mapping_mode':mode,
                'calibration_ids':result['calibration_ids'],
                'project_datum':result['project_datum'],'contact_z_mm':result['contact_z_mm'],'piece_height_mm':result['piece_height_mm'],'height_diagnostic':height_diagnostic,'top_check_errors_mm':errors,'top_check_complete':all(c in errors for c in ('E4','B7','I1')),
                'candidates':candidates,'unassigned':unassigned,
                'source':source[0] if len(source)==1 else None,
                'source_status':'unique' if len(source)==1 else ('not_detected' if not source else 'ambiguous'),
                'destination':rows[dst],'destination_detected_pieces':[x for x in candidates if x['cell']==dst],
                'motion_authorized':False,'coordinate_validation_pass':False,
                'note':'XY preview only. Without calibrated intrinsics or previous top-plane samples, height is NOT compensated. Z is nominal contact datum, not grasp height.'}

    def game_move(self,state):
        # Only a completed simulated robot move. Never a command or physical task.
        if state.get('executionMode')!='simulation': raise ValueError('Chỉ xem nước đi chế độ mô phỏng.')
        move=next((x for x in reversed(state.get('moveHistory',[])) if x.get('by')=='ROBOT' and x.get('source')=='simulation'),None)
        if move is None: raise ValueError('Chưa có nước đi mô phỏng của robot.')
        def label(p):
            r,c=p['r'],p['c']
            if type(r) is not int or type(c) is not int or not (0<=r<10 and 0<=c<9): raise ValueError('Invalid game coordinates')
            return f'{chr(65+r)}{c}'
        result=self.move(label(move['from']),label(move['to']))
        result.update(game_revision=move.get('revision'),piece=move.get('piece'),captured=move.get('captured'),simulation=True)
        return result


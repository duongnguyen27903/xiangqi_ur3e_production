"""Persistent, read-only registration of saved ONNX pixels to measured TCP references."""
import csv
from calibration_identity import (digest as fingerprint, registration_id,
                                  registration_scopes)
import json
import numpy as np
import cv2
from project_config import board_settings
from calibration_store import read_mapping, write_mapping, archive_registration_pair, historical_registration
from pathlib import Path
from vision.fixed_camera import atomic_json, CELLS, CORNERS, transform, matrix, rc
from vision.contact_reference import fit_contact_reference, contact_z_mm
from vision.project_datum import project_datum
from vision.pendant_preview import candidate_table, attach_pixels, MAPPINGS, fit_rectangle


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

    def flat_table(self, data, a0):
        result=candidate_table(data,a0,'plane')
        result['original_3d_fit_rms_mm']=result['fit_rms_mm']
        result['original_3d_corrected_corners_xyz_mm']=result['corrected_corners_xyz_mm']
        p=np.array([data['poses'][result['mapping'][c]][:3] for c in CORNERS],float)
        settings=self.board_settings(); z=settings['contact_z_mm']
        flat=p.copy(); flat[:,2]=z
        corrected=fit_rectangle(flat)
        origin=corrected[0]; col=(corrected[1]-origin)/8; row=(corrected[2]-origin)/9
        err=np.linalg.norm(corrected[:,:2]-p[:,:2],axis=1)
        result.update(settings,geometry_version='rectangle_flat_contact_v2',z_mode='flat_contact',
            corrected_corners_xyz_mm=dict(zip(CORNERS,corrected.tolist())),
            corrected_physical_xyz_mm=dict(zip(MAPPINGS[a0],corrected.tolist())),
            corner_correction_mm=dict(zip(CORNERS,err.tolist())),fit_rms_mm=float(np.sqrt(np.mean(err**2))),
            fit_max_mm=float(max(err)),fit_error_axes='XY only',step_col_mm=float(np.linalg.norm(col)),
            step_row_mm=float(np.linalg.norm(row)),grid_to_base_mm={'origin':origin.tolist(),'col_step':col.tolist(),'row_step':row.tolist()},
            note='Flat nominal TCP contact reference, not validated grasp height.')
        for item in result['cells']:
            r,k=rc(item['cell']); xyz=origin+k*col+r*row
            item['reference_xyz_mm']=xyz.tolist();item['reference_tcp_pose_m_rad'][:3]=(xyz/1000).tolist()
        return result

    def bind(self, a0, confirmed, allow_saved_lock=False):
        if not confirmed or a0 not in MAPPINGS:
            raise ValueError('Xác nhận P nào tương ứng A0 và cả 4 nhãn; không cần click pixel.')
        if not allow_saved_lock:
            self.fixed.locked()  # ordinary manual registration needs a matching live image
        # A physically confirmed hover may obscure the board; retain the unchanged saved ONNX lock.
        identity = self.identity()
        data = self.dataset()
        candidate_table(data, a0)  # validate source before replacing binding
        self._archive_registration()
        write_mapping(self.binding, {'a0':a0, 'image_lock':identity, 'dataset_sha256':fingerprint(data), 'motion_authorized':False})
        return self.export()

    def _archive_registration(self):
        archive_registration_pair(self.json_path, self.binding)
        archive_registration_pair(self.json_path.with_name(self.json_path.name+'.backup'),
                                  self.binding.with_name(self.binding.name+'.backup'))

    def invalidate(self):
        self._archive_registration()
        for p in (self.binding,self.json_path,self.csv_path):
            if p.exists(): p.replace(p.with_name(p.name+'.backup'))

    def historical_pair(self, target_id, reg, binding):
        """Prefer original archives; otherwise reconstruct from an exact old camera lock.

        The fallback proves identity of the original binding inputs and reruns
        the current versioned geometry. It is not an original historical table,
        physical continuity proof, a calibration write or motion permission.
        """
        try:
            return historical_registration(self.json_path, self.binding, target_id)
        except (FileNotFoundError, ValueError) as original_error:
            if (not isinstance(target_id, str) or len(target_id) != 64
                    or any(c not in '0123456789abcdef' for c in target_id)):
                raise
            archive = self.binding.parent/'history'/('registration_'+target_id+'.json')
            if archive.exists():
                raise  # do not replace or silently bypass an invalid exact archive
            # This is the existing saved backup, not a guessed camera pose.
            backup_path = self.fixed.path.with_name(self.fixed.path.stem+'_backup.json')
            try:
                backup = read_mapping(backup_path)
                fields = ('corners', 'image_wh', 'corner_source', 'profile_id', 'lock_id')
                lock = {k: backup[k] for k in fields}
                if lock['corner_source'] != 'onnx' or any(
                        lock[k] != binding['image_lock'][k]
                        for k in ('image_wh', 'corner_source', 'profile_id')):
                    raise ValueError('Historical camera context differs')
                if not isinstance(lock['lock_id'], str) or not lock['lock_id']:
                    raise ValueError('Missing historical camera lock ID')
                current = registration_scopes(reg, binding)
                if reg.get('calibration_ids') != current:
                    raise ValueError('Current calibration scopes differ')
                old_binding = {**binding, 'image_lock': lock}
                settings = {k: reg[k] for k in ('contact_z_mm', 'piece_height_mm')}
                if registration_id(old_binding, reg['geometry_version'], settings) != target_id:
                    raise ValueError('Backup camera lock does not reproduce original registration ID')
                data = self.dataset()
                if fingerprint(data) != binding['dataset_sha256'] or self.board_settings() != settings:
                    raise ValueError('Dataset or settings changed during reconstruction')
                w, h = lock['image_wh']
                homography = matrix(lock['corners'], (h, w))
                old = attach_pixels(self.flat_table(data, binding['a0']), homography)
                if old['geometry_version'] != reg['geometry_version']:
                    raise ValueError('Historical geometry version differs')
                old.update(pixel_to_grid_h=homography.tolist(), image_lock=lock,
                           registration_id=target_id, mode='READ_ONLY_REFERENCE',
                           measured_contact_reference=fit_contact_reference(data), project_datum=project_datum(),
                           motion_authorized=False, coordinate_validation_pass=False,
                           datum_verified=False, live_camera_check=False,
                           historical_reconstruction={'source': 'saved_camera_backup',
                               'backup_digest': fingerprint(backup),
                               'registration_id': target_id})
                old['calibration_ids'] = registration_scopes(old, old_binding)
                if old['calibration_ids']['board_id'] != current['board_id']:
                    raise ValueError('Recomputed physical geometry differs')
                return old, old_binding
            except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
                raise ValueError('Không có cặp lịch sử và không thể tái tạo từ khóa ảnh backup: '+str(exc)) from original_error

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

    def _build_reference(self):
        identity = self.identity()
        if not self.binding.is_file(): raise ValueError('Chưa ghép gốc Base: chọn P tương ứng A0 một lần.')
        binding = read_mapping(self.binding)
        data = self.dataset()
        if binding.get('image_lock') != identity or binding.get('dataset_sha256') != fingerprint(data):
            raise ValueError('Khóa ảnh hoặc dữ liệu pose đã đổi: cần xác nhận lại gốc Base.')
        result = attach_pixels(self.flat_table(data,binding['a0']),self.fixed.saved_lock())
        result.update(pixel_to_grid_h=self.fixed.saved_lock().tolist(),image_lock=identity,registration_id=registration_id(binding, result["geometry_version"], self.board_settings()),mode='READ_ONLY_REFERENCE',
                      datum_verified=False,coordinate_validation_pass=False,motion_authorized=False)
        try:
            self.fixed.locked(); result['live_camera_check']=True
        except ValueError as exc:
            result.update(live_camera_check=False,live_camera_warning=str(exc))
        # Separate measured contact reference; legacy grid and fingerprint remain unchanged.
        result['measured_contact_reference']=fit_contact_reference(data)
        result['project_datum']=project_datum()
        z0=result['project_datum']['tcp_contact_reference_z_mm']
        for row in result['cells']:
            ref=result['measured_contact_reference']
            row['measured_contact_z_mm']=contact_z_mm(ref,row['reference_xyz_mm'][:2])
            row['measured_contact_delta_from_min_mm']=row['measured_contact_z_mm']-ref['reference_z_mm']
            row['project_reference_xyz_mm']=[*row['reference_xyz_mm'][:2],z0]
            row['measured_contact_delta_from_project_mm']=row['measured_contact_z_mm']-z0
            row['motion_authorized']=False
        result['calibration_ids'] = registration_scopes(result, binding)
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

    def export(self):
        result=self._build_reference()
        self.directory.mkdir(parents=True,exist_ok=True)
        write_mapping(self.json_path,result)
        tmp=self.csv_path.with_suffix('.tmp')
        with tmp.open('w',newline='',encoding='utf-8') as f:
            w=csv.writer(f); w.writerow(['cell','u_px','v_px','x_mm','y_mm','z_mm','rx_rad','ry_rad','rz_rad','motion_authorized','measured_contact_z_mm','measured_contact_delta_from_min_mm','project_reference_z_mm','measured_contact_delta_from_project_mm'])
            for x in result['cells']: w.writerow([x['cell'],*x['pixel_uv'],*x['reference_xyz_mm'],*x['reference_tcp_pose_m_rad'][3:],False,x['measured_contact_z_mm'],x['measured_contact_delta_from_min_mm'],x['project_reference_xyz_mm'][2],x['measured_contact_delta_from_project_mm']])
        tmp.replace(self.csv_path)
        return result,[str(self.json_path),str(self.csv_path)]

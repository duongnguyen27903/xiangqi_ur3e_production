"""Create/replace/reference-export geometry only when calibration is invoked."""
import csv
import numpy as np
from calibration_data.identity import digest as fingerprint, registration_id, registration_scopes
from calibration_data.store import read_mapping, write_mapping, archive_registration_pair, historical_registration
from camera.fixed_camera import CELLS, CORNERS, matrix, rc
from board.contact_reference import fit_contact_reference, contact_z_mm
from board.project_datum import project_datum
from tools.calibration.pendant_preview import candidate_table, attach_pixels, MAPPINGS, fit_rectangle
from board.base_registration import BaseRegistration

class CalibrationRegistration(BaseRegistration):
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

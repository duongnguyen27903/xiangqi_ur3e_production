"""Persistent, read-only registration of saved ONNX pixels to measured TCP references."""
from calibration_data.identity import digest as fingerprint, registration_scopes
import numpy as np
from system.project_config import board_settings
from calibration_data.store import read_mapping, historical_registration
from pathlib import Path
from camera.fixed_camera import CELLS, transform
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
        result = {'live_camera_check': None, 'reasons': []}
        try:
            reg = self.load()
            result['live_camera_check'] = bool(reg.get('live_camera_check'))
            # if not result['live_camera_check']:
            #     result['reasons'].append('Camera lock chưa được xác nhận trực tiếp.')
            #     result['live_camera_warning'] = reg.get('live_camera_warning')
        except Exception as exc:
            result['reasons'].append('Camera registration: '+str(exc))
        return result

    def load(self):
        """Read the explicitly exported 90-cell reference; never rebuild or write it."""
        identity = self.identity()
        if not self.binding.is_file():
            raise ValueError('Thiếu binding hiệu chuẩn. Chạy công cụ hiệu chuẩn riêng.')
        binding = read_mapping(self.binding)
        # A new camera lock session is not a new physical calibration.
        # Compare the actual saved geometry and preprocessing, not the UUID.
        saved = binding.get('image_lock')
        fields = ('corners', 'image_wh', 'corner_source', 'profile_id')
        if (not isinstance(saved, dict) or any(k not in saved or k not in identity for k in fields)
                or any(saved[k] != identity[k] for k in fields)
                or binding.get('dataset_sha256') != fingerprint(self.dataset())):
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

    def pixel_mapper(self):
        """Saved board-plane transform; no piece height compensation."""
        return self.load(), self.fixed.saved_lock()

    @staticmethod
    def project(result,m,uv):
        col,row=transform(m,[uv])[0]
        g=result['grid_to_base_mm']
        xyz=np.asarray(g['origin'])+col*np.asarray(g['col_step'])+row*np.asarray(g['row_step'])
        return float(col),float(row),xyz

    def map_piece_centers(self,detections,src,dst):
        if src not in CELLS or dst not in CELLS or src==dst:
            raise ValueError('Nguồn và đích phải là hai giao điểm khác nhau.')
        result,m=self.pixel_mapper()
        rows={x['cell']:x for x in result['cells']}
        candidates=[]; unassigned=[]
        for d in detections:
            col,row,xyz=self.project(result,m,d.center_uv)
            r,k=int(round(row)),int(round(col))
            item={'piece':d.piece_code,'class':d.class_name,'confidence':d.confidence,
                  'pixel_uv':list(d.center_uv),'grid_col_row':[col,row],
                  'reference_xyz_mm':xyz.tolist(),'motion_authorized':False}
            if not (0<=r<10 and 0<=k<9) or np.hypot(row-r,col-k)>0.5:
                unassigned.append(item); continue
            cell=f'{chr(65+r)}{k}'
            item.update(cell=cell)
            candidates.append(item)
        counts={c:sum(x['cell']==c for x in candidates) for c in {x['cell'] for x in candidates}}
        for item in candidates: item['ambiguous']=counts[item['cell']]>1
        source=[x for x in candidates if x['cell']==src]
        return {'registration_id':result['registration_id'],'mapping_mode':'board_plane_approximation',
                'calibration_ids':result['calibration_ids'],
                'project_datum':result['project_datum'],'contact_z_mm':result['contact_z_mm'],'piece_height_mm':result['piece_height_mm'],
                'candidates':candidates,'unassigned':unassigned,
                'source':source[0] if len(source)==1 else None,
                'source_status':'unique' if len(source)==1 else ('not_detected' if not source else 'ambiguous'),
                'destination':rows[dst],'destination_detected_pieces':[x for x in candidates if x['cell']==dst],
                'motion_authorized':False,'coordinate_validation_pass':False,
                'note':'YOLO bbox center mapped onto existing board plane; XY estimate only. Reference Z is nominal, not measured by camera or a grasp pose.'}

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


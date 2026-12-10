"""Persistent, read-only registration of saved ONNX pixels to measured TCP references."""
import numpy as np
from system.project_config import board_settings
from calibration_data.store import read_mapping
from pathlib import Path
from camera.fixed_camera import CELLS, transform
from board.project_datum import project_datum
from board.piece_geometry import build_geometry, localize, onnx_occupied
import json
import cv2


class BaseRegistration:
    def __init__(self, root, fixed, intrinsics):
        self.fixed = fixed
        self.intrinsics = intrinsics
        self.root = Path(root)
        self.dataset_path = self.root / 'config/pendant_corners_20261203.json'
        self.directory = self.root / 'calibration_v7/base_registration'
        self.binding = self.directory / 'binding.json'
        self.json_path = self.directory / 'board_reference_90.json'
        self.csv_path = self.directory / 'board_reference_90.csv'
        self._rim_geometry_cache = None

    def saved_image(self):
        self.fixed.saved_lock()
        d = self.fixed.data
        if d.get('corner_source') != 'onnx':
            raise ValueError('Cần khóa 4 góc bằng ONNX.')
        if 'intrinsics' not in d or d['intrinsics'] != self.intrinsics:
            raise ValueError('Cấu hình ảnh thực tế thay đổi; cần hiệu chuẩn ảnh.')
        return {k: d[k] for k in ('corners', 'image_wh', 'corner_source', 'intrinsics')}

    def reference_geometry(self, result=None):
        # Raw data for an in-flight route only; no session token, hash or permission.
        if result is None:
            result = self.load()
        return {k: v for k, v in result.items()
                if k not in ('live_camera_check', 'live_camera_warning')}

    def dataset(self):
        return read_mapping(self.dataset_path)

    def board_settings(self):
        return board_settings(self.root)







    def camera_status(self, *, live_check=True):
        """Separate registered camera diagnostics; never open a robot driver."""
        result = {'live_camera_check': None, 'registration_ok': False, 'reasons': []}
        try:
            reg = self.load(live_check=live_check)
            result['registration_ok'] = True
            result['live_camera_check'] = reg.get('live_camera_check')
            if reg.get('live_camera_warning'): result['live_camera_warning'] = reg['live_camera_warning']
            # if not result['live_camera_check']:
            #     result['reasons'].append('Camera lock chưa được xác nhận trực tiếp.')
            #     result['live_camera_warning'] = reg.get('live_camera_warning')
        except Exception as exc:
            result['reasons'].append('Camera registration: '+str(exc))
        return result

    def load(self, *, live_check=True):
        """Read the explicitly exported 90-cell reference; never rebuild or write it."""
        image = self.saved_image()
        if not self.binding.is_file():
            raise ValueError('Thiếu binding hiệu chuẩn. Chạy công cụ hiệu chuẩn riêng.')
        binding = read_mapping(self.binding)
        if binding.get('image_lock') != image or binding.get('dataset') != self.dataset():
            raise ValueError('Dữ liệu hình học ảnh hoặc pose đo đã đổi.')
        if binding.get('motion_authorized') is not False:
            raise ValueError('Binding không phải dữ liệu tham chiếu.')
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
        if (result.get('image_lock') != image or
                result.get('measured_poses_mm_rad') != self.dataset().get('poses') or
                result.get('mapping', {}).get('A0') != binding.get('a0')):
            raise ValueError('Bảng tọa độ không khớp dữ liệu đo gốc.')
        rows = result['cells']
        if len(rows) != 90 or {row['cell'] for row in rows} != set(CELLS):
            raise ValueError('Bảng tọa độ phải có đủ 90 giao điểm duy nhất.')
        h = np.asarray(result['pixel_to_grid_h'], dtype=float)
        if h.shape != (3, 3) or not np.isfinite(h).all() or not np.allclose(h, self.fixed.saved_lock(), rtol=0, atol=1e-9):
            raise ValueError('Ma trận ảnh không khớp khóa đã lưu.')
        grid = result['grid_to_base_mm']
        basis = [np.asarray(grid[k], dtype=float) for k in ('origin', 'col_step', 'row_step')]
        if any(v.shape != (3,) or not np.isfinite(v).all() for v in basis):
            raise ValueError('Invalid actual board geometry')
        for row in result['cells']:
            pose = np.asarray(row['reference_tcp_pose_m_rad'], dtype=float)
            xyz = np.asarray(row['reference_xyz_mm'], dtype=float)
            uv = np.asarray(row['pixel_uv'], dtype=float)
            project_xyz = np.asarray(row['project_reference_xyz_mm'], dtype=float)
            r, c = ord(row['cell'][0])-65, int(row['cell'][1])
            expected_xyz = basis[0] + c*basis[1] + r*basis[2]
            if (pose.shape != (6,) or not np.isfinite(pose).all() or
                    xyz.shape != (3,) or uv.shape != (2,) or project_xyz.shape != (3,) or
                    not np.isfinite(xyz).all() or not np.isfinite(uv).all() or not np.isfinite(project_xyz).all() or
                    not np.allclose(xyz, expected_xyz, rtol=0, atol=1e-7) or
                    not np.allclose(pose[3:], result['orientation_reference_rad'], rtol=0, atol=1e-8) or
                    not np.allclose(transform(h, [uv])[0], [c,r], rtol=0, atol=1e-5) or
                    not np.allclose(xyz, pose[:3]*1000, rtol=0, atol=1e-8) or
                    not np.allclose(project_xyz[:2], xyz[:2], rtol=0, atol=1e-8) or
                    row.get('motion_authorized') is not False):
                raise ValueError('Dòng tọa độ chuẩn không nhất quán: '+str(row.get('cell')))
        # Never trust the old export's transient camera visibility flag.
        result.pop('live_camera_warning', None)
        if not live_check:
            result['live_camera_check'] = None
            return result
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
                'live_camera_check':result['live_camera_check'],
                'coordinate_validation_pass':False,'motion_authorized':False}

    def move(self, src, dst):
        if src not in CELLS or dst not in CELLS or src==dst: raise ValueError('Invalid source/destination')
        result=self.load(); rows={x['cell']:x for x in result['cells']}
        return {'from':rows[src],'to':rows[dst],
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

    def map_piece_centers(self,detections,src,dst, *, board, frame, color_profile=None, generation=None):
        if src not in CELLS or dst not in CELLS or src==dst:
            raise ValueError('Nguồn và đích phải là hai giao điểm khác nhau.')
        result=self.load()
        occupied=onnx_occupied(board)
        rows={x['cell']:x for x in result['cells']}
        geometry=None
        report={'status':'not_needed' if src not in occupied else 'unavailable','generation':generation}
        # Height/rim fitting is optional; its failure must not erase a uniquely
        # associated YOLO measurement. Cache derived geometry, never positions.
        if src in occupied:
            try:
                key=json.dumps([result['image_lock'],result['pixel_to_grid_h'],result['grid_to_base_mm'],
                                result['piece_height_mm'],color_profile,self.intrinsics,generation],sort_keys=True,allow_nan=False)
                entry=self._rim_geometry_cache
                if entry is None or entry[0]!=key:
                    try:
                        entry=(key,build_geometry(result,color_profile,self.intrinsics),None)
                    except (ValueError,TypeError,KeyError,OverflowError,cv2.error,np.linalg.LinAlgError) as exc:
                        entry=(key,None,str(exc))
                    self._rim_geometry_cache=entry
                geometry=entry[1]
                if geometry is None:
                    report['reason']=entry[2]
                else:
                    report.update(status='available', **{k:geometry[k] for k in ('camera_xy_mm','camera_height_mm','reprojection_rms_px','reprojection_max_px','raw_distortion_approximation','piece_height_mm')})
            except (ValueError,TypeError,KeyError,OverflowError,cv2.error,np.linalg.LinAlgError) as exc:
                report['reason']=str(exc)
        candidates,unassigned,conflicts=localize(frame,detections,result,occupied,src,geometry)
        source=[x for x in candidates if x['cell']==src and not x.get('ambiguous')]
        ambiguous=src in conflicts or any(x['cell']==src and x.get('ambiguous') for x in candidates)
        status=('onnx_empty' if src not in occupied else 'ambiguous' if ambiguous else 'unique' if len(source)==1 else 'not_detected')
        report['source_method']=source[0]['center_method'] if status=='unique' else None
        return {'mapping_mode':'onnx_authoritative_yolo_position','piece_geometry':report,
                'association_conflicts':conflicts,'source_cell':src,
                'project_datum':result['project_datum'],'contact_z_mm':result['contact_z_mm'],'piece_height_mm':result['piece_height_mm'],
                'candidates':candidates,'unassigned':unassigned,
                'source':source[0] if status=='unique' else None,
                'source_status':status,
                'destination':rows[dst],'destination_detected_pieces':[x for x in candidates if x['cell']==dst],
                'motion_authorized':False,'coordinate_validation_pass':False,
                'note':'ONNX occupancy and identity; YOLO observed XY with optional source rim refinement. Reference Z unchanged; no route approval.'}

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


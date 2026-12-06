"""Explicit grasp teaching, using stationary device feedback and the stored profile."""
from datetime import datetime, timezone
import numpy as np
from camera.fixed_camera import CELLS
from ur3e import ur3e_driver as motion; from geometry import pose_math
from pick_place.grasp_profile import GraspProfile
from calibration_data.identity import digest, profile_mismatches, verify_profile_scopes, profile_scopes, rebind_saved_profile
from calibration_data.store import save_profile, read_mapping

class GraspTeaching(GraspProfile):
    def reuse_saved(self, *, confirmed):
        """Explicit rebind only; no teaching, motion, gripper write or preview promotion."""
        if confirmed is not True:
            raise ValueError('Xác nhận bố trí vật lý và hiệu lực hai mẫu đã lưu.')
        reg, key = self.context()
        data = self._stored_profile(key)
        if set(data.get('samples', {})) != {'pick','place'}:
            raise ValueError('Chưa có đủ hai mẫu gốc để dùng lại.')
        if not profile_mismatches(data, key):
            verify_profile_scopes(reg, key, data)
            return data  # no write if already current
        binding = read_mapping(self.reg.binding)
        old = old_binding = None
        if 'calibration_ids' not in data:
            old, old_binding = self.reg.historical_pair(data['registration_id'], reg, binding)
        rebound, evidence = rebind_saved_profile(data, reg, key, binding, old, old_binding, confirmed=confirmed)
        rebound['registration_reuse'] = {**evidence, 'operator_confirmed_unchanged': True,
                                         'rebound_utc': datetime.now(timezone.utc).isoformat()}
        current_reg, current_key = self.context()
        if (current_key != key or current_reg.get('calibration_ids') != reg.get('calibration_ids')
                or digest(self._stored_profile(key)) != digest(data)):
            raise RuntimeError('Hồ sơ hoặc hiệu chuẩn thay đổi trong lúc đối chiếu; không lưu.')
        # Existing store archives exact original bytes; never edit taught pose values.
        save_profile(self.path, rebound)
        return self.load()

    def teach(self, role, cell, open_mm, close_mm, confirmed):
        if role not in ('pick','place') or cell not in CELLS or not confirmed:
            raise ValueError('Chọn ô và xác nhận đã kiểm chứng thao tác thực tế, TCP đang đúng.')
        reg,key=self.context()
        if not self.grip.config or self.grip.config[0]!='hardware' or self.grip.uncertain:
            raise ValueError('Kết nối tay gắp thật, đọc trạng thái ổn định trước khi ghi mẫu.')
        self.driver.require_stationary()
        info=self.grip.inspect()
        if not(info['verified'] and info['normal_mode'] and info['status']['ready']):
            raise ValueError('Tay gắp không sẵn sàng.')
        lo,hi=info['limits_mm']
        from gripper.controller import integer
        op=integer(open_mm,lo,hi,'open'); cl=integer(close_mm,lo,hi,'close')
        if cl>=op: raise ValueError('Vị trí đóng phải nhỏ hơn vị trí mở.')
        s=info['status']; actual=s['position_mm']
        if role=='pick':
            if not cl<=actual<op: raise ValueError('Độ mở thực không phù hợp mẫu đóng giữ quân.')
        elif abs(actual-op)>1:
            raise ValueError('Mẫu đặt phải ở trạng thái đã mở đến vị trí mở đã chọn.')
        # The controller is not opened here. Active TCP must be confirmed on Pendant;
        # it is checked natively during preview, not silently set.
        with self.driver.receive(key['robot_ip']) as rr:
            p,q,_=motion.state(rr,True)
        ref=pose_math.vec(next(x['reference_tcp_pose_m_rad'] for x in reg['cells'] if x['cell']==cell))
        offset=(p[:3]-ref[:3])*1000
        # Do not propagate a wrongly labelled point across the board.
        if np.linalg.norm(offset[:2])>min(reg['step_col_mm'],reg['step_row_mm'])/2:
            raise ValueError('TCP gần giao điểm khác. Kiểm tra lại ô được chọn.')
        try: data=self.load()
        except ValueError: data={**key,'samples':{}}
        device={'connection':info['connection'],'firmware':list(info['firmware']), 'offset_mm':info['offset_mm'],
                'open_mm':op,'close_mm':cl,'speed_mm_s':info['motion']['speed_mm_s'],'force_percent':info['motion']['force_percent']}
        # Changing settings invalidates the other sample. Both must be taught with same configuration.
        if data.get('device')!=device:
            data={**key,'samples':{}}
        data.pop('registration_reuse', None)  # subsequent teaching supersedes migration provenance
        data['device']=device
        data['samples'][role]={'cell':cell,'tcp_m_rad':p.tolist(),'q_rad':q.tolist(),
            'offset_xyz_mm':offset.tolist(),'position_mm':actual,'object_state':s['object_state'],
            'operator_confirmed':True,'below_nominal_contact':bool(offset[2]<0),'recorded_utc':datetime.now(timezone.utc).isoformat()}
        data.update(motion_authorized=False,real_collision_validated=False)
        # BaseRegistration owns the scoped board identity. Legacy test/adapters
        # without scoped metadata keep their old format; no ID is fabricated.
        if 'calibration_ids' in reg:
            data['calibration_ids'] = profile_scopes(reg['calibration_ids'], key, data)
        save_profile(self.path,data)
        return data

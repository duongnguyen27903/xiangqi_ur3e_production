"""Explicit grasp teaching, using stationary device feedback and the stored profile."""
from datetime import datetime, timezone
import numpy as np
from camera.fixed_camera import CELLS
from ur3e import ur3e_driver as motion; from geometry import pose_math
from pick_place.grasp_profile import GraspProfile
from calibration_data.store import save_profile

class GraspTeaching(GraspProfile):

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
        data['device']=device
        data['samples'][role]={'cell':cell,'tcp_m_rad':p.tolist(),'q_rad':q.tolist(),
            'offset_xyz_mm':offset.tolist(),'position_mm':actual,'object_state':s['object_state'],
            'operator_confirmed':True,'below_nominal_contact':bool(offset[2]<0),'recorded_utc':datetime.now(timezone.utc).isoformat()}
        data.update(motion_authorized=False,real_collision_validated=False)
        save_profile(self.path,data)
        return data

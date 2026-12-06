"""Explicit recorded grid verification; runtime still uses the reviewed motion planner."""
import json
from vision.fixed_camera import atomic_json
from robot_controller.adaptive_board_test import AdaptiveBoardTest

class CalibrationBoardTest(AdaptiveBoardTest):
    def verify(self,cell):
        if not self.last or self.last['cell']!=cell or self.last['registration_id']!=self.reg.cell(cell)['registration_id']:
            raise ValueError('Chưa có lần đến đích thành công cho điểm đang chọn.')
        path=self.directory/'verified.json'; identity=self.last['registration_id']
        d=json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
        if d.get('registration_id')!=identity: d={'registration_id':identity,'cells':{}}
        d['cells'][cell]={'actual_m_rad':self.last['actual_m_rad'],'target_m_rad':self.last['target_m_rad'],'xyz_error_mm':self.last['xyz_error_mm']}
        atomic_json(path,d);self.last=None
        return self.progress()

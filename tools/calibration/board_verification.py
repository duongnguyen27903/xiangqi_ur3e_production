"""Explicit recorded grid verification; runtime still uses the reviewed motion planner."""
import json
from camera.fixed_camera import atomic_json
from motion.adaptive_board_test import AdaptiveBoardTest

class CalibrationBoardTest(AdaptiveBoardTest):
    def verify(self,cell):
        if not self.last or self.last['cell']!=cell or self.last['board_reference']!=self.reg.reference_geometry():
            raise ValueError('Chưa có lần đến đích thành công cho điểm đang chọn.')
        path=self.directory/'verified.json'; reference=self.last['board_reference']
        d=json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
        if d.get('board_reference')!=reference: d={'board_reference':reference,'cells':{}}
        d['cells'][cell]={'actual_m_rad':self.last['actual_m_rad'],'target_m_rad':self.last['target_m_rad'],'xyz_error_mm':self.last['xyz_error_mm']}
        atomic_json(path,d);self.last=None
        return self.progress()

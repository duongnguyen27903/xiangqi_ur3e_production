"""Direct vertical native-query preview. Never calls moveJ/L or writes gripper."""
import math
import numpy as np
from robot_controller.adaptive_motion import NativePlanner
from robot_controller.route_plan import Leg
from robot_controller import ur3e_driver as motion
from robot_controller import pose_math
from project_config import home_q
from robot_controller.precision_model import PrecisionModel, PROFILE, scene_from_snapshot
from vision.fixed_camera import atomic_json
from vision.project_datum import project_datum, reference_z_mm

class PrecisionPreview:
    def __init__(self,reg,driver,board=None):self.reg,self.driver,self.board=reg,driver,board
    def plan(self,cell,z_add,opening,diameter,snapshot=None):
        log={'cell':cell,'stage':'precision_preview','motion_authorized':False,'motion_command_attempted':False,
             'gripper_actuated':False,'dry_run':True,'real_collision_validated':False,'profile':PROFILE,'project_datum':project_datum()}
        try:
            reg=self.reg.load(); identity=reg['registration_id']; settings=self.reg.board_settings()
            ref=pose_math.vec(next(x['reference_tcp_pose_m_rad'] for x in reg['cells'] if x['cell']==cell))
            z=float(z_add)
            if not math.isfinite(z):raise ValueError('Z không hợp lệ.')
            pieces,scene=scene_from_snapshot(snapshot,identity,diameter,settings['piece_height_mm'])
            model=PrecisionModel(settings['contact_z_mm']/1000,settings['piece_height_mm']/1000,pieces,opening)
            cfg=self.driver.direct_config_status();ip=cfg['robot_ip'];expected=pose_math.vec(cfg['expected_tcp_offset_m_rad'])
            log.update(registration_id=identity,scene=scene,requested_z_add_mm=z)
            with self.driver.receive(ip) as rr:
                pos,q,_=motion.state(rr,True)
                if np.linalg.norm(pos[:2]-ref[:2])>.001:raise ValueError('Đưa robot tới phía trên đúng ô trước; chế độ này chỉ xem trước nâng/hạ tại XY hiện tại.')
                target=pos.copy()
                measured=reg.get('measured_contact_reference')
                datum=reference_z_mm()  # declared TCP datum, only for this native-query preview
                target[2]=(datum+z)/1000
                log.update(contact_reference_z_mm=datum, measured_contact_reference=measured,
                           contact_reference_policy="project datum; query only",
                           legacy_proxy_plane_mm=settings['contact_z_mm']+settings['piece_height_mm'])
                log.update(start_m_rad=pos.tolist(),target_m_rad=target.tolist(),start_q_rad=q.tolist())
                with self.driver.control(ip) as ctl:
                    self.driver.check_tcp(ctl,expected)
                    planner=NativePlanner(ctl,pos,q,home_q(self.reg.root),pos[2],model,lambda *_:[])
                    # Read-only native sampling; separate diagnostic, not a review token.
                    end,qs=planner.linear_samples(pos,target,q)
                    diag=model.diagnose(qs)
                    after,aq,_=motion.state(rr,True)
                    if not pose_math.arrived(after,pos) or np.max(abs(aq-q))>.005:raise RuntimeError('Robot moved during preview')
            if self.reg.load()['registration_id']!=identity:raise RuntimeError('Registration changed')
            log.update(stage='precision_preview_ready',native_sample_screened=True,geometry=diag,
                       planned_route=[{**Leg('precision_vertical_L','L',target,end).data(),
                       'start_q_rad':q.tolist(),'start_m_rad':pos.tolist(),
                       'sampled_q_rad':[x.tolist() for x in qs]}])
        except Exception as e:log.update(stage='precision_rejected',error=str(e))
        atomic_json(self.reg.root/'calibration_v7/pick_place/last_precision.json',log);return log

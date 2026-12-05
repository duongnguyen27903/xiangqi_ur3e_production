"""One-shot supervised P-candidate hover, BEFORE binding. No game motion."""
import json
import math
import time
from pathlib import Path
import numpy as np
import yaml
from calibration_identity import digest as fingerprint
from vision.pendant_preview import candidate_table
from vision.fixed_camera import atomic_json
from robot_controller.ur3e_driver import UR3eDriver
from robot_controller.motion_settings import DIRECT_SPEED_DEFAULT, DIRECT_SPEED_OPTIONS
from robot_controller import ur3e_driver as motion
from robot_controller import cartesian_motion
from robot_controller import hover_config
from robot_controller import hover_route
from robot_controller import motion_settings
from robot_controller import pose_math


def candidate(reg, p, clearance):
    identity = reg.identity()  # persisted ONNX lock, not current visibility
    dataset = reg.dataset()
    data = candidate_table(dataset, p, 'plane')
    # Test the exact measured physical P, not a fitted grid point.
    raw = pose_math.vec(dataset['poses'][p]).copy()
    raw[:3] /= 1000
    target = hover_config.target_for(raw, float(clearance))
    return data, target, fingerprint({'lock': identity, 'dataset': dataset})




class RegistrationHover:
    def __init__(self, reg, driver=None):
        self.reg = reg
        self.root = Path(reg.root)
        self.driver = driver if driver is not None else UR3eDriver(self.root)
        self.directory = self.root/'calibration_v7/a0_commissioning'
        self.homefile = self.directory/'candidate_home.json'
        self.ticket = None
        self.phase = "idle"
        self.last_attempt = {}
        self.last_reached = None

    def config_status(self):
        path = self.root/'config/a0_commissioning.yaml'
        result = {'config_file':str(path), 'motion_sent':False, 'robot_connection_opened':False}
        try:
            cfg = yaml.safe_load(path.read_text(encoding='utf-8'))
            cfg,sources = hover_config.resolve_config(cfg, {'measured_poses_mm_rad':self.reg.dataset()['poses']})
            issues = hover_config.configuration_issues(cfg)
            result['sources'] = sources
            result['issues'] = issues
            result['values'] = cfg
            result['fields_complete'] = not issues
            result['note'] = 'TCP 175 mm per user. Automatic board-hover envelope is not a collision model. Actual TCP and path still checked.'
        except Exception as exc:
            result['fields_complete'] = False
            result['error'] = str(exc)
        return result

    def inputs(self, p, clearance):
        data,target,identity = candidate(self.reg,p,clearance)
        cfg = yaml.safe_load((self.root/'config/a0_commissioning.yaml').read_text(encoding='utf-8'))
        cfg,_ = hover_config.resolve_config(cfg,data)
        robot = yaml.safe_load((self.root/'config/ur3e_real.yaml').read_text(encoding='utf-8'))
        if robot['control']['mode']!='remote_control': raise ValueError('Require PolyScope 5 Remote Control')
        bounds=hover_config.checked_bounds(cfg,data,float(clearance))
        expected=pose_math.vec(cfg['expected_tcp_offset_m_rad'])
        ip=str(robot['robot']['ip'])
        key=fingerprint({'identity':identity,'config':cfg,'ip':ip,'mode':robot['control']['mode']})
        return target,bounds,expected,ip,key

    def receive(self, ip):
        return self.driver.receive(ip)

    def control(self, ip):
        return self.driver.control(ip)

    def check_tcp(self, ctl, expected):
        return self.driver.check_tcp(ctl, expected)

    def teach_home(self,p,clearance,confirmed):
        self.ticket=None
        if not confirmed: raise ValueError('Confirm supervised safe setup first')
        target,bounds,expected,ip,key=self.inputs(p,clearance)
        with self.receive(ip) as rr:
            pos,q,_=motion.state(rr,True)
            if not pose_math.inside(pos,bounds): raise ValueError('Home outside hover test envelope; teach a clear elevated pose above the board')
            atomic_json(self.homefile,{'key':key,'pose':pos.tolist(),'q':q.tolist()})
        return {'home_saved':True,'pose':pos.tolist(),'motion_sent':False}

    def route(self,ctl,pos,q,target,bounds,key):
        home=None
        if self.homefile.exists():
            h=json.loads(self.homefile.read_text(encoding='utf-8'))
            if h.get('key')==key: home=h
        return hover_route.plan(ctl,pos,q,target,bounds,home)

    def prepare(self,p,clearance,confirmed):
        self.ticket=None
        if not confirmed: raise ValueError('Confirm supervised safe setup first')
        # P test uses measured physical poses; temporary occlusion must not block it.
        # Operator must confirm the saved ONNX labels and unchanged physical setup.
        target,bounds,expected,ip,key=self.inputs(p,clearance)
        with self.receive(ip) as rr:
            motion.state(rr,True)
            with self.control(ip) as ctl:
                self.check_tcp(ctl,expected)
                pos,q,_=motion.state(rr,True)
                route=self.route(ctl,pos,q,target,bounds,key)
        ticket={'p':p,'clearance':float(clearance),'key':key,'start':pos.tolist(),'q':q.tolist(),
                'route':[(n,x.tolist()) for n,x in route],'expires':time.monotonic()+120}
        self.ticket=ticket
        return {'candidate':p,'target_m_rad':target.tolist(),'start_m_rad':ticket['start'],
                'route':ticket['route'],'motion_sent':False,'valid_seconds':120,
                'warning':'Sampled IK and limits only. Inspect swept path of all links/tool/cables.'}

    def direct_config_status(self):
        return self.driver.direct_config_status()

    def robot_snapshot(self, rr):
        return self.driver.robot_snapshot(rr)

    def run_direct(self,p,clearance,confirmed,direct_confirmed,speed=DIRECT_SPEED_DEFAULT):
        """One supervised request to a raw measured P, no board-box or cached plan."""
        self.ticket=None
        self.last_reached=None
        self.last_attempt={'motion_command_attempted':False,'motion_accepted':False}
        self.phase='confirmation'
        if not confirmed or not direct_confirmed:
            raise ValueError('Confirm clear workcell and direct path')
        self.phase='resolve_target'
        speed=float(speed)
        if speed not in DIRECT_SPEED_OPTIONS: raise ValueError('Chọn tốc độ có trong danh sách')
        try: image_lock=self.reg.identity()
        except ValueError: image_lock=None
        dataset=self.reg.dataset()
        raw=pose_math.vec(dataset['poses'][p]).copy(); raw[:3]/=1000
        clearance=float(clearance)
        if not math.isfinite(clearance) or clearance<=0: raise ValueError('Cộng Z phải là số dương cho bài thử phía trên bàn')
        target=raw.copy(); target[2]+=clearance/1000
        cfg=self.direct_config_status(); ip=cfg['robot_ip']; expected=pose_math.vec(cfg['expected_tcp_offset_m_rad'])
        key=fingerprint({'dataset':dataset,'ip':ip,'tcp':expected.tolist()})
        self.last_attempt.update(candidate=p,target_m_rad=target.tolist(),speed_m_s=speed,acceleration_m_s2=motion_settings.ACCEL)
        self.phase='rtde_receive'
        with self.receive(ip) as rr:
            try:
                motion.state(rr,True)
                self.phase='rtde_control'
                with self.control(ip) as ctl:
                    self.phase='check_tcp_and_state'
                    self.check_tcp(ctl,expected)
                    pos,q,_=motion.state(rr,True)
                    self.last_attempt['start_m_rad']=pos.tolist()
                    self.phase='screen_direct_path'
                    # Only native controller IK/limits. No board-derived XYZ, angle or joint-jump cap.
                    screened_q=cartesian_motion.segment(ctl,pos,target,q,None)
                    route=[('A0_HOVER',target)]
                    self.phase='execute_or_monitor'
                    actual=cartesian_motion.execute(ctl,rr,pos,q,route,None,lambda:None,telemetry=self.last_attempt,screened_q=screened_q,speed=speed)
                    self.phase='disconnect'
                self.last_attempt['robot_status']=self.robot_snapshot(rr)
            except Exception as exc:
                self.last_attempt['robot_status']=self.robot_snapshot(rr)
                self.last_attempt['error']=str(exc)
                try:
                    atomic_json(self.directory/'candidate_error.json',{'stage':self.phase,**self.last_attempt})
                except Exception: pass
                raise
        result={'candidate':p,'key':key,'target_m_rad':target.tolist(),'actual_m_rad':actual.tolist(),
                'xyz_error_mm':float(np.linalg.norm(actual[:3]-target[:3])*1000),
                'orientation_error_deg':math.degrees(pose_math.angle(actual,target)),
                'route':['A0_HOVER'],'reached':True,'binding_saved':False,**self.last_attempt}
        self.phase='save_result'
        atomic_json(self.directory/'candidate_result.json',result)
        self.last_reached={'p':p,'clearance':clearance,'image_lock':image_lock,'dataset_sha256':fingerprint(dataset)}
        self.phase='reached'
        return result

    def confirm_reached(self,p,clearance):
        """Operator confirms physical A0 after a successful hover, never sends motion."""
        last=self.last_reached
        if not last or last['p']!=p or last['clearance']!=float(clearance):
            raise ValueError('Chưa thử thành công P/Z đang chọn.')
        if last['image_lock'] is None or last['image_lock']!=self.reg.identity() or last['dataset_sha256']!=fingerprint(self.reg.dataset()):
            raise ValueError('Cần khóa ONNX trước khi thử P; khóa hoặc bộ pose đã thay đổi.')
        data,files=self.reg.bind(p,True,allow_saved_lock=True)
        self.last_reached=None
        return data,files

    def run(self,p,clearance,confirmed,path_confirmed):
        ticket=self.ticket; self.ticket=None  # one-shot, even after rejection
        if not confirmed or not path_confirmed: raise ValueError('Confirm setup and inspected route')
        if not ticket or time.monotonic()>ticket['expires'] or p!=ticket['p'] or float(clearance)!=ticket['clearance']:
            raise ValueError('No current plan for selected P/Z; plan again')
        target,bounds,expected,ip,key=self.inputs(p,clearance)
        if key!=ticket['key']: raise ValueError('Configuration/lock changed; plan again')
        def check_identity():
            if self.inputs(p,clearance)[-1]!=key: raise RuntimeError('Configuration/lock changed')
        with self.receive(ip) as rr:
            motion.state(rr,True)
            with self.control(ip) as ctl:
                self.check_tcp(ctl,expected)
                pos,q,_=motion.state(rr,True)
                if not pose_math.arrived(pos,np.array(ticket['start'])) or np.max(abs(q-np.array(ticket['q'])))>.05:
                    raise ValueError('Robot moved since plan; plan again')
                route=self.route(ctl,pos,q,target,bounds,key)
                if fingerprint([(n,x.tolist()) for n,x in route])!=fingerprint(ticket['route']):
                    raise ValueError('Route changed; plan and inspect again')
                def monitor():
                    check_identity()
                    self.check_tcp(ctl,expected)
                actual=cartesian_motion.execute(ctl,rr,pos,q,route,bounds,monitor)
        result={'candidate':p,'key':key,'target_m_rad':target.tolist(),'actual_m_rad':actual.tolist(),
                'xyz_error_mm':float(np.linalg.norm(actual[:3]-target[:3])*1000),
                'route':[n for n,_ in route],'reached':True,'binding_saved':False}
        atomic_json(self.directory/'candidate_result.json',result)
        return result

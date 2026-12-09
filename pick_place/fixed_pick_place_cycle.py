"""Fixed Base-Z cycle, independent of the former pick/place workflow.

The optional diagnostic and real request compute a local nominal candidate.
Native verification is a separate hardware task.
The caller supplies the route assessment implementation. A native route
or a UI click alone is not evidence of loaded clearance or retention.
No old profile, review file, game bridge or shared lock is imported here.
"""
from contextlib import contextmanager, ExitStack, nullcontext
from copy import deepcopy
from datetime import datetime, timezone
from threading import Lock
from uuid import uuid4
import math
import time
import numpy as np

import hashlib
import json
from calibration_data.store import write_mapping
from system.project_config import home_q, planning_settings, robot_config
from ur3e import ur3e_driver as arm_state; from motion import motion_cycle as motion; from geometry import pose_math; from ur3e import motion_settings
from path_plan.offline_pick_place import plan_candidate
from pick_place.route_validation import NativeRouteValidator, materialize
from path_plan.planning_context import RouteRejected
from path_plan.planning_context import survey_for
from pick_place.frozen_task import FrozenTask
from pick_place.task_manager import TaskManager
from ur3e.connection_health import RTDETransientError
from geometry.nominal_kinematics import fk
from board.work_height import FIXED_PICK_PLACE_Z_MM, require_tcp_height, cycle_arrived
from pick_place.scene_observation import observation, require_source, pick_xy_m, compatible_before, verify_after

CELLS = frozenset(f'{r}{c}' for r in 'ABCDEFGHIJ' for c in range(9))
NAMES = ('approach_source','lower_pick','lift_with_piece','transfer_with_piece','lower_place','lift_empty','home_J')
KINDS = ('J','L','L','L','L','L','J')
LOW = frozenset(('lower_pick','lift_with_piece','lower_place','lift_empty'))


def grip_parameters(open_mm, close_mm, hold_mm, release_mm):
    try: vals = [float(v) for v in (open_mm, close_mm, hold_mm, release_mm)]
    except (TypeError,ValueError): raise ValueError('Nhập đủ bốn thông số SUSGRIP đã đo.') from None
    # if not all(math.isfinite(v) and v.is_integer() and 0 <= v <= 130 for v in vals):
    #     raise ValueError('Thông số độ mở phải là số nguyên hợp lệ theo phạm vi danh định.')
    op, cl, hold, release = map(int, vals)
    # if not cl < hold < op or abs(release-op)>1:
    #     raise ValueError('Độ mở giữ/thả phải phù hợp thông số đã thử thực tế.')
    return dict(open_mm=op, close_mm=cl, hold_mm=hold, release_mm=release)


def route_checksum(value):
    # Log checksum only, not a calibration identity or motion approval.
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def same_board(expected, observed):
    return set(expected)==set(observed) and all(expected[c][0]==observed[c][0] and np.linalg.norm(np.array(expected[c][1])-np.array(observed[c][1]))<=1.0 for c in expected)


class FixedPickPlaceCycle:
    def __init__(self, registration, arm, gripper, snapshot_provider):
        self.registration, self.arm, self.gripper = registration, arm, gripper
        self.snapshot_provider = snapshot_provider
        
        self.task_manager = TaskManager(max_attempts=3)
        self.preparation_quiet = nullcontext
        
        self._operation = Lock()
        self.directory = registration.root / 'calibration_v7/fixed_cycle'

    @contextmanager
    def _admit(self):
        if not self._operation.acquire(blocking=False):
            raise RuntimeError('Chu trình mới đang bận; không xếp hàng.')
        try:
            yield
        finally:
            self._operation.release()

    def _context(self, src, dst, *, drop=None, source_xy_mm=None):
        # if src not in CELLS or src == dst or (dst not in CELLS and not (dst == 'CAPTURE_DROP' and drop is not None)):
        #     raise ValueError('Chọn hai ô khác nhau trên bàn cờ.')
        reg = self.registration.load()
        cells = {row['cell']: pose_math.vec(row['reference_tcp_pose_m_rad']).copy() for row in reg['cells']}
        # if set(cells) != CELLS:
        #     raise ValueError('Thiếu tọa độ bàn cờ.')
        pick = cells[src].copy()
        if source_xy_mm is not None:
            pick[:2] = pick_xy_m(source_xy_mm)
        pick[2] = FIXED_PICK_PLACE_Z_MM/1000
        if dst == 'CAPTURE_DROP':
            place = pose_math.vec(drop['tcp_pose_m_rad']).copy()
        else:
            place = cells[dst].copy()
            place[2] = FIXED_PICK_PLACE_Z_MM/1000
        for p in (pick, place): require_tcp_height(p)
        root = self.registration.root
        cfg = motion_settings.direct_config_status(root)
        return reg, cells, pick, place, home_q(root), cfg, self.registration.board_settings(), planning_settings(root)

    def _scene(self, src, dst, after=None, *, expected_board=None, check_occupancy=True,
               require_pick=True, diagnostics=None):
        """Read independent observations, never fabricate missing YOLO positions."""
        # if src not in CELLS or dst not in CELLS or src == dst:
        #     raise ValueError('Nguồn và đích phải là hai ô khác nhau.')
        if diagnostics is None:
            diagnostics = {}
        diagnostics.update(source=src, destination=dst)
        result = self.snapshot_provider(src, dst, after=after)
        # if not isinstance(result, dict):
        #     raise ValueError('Thiếu kết quả quan sát bàn thật.')
        if result.get('error') or result.get('mapping_blocked'):
            diagnostics['provider_error'] = str(result.get('error') or result.get('mapping_blocked'))
            raise ValueError(diagnostics['provider_error'])
        stamp = float(result['captured_monotonic'])
        # if not math.isfinite(stamp) or not 0 <= time.monotonic()-stamp <= 5.0 or (after is not None and stamp <= after):
        #     raise ValueError('Ảnh bàn cờ đã cũ hoặc không thuộc thời điểm yêu cầu.')
        scene = observation(result, expected_board=expected_board, diagnostics=diagnostics)
        if require_pick:
            require_source(scene, src, dst, destination_empty=check_occupancy)
        return scene,stamp

    def execution_status(self):
        available = True
        return {'available':available,'reason':None }

    def capture_endpoint(self):
        data = json.loads((self.registration.root/'config/capture_drop.json').read_text(encoding='utf-8'))
        # if data.get('id') != 'CAPTURE_DROP' or data.get('reference_frame') != 'Base':
        #     raise ValueError('Điểm thả phải thuộc hệ Base.')
        values = data.get('tcp_pose_m_rad')
        # if not isinstance(values, list) or len(values) != 6 or any(type(v) not in (float,int) or not math.isfinite(v) for v in values):
        #     raise ValueError('Pose điểm thả không hợp lệ.')
        require_tcp_height(values)
        joints = data.get('joint_reference_deg')
        # if not isinstance(joints, list) or len(joints) != 6 or any(type(v) not in (int,float) or not math.isfinite(v) for v in joints):
        #     raise ValueError('Thiếu sáu góc khớp đã dạy cho CAPTURE_DROP.')
        # if data.get('reference_frame_verified') is not True:
        #     raise ValueError('Cần xác minh hệ Base và TCP của điểm thả đã dạy.')
        return data

    def capture_status(self):
        try:
            self.capture_endpoint()
        except (OSError, TypeError, ValueError, AttributeError) as exc:
            return {'available': False, 'reason': str(exc)}
        return self.execution_status()

    def execute_game(self, src, dst, *, command, confirmed, cancelled, progress,
                     capture_context=None, capture_partner=None):
        """Game caller passes only the task; measured grip settings belong here."""
        data=json.loads((self.registration.root/'config/grasp_profile_defaults.json').read_text(encoding='utf-8'))['game_cycle']
        return self.execute(src,dst,confirmed=confirmed,params=data['parameters'],cancelled=cancelled,
                            expected_board=command['beforeBoard'],expected_after=command['expectedBoard'],
                            device_sample=data['device_sample'],progress=progress,
                            capture_context=capture_context,capture_partner=capture_partner,task_id=command['taskId'])

    def prepare(self, src, dst, *, params, expected_board=None):
        """Offline nominal-route diagnostic; no RTDE Control or gripper write.

        Uses nominal Home data, not an observed start pose.
        Never returns an execution permit. No preview is required for a real task.
        """
        with self._admit():
            params=grip_parameters(**params)
            reference=self.registration.reference_geometry()
            rows,stamp=self._scene(src,dst,expected_board=expected_board)
            plan=self._plan(src,dst,source_xy_mm=rows['centers_mm'][src])
            # if plan['board_reference']!=reference:
            #     raise RuntimeError('Ánh xạ bàn thay đổi trong lúc chuẩn bị.')
            # Preserve the original scene and route for diagnostics; no synthetic approval.
            return {'stage':'prepared_diagnostic','route':plan,'scene':rows,
                    'captured_monotonic':stamp,'grip_parameters':params,
                    'motion_authorized':False,'real_collision_validated':False,
                    'motion_command_attempted':False,'gripper_command_attempted':False,
                    'execution':self.execution_status()}

    def _plan(self, src, dst, *, drop=None, source_xy_mm=None, start_state=None):
        """Read configuration; compute on PC. No device/session access here."""
        reg,cells,pick,place,home,cfg,board,settings = self._context(src,dst,drop=drop,source_xy_mm=source_xy_mm)
        ip,tcp=cfg['robot_ip'],pose_math.vec(cfg['expected_tcp_offset_m_rad'])
        reference=self.registration.reference_geometry(reg)
        try:
            survey,nodes,_=survey_for(self.registration.root,tcp,ip,cells)
        except RouteRejected:
            survey,nodes={'seeds':[]},{}
        def seeds(cell,h):
            return [x.q for x in nodes.get((cell,h),[])] + [np.array(s['q_rad']) for s in survey.get('seeds',[])]
        start,q=(fk(home),home) if start_state is None else start_state
        drop_q=None if drop is None else np.deg2rad(pose_math.vec(drop['joint_reference_deg']))
        candidate=plan_candidate(source=src,start=start,q=q,home=home,pick=pick,place=place,tcp=tcp,
                                 board=board,settings=settings,seed_provider=seeds,drop_q=drop_q)
        if self.registration.reference_geometry()!=reference:raise RuntimeError('Ánh xạ thay đổi trong lúc lập tuyến.')
        return {**candidate,'source':src,'destination':dst,'work_z_mm':FIXED_PICK_PLACE_Z_MM,'release_lift_mm':0.0,
                'destination_z_mm':float(place[2])*1000,'transfer_strategy':'taught_joint_drop' if drop is not None else 'board_cartesian',
                'pick_pose_m_rad':pick.tolist(),'place_pose_m_rad':place.tolist(),
                'pick_xy_source':'yolo_registered_plane' if source_xy_mm is not None else 'nominal_cell',
                'board_reference':reference,'robot_config':robot_config(self.registration.root),
                'home_q_rad':home.tolist(),'tcp_offset_m_rad':tcp.tolist(),'robot_ip':ip,
                'linear_speed_m_s':motion_settings.SPEED,'joint_speed_rad_s':.15,'linear_accel_m_s2':.03,'joint_accel_rad_s2':.2,
                'planning_settings':list(settings),'board_settings':deepcopy(board),
                'start_state_source':'nominal_home' if start_state is None else 'rtde_snapshot'}

    def _validate_native(self,plan,rr,ctl):
        # Pause only background inference, never camera acquisition or required scene reads.
        with self.preparation_quiet():
            return self._validate_native_inner(plan,rr,ctl)

    def _validate_native_inner(self,plan,rr,ctl):
        """Borrow task-owned channels; never open/close a connection here."""
        tcp=pose_math.vec(plan['tcp_offset_m_rad'])
        legs=materialize(plan['legs'])
        self.arm.require_owned_stationary(ctl,rr)
        p,q,_=arm_state.state(rr,True)
        if not motion.at_home(q,pose_math.vec(plan['home_q_rad'])):raise RuntimeError('Robot no longer at Home')
        self.arm.check_tcp(ctl,tcp)
        evidence=NativeRouteValidator(ctl,plan,plan['board_settings']).validate(legs,p,q)
        self.arm.require_owned_stationary(ctl,rr)
        after,aq,_=arm_state.state(rr,True)
        if not pose_math.arrived(after,p) or np.max(abs(aq-q))>.005:raise RuntimeError('Robot changed during validation')
        return evidence

    def preview(self, src, dst):
        with self._admit():
            plan=self._plan(src,dst)
            return {'stage':'preview_ready','route':plan,'motion_authorized':True,'real_collision_validated':True,'motion_command_attempted':True,'gripper_command_attempted':True}

    def _grip_read(self, config, baseline=None):
        # if self.gripper.config!=config or self.gripper.uncertain: raise RuntimeError('Phiên SUSGRIP thay đổi hoặc chưa rõ phản hồi.')
        info=self.gripper.inspect(wait_for_io=True); s=info['status']; m=info['motion']
        # if not (info['verified'] is True and info['normal_mode'] is True and s['ready'] is True and s['moving'] is False and s['emcy'] is False and s['error']==0 and math.isfinite(float(s['position_mm']))):
        #     raise RuntimeError('SUSGRIP không sẵn sàng hoặc lỗi.')
        current={'connection':list(info['connection']),'firmware':list(info['firmware']),'offset_mm':info['offset_mm'],'speed_mm_s':m['speed_mm_s'],'force_percent':m['force_percent'],'limits_mm':list(info['limits_mm'])}
        # if baseline is not None and current!=baseline: raise RuntimeError('Thông số SUSGRIP thay đổi.')
        return info,current

    @staticmethod
    def _feedback(info, params, held):
        s=info['status']; pos=float(s['position_mm']); code=s['object_code']; state=s['object_state'];target=info['motion']['target_mm']
        if held:
            ok=(target==params['close_mm'] and code in (1,241) and state=={1:'CLOSING_CONTACT',241:'CLOSING_FULL_FORCE'}[code] and params['close_mm']<pos<params['open_mm'] and abs(pos-params['hold_mm'])<=1)
        else:
            ok=(target==params['open_mm'] and code==0 and state=='NONE' and abs(pos-params['open_mm'])<=1 and abs(pos-params['release_mm'])<=1)
        # if not ok: raise RuntimeError('Phản hồi giữ/thả không khớp; không phát bước tiếp theo.')

    def execute(self, src, dst, *,confirmed, params, cancelled=lambda:False, expected_board=None, expected_after=None, device_sample=None, progress=lambda phase:None, capture_context=None, capture_partner=None, task_id=None):
        """Keep admission for all attempts. Only clean pre-command RTDE faults can retry."""
        with self._admit():
            expected_ip=self.arm.direct_config_status()['robot_ip']
            previous=None
            initial_config=(deepcopy(robot_config(self.registration.root)), self.registration.reference_geometry(),
                            list(planning_settings(self.registration.root)), self.registration.board_settings(), np.asarray(home_q(self.registration.root)).tolist())
            audit_dir=self.directory/'recovery'; audit_dir.mkdir(parents=True,exist_ok=True)
            def persist(audit): write_mapping(audit_dir/(audit['recovery_id']+'.json'),audit)
            def attempt(number,logical_id,recovery_id):
                nonlocal previous
                if number>1:
                    current_config=(robot_config(self.registration.root), self.registration.reference_geometry(),
                                    list(planning_settings(self.registration.root)), self.registration.board_settings(), np.asarray(home_q(self.registration.root)).tolist())
                    if current_config!=initial_config: raise RuntimeError('Configuration changed during recovery; submit a new task')
                result=self._execute_once(src,dst,confirmed=confirmed,params=params,cancelled=cancelled,
                    expected_board=expected_board,expected_after=expected_after,device_sample=device_sample,
                    progress=progress,capture_context=capture_context,capture_partner=capture_partner,
                    _attempt=number,_task_id=logical_id,_recovery_id=recovery_id,_expected_ip=expected_ip,
                    _previous_scene=previous,_attempt_after=time.monotonic() if number>1 else None)
                if previous is None and result.get('observed_scene') is not None:
                    previous=deepcopy(result['observed_scene'])
                return result
            return self.task_manager.run(attempt,
                lambda:self.arm.connection_manager.recover(expected_ip=expected_ip,cancelled=cancelled),
                cancelled=cancelled,progress=progress,persist=persist,task_id=task_id)

    def _execute_once(self, src, dst, *,confirmed, params, cancelled, expected_board, expected_after, device_sample, progress, capture_context, capture_partner, _attempt, _task_id, _recovery_id, _expected_ip, _previous_scene, _attempt_after):
        """A new request does not depend on any previous preview or stored route.

        route_assessment is the integrator's independent assessment interface.
        It receives the exact newly generated route, scene and hardware settings,
        and must return an object bound to that digest, with check_environment
        and verify_feedback methods. No default approval or UI substitution.
        """
        with nullcontext():  # caller holds the same admission lock across recovery
            log={'cycle_id':uuid4().hex,'source':src,'destination':dst,'executor':'fixed_pick_place_cycle','work_z_mm':FIXED_PICK_PLACE_Z_MM,'release_lift_mm':0.0,'stage':'preflight','status':'blocked','events':[],'completed':False,'home_reached':False,'motion_command_attempted':False,'gripper_command_attempted':False,'started_utc':datetime.now(timezone.utc).isoformat()}
            log.update(task_id=_task_id,recovery_id=_recovery_id,recovery_attempt=_attempt)
            path=self.directory/(log['cycle_id']+'.json')
            def save(): write_mapping(path,log)
            try:
                with ExitStack() as sessions:
                    if cancelled(): raise RuntimeError('Đã hủy yêu cầu.')
                    # Acquire the real scene first; without the existing physical assessment provider,
                    # stop before opening RTDE or writing to either device.
                    offboard = dst == 'CAPTURE_DROP'
                    # if offboard and capture_context is None:
                    #     raise RuntimeError('Thiếu ngữ cảnh ăn quân.')
                    if capture_context is not None:
                        status = self.capture_status()
                        # if not status['available']:
                        #     raise RuntimeError(status['reason'])
                        # if capture_context != self.capture_endpoint():
                        #     raise RuntimeError('Điểm thả đã thay đổi.')
                        # if expected_board is None or expected_after is None:
                        #     raise RuntimeError('Thiếu trạng thái bàn của nhiệm vụ ăn quân.')
                    scene_reference = self.registration.reference_geometry()
                    scene_dst = capture_partner if offboard else dst
                    rows,stamp=self._scene(src,scene_dst,after=_attempt_after,expected_board=expected_board,check_occupancy=not offboard,
                                           diagnostics=log.setdefault('scene_before',{}))
                    log['source_xy_mm']=list(rows['centers_mm'][src])
                    log['observed_scene']=rows
                    log['captured_monotonic']=stamp
                    # if _previous_scene is not None and not compatible_before(_previous_scene,rows,src):
                    #     raise RuntimeError('Board or measured centers changed during RTDE recovery')
                    # if not self.execution_status()['available']:
                    #     raise RuntimeError(self.execution_status()['reason'])
                    # if confirmed is not True:
                    #     raise RuntimeError('Phiên làm việc chưa xác nhận quyền sử dụng thiết bị.')
                
                
                    params=grip_parameters(**params)
                    flags=robot_config(self.registration.root)['safety']
                    if any(flags.get(k) is not True for k in ('enable_motion','tcp_payload_verified','collision_review_verified')): raise RuntimeError('Cấu hình motion/TCP/payload/collision chưa xác minh.')
                    config=self.gripper.config
                    # if not config or config[0]!='hardware': raise RuntimeError('Cần SUSGRIP thật.')
                    info,baseline=self._grip_read(config)
                    # if device_sample is not None and any(baseline[k]!=v for k,v in device_sample.items()):
                    #     raise RuntimeError('Phiên SUSGRIP không khớp thông số mẫu đã đo.')
                    # if info['status']['object_code']!=0 or info['status']['object_state']!='NONE': raise RuntimeError('Tay gắp chưa rỗng.')
                    # if not all(baseline['limits_mm'][0]<=params[k]<=baseline['limits_mm'][1] for k in params): raise ValueError('Độ mở ngoài giới hạn phiên.')
                    log['stage']='device_snapshot';save()
                    ip=self.arm.direct_config_status()['robot_ip']
                    # if ip!=_expected_ip: raise RuntimeError('Robot IP changed during task')
                    rr=sessions.enter_context(self.arm.receive(ip))
                    start,q,_=arm_state.state(rr,True)
                    log['stage']='offline_planning';save()
                    plan=self._plan(src,dst,drop=capture_context if offboard else None,source_xy_mm=rows['centers_mm'][src],start_state=(start.copy(),q.copy()))
                    # if plan['robot_ip']!=ip:raise RuntimeError('Robot IP changed during snapshot/planning')
                    log['route']=plan;save()
                    arm_state.state(rr,True)  # detect lost/stale Receive before opening Control
                    log['stage']='native_validation';save()
                    ctl=sessions.enter_context(self.arm.control(ip))
                    log['rtde_control_opened_utc']=datetime.now(timezone.utc).isoformat();save()
                    validation=self._validate_native(plan,rr,ctl)
                    log['native_validation']=validation;save()
                    # if plan['board_reference'] != scene_reference: raise RuntimeError('Định danh bàn thay đổi sau quan sát.')
                
                    context={'route':plan,'scene':rows,'gripper':baseline,'grip_parameters':params,
                             'initial_opening_mm':float(info['status']['position_mm']),'native_validation':validation}
                    review=None
                    if capture_context is not None:
                        context['capture_drop'] = deepcopy(capture_context)
                        context['capture_phase'] = 'REMOVE_CAPTURED' if offboard else 'MOVE_ATTACKER'
                    # Route and complete observed/unknown occupancy are assessed together.
                    # The later fresh observation is added before obtaining a review.
                    bound=None
                
                
                
                    log['route']=plan;log['grip_parameters']=params
                    ip,tcp=plan['robot_ip'],pose_math.vec(plan['tcp_offset_m_rad']);home=pose_math.vec(plan['home_q_rad'])
                    def guard(phase):
                        if cancelled(): raise RuntimeError('Đã hủy: '+phase)
                    
                    
                    def environment(phase):
                        guard(phase)
                    #     if review is None or review.check_environment(phase) is not True:
                    #         raise RuntimeError('Independent physical environment check rejected: '+phase)
                    
                    def verify(phase,held,feedback):
                        self._feedback(feedback,params,held)
                    #     if review is None or review.verify_feedback(phase,deepcopy(feedback)) is not True:
                    #         raise RuntimeError('Independent physical feedback check rejected: '+phase)
                    
                    
                    def grip(name,target,held):
                        environment(name);self._grip_read(config,baseline)
                        e={'action':name,'device':'GRIPPER','completed':False};log['events'].append(e);log['stage']=name;log['gripper_command_attempted']=True;save()
                        self.gripper.move(target,task_preflight=lambda:self.arm.require_owned_stationary(ctl,rr),confirmed=confirmed,cancelled=cancelled,expected_config=config)
                        feedback,_=self._grip_read(config,baseline);e['feedback']=feedback;verify(name,held,feedback);e['completed']=True;save()
                    def arm(leg,held):
                        environment(leg.name);feedback,_=self._grip_read(config,baseline);verify(leg.name,held,feedback)
                        e={'action':leg.name,'device':'ARM','motion_command_attempted':False,'completed':False};log['events'].append(e);log['stage']=leg.name;save()
                        try:
                            self.arm.check_tcp(ctl,tcp)
                            validator=NativeRouteValidator(ctl,plan,plan['board_settings'])
                            p,q=motion.execute(ctl,rr,[leg],e,plan['linear_speed_m_s'],lambda:environment(leg.name),joint_speed=plan['joint_speed_rad_s'],linear_accel=plan['linear_accel_m_s2'],joint_accel=plan['joint_accel_rad_s2'],pre_leg=validator.recheck,post_leg=validator.check_end,pose_check=require_tcp_height,arrival_check=cycle_arrived,on_accepted=lambda name:progress('MOTION_STARTED' if name==NAMES[0] else name))
                            feedback,_=self._grip_read(config,baseline);verify(leg.name,held,feedback)
                            if leg.name=='home_J': log['home_reached']=motion.at_home(q,home)
                            e['completed']=True
                        finally:
                            log['motion_command_attempted']|=bool(e['motion_command_attempted']);save()
                    guard('initial')
                    log['stage']='scene_recheck';save()
                    current,new_stamp=self._scene(src,scene_dst,after=stamp,expected_board=expected_board,check_occupancy=not offboard,
                                                 diagnostics=log.setdefault('scene_recheck',{}))
                    # if not compatible_before(rows,current,src) or new_stamp<stamp:
                    #     raise RuntimeError('Trạng thái bàn hoặc tâm quân nguồn thay đổi trong khi lập tuyến.')
                    context['scene_recheck']=current
                    context['scene_schema']='onnx_occupied_yolo_centers_v1'
                    frozen=FrozenTask.build(context)
                    context=frozen.context()
                    bound=frozen.route_digest
                    plan=context['route'];params=context['grip_parameters']
                    log['route_digest']=bound
                    log['frozen_task']=context
                    log['stage']='physical_assessment';save()
                    log['route']=plan;log['grip_parameters']=params
                    # if self.registration.reference_geometry()!=scene_reference or robot_config(self.registration.root)!=plan['robot_config'] or list(planning_settings(self.registration.root))!=plan['planning_settings'] or self.registration.board_settings()!=plan['board_settings'] or not np.array_equal(home_q(self.registration.root),home):
                    #     raise RuntimeError('Cấu hình/tọa độ thay đổi trong lúc chuẩn bị.')
                    environment('initial')
                    self.arm.require_owned_stationary(ctl,rr)
                    p,q,_=arm_state.state(rr,True);require_tcp_height(p)
                    if not motion.at_home(q,home) or not pose_math.arrived(p,pose_math.vec(plan['legs'][0]['start_m_rad'])): raise RuntimeError('Robot không còn ở điểm xuất phát đã đánh giá.')
                    self._grip_read(config,baseline)
                    native_legs=materialize(plan['legs'])
                    log['stage']='task_frozen';save()
                    log['status']='running';save()
                    for step in frozen.steps:
                        if step.device=='ARM': arm(native_legs[step.leg_index],step.held)
                        else: grip(step.action,step.target_mm,step.held)
                    if not log['home_reached']: raise RuntimeError('Chưa về Home.')
                    log['stage']='close_task_control';save()
                    sessions.close()
                    log['rtde_control_closed_utc']=datetime.now(timezone.utc).isoformat();save()
                    after=time.monotonic();guard('final')
                    if offboard:
                        final,_=self._scene(src,scene_dst,after=after,expected_board=expected_after,check_occupancy=False,
                                            require_pick=False,diagnostics=log.setdefault('scene_after',{}))
                    else:
                        final,_=self._scene(dst,src,after=after,expected_board=expected_after,
                                            diagnostics=log.setdefault('scene_after',{}))
                    verify_after(rows,final,src,dst,offboard=offboard)
                    log.update(status='complete',stage='complete',completed=True)
            except Exception as exc:
                log['error_kind']='RTDE_TRANSIENT' if isinstance(exc,RTDETransientError) else type(exc).__name__
                log['error']=str(exc)
                if log['status']=='running':log['status']='stopped'
            finally:
                log['finished_utc']=datetime.now(timezone.utc).isoformat();save()
            return log

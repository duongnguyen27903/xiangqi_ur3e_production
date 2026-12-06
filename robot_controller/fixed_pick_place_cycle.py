"""Fixed Base-Z cycle, independent of the former pick/place workflow.

The optional diagnostic and real request both compute a fresh native route.
An independent physical assessor must be integrated for real actuation; a
native path or a UI click is not evidence of loaded clearance or retention.
No old profile, review file, game bridge or shared lock is imported here.
"""
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
from threading import Lock
from uuid import uuid4
import math
import time
import numpy as np

from calibration_identity import digest
from calibration_store import write_mapping
from project_config import home_q, planning_settings, robot_config
from robot_controller import ur3e_driver as arm_state, motion_cycle as motion, pose_math, motion_settings
from robot_controller.adaptive_motion import NativePlanner, HEIGHTS, RouteRejected
from robot_controller.planning_context import survey_for
from robot_controller.proxy_geometry import ProxyModel
from robot_controller.route_plan import Leg
from robot_controller.work_height import FIXED_PICK_PLACE_Z_MM, require_tcp_height, height_report, cycle_arrived

CELLS = frozenset(f'{r}{c}' for r in 'ABCDEFGHIJ' for c in range(9))
NAMES = ('approach_source','lower_pick','lift_with_piece','transfer_with_piece','lower_place','lift_empty','home_J')
KINDS = ('J','L','L','L','L','L','J')
LOW = frozenset(('lower_pick','lift_with_piece','lower_place','lift_empty'))


def grip_parameters(open_mm, close_mm, hold_mm, release_mm):
    try: vals = [float(v) for v in (open_mm, close_mm, hold_mm, release_mm)]
    except (TypeError,ValueError): raise ValueError('Nhập đủ bốn thông số SUSGRIP đã đo.') from None
    if not all(math.isfinite(v) and v.is_integer() and 0 <= v <= 130 for v in vals):
        raise ValueError('Thông số độ mở phải là số nguyên hợp lệ theo phạm vi danh định.')
    op, cl, hold, release = map(int, vals)
    if not cl < hold < op or abs(release-op)>1:
        raise ValueError('Độ mở giữ/thả phải phù hợp thông số đã thử thực tế.')
    return dict(open_mm=op, close_mm=cl, hold_mm=hold, release_mm=release)


def registration_digest(reg):
    # Live camera visibility changes while the arm occludes the board.
    # Bind calibration rather than transient camera status.
    return digest({k:reg[k] for k in ('registration_id','calibration_ids','cells')})


def same_board(expected, observed):
    return set(expected)==set(observed) and all(expected[c][0]==observed[c][0] and np.linalg.norm(np.array(expected[c][1])-np.array(observed[c][1]))<=1.0 for c in expected)


class FixedPickPlaceCycle:
    def __init__(self, registration, arm, gripper, snapshot_provider, *, physical_assessor=None):
        self.registration, self.arm, self.gripper = registration, arm, gripper
        self.snapshot_provider = snapshot_provider
        self.physical_assessor = physical_assessor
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

    def _context(self, src, dst):
        if src not in CELLS or dst not in CELLS or src == dst:
            raise ValueError('Chọn hai ô khác nhau trên bàn cờ.')
        reg = self.registration.load()
        cells = {row['cell']: pose_math.vec(row['reference_tcp_pose_m_rad']).copy() for row in reg['cells']}
        if set(cells) != CELLS:
            raise ValueError('Thiếu tọa độ bàn cờ.')
        pick, place = cells[src].copy(), cells[dst].copy()
        pick[2] = place[2] = FIXED_PICK_PLACE_Z_MM/1000
        for p in (pick, place): require_tcp_height(p)
        root = self.registration.root
        cfg = self.arm.direct_config_status()
        return reg, cells, pick, place, home_q(root), cfg, self.registration.board_settings(), planning_settings(root)

    def _scene(self, src, dst, registration_id, after=None):
        snap = deepcopy(self.snapshot_provider(src,dst) if after is None else self.snapshot_provider(src,dst,after=after))
        if not isinstance(snap,dict) or snap.get('error') or snap.get('mapping_blocked'):
            raise RuntimeError('Không có quan sát bàn cờ hợp lệ.')
        stamp = float(snap['captured_monotonic'])
        if not math.isfinite(stamp) or not 0 <= time.monotonic()-stamp <= 5 or (after is not None and stamp<=after):
            raise RuntimeError('Quan sát bàn cờ không còn mới.')
        if snap.get('registration_id')!=registration_id or snap.get('source_status')!='unique' or snap.get('source',{}).get('cell')!=src or snap.get('destination',{}).get('cell')!=dst or snap.get('unassigned') or snap.get('destination_detected_pieces'):
            raise RuntimeError('Nguồn, đích hoặc ánh xạ không hợp lệ.')
        rows = {}
        for item in snap['candidates']:
            cell, piece = item['cell'], item['piece']; xyz = np.asarray(item['reference_xyz_mm'],float)
            if cell not in CELLS or cell in rows or not isinstance(piece,str) or not piece or item.get('ambiguous') is not False or xyz.shape!=(3,) or not np.isfinite(xyz).all():
                raise ValueError('Quan sát quân không rõ ràng.')
            rows[cell] = (piece, xyz[:2].tolist())
        if src not in rows or dst in rows: raise ValueError('Nguồn phải có quân, đích trống.')
        return rows, stamp

    def _plan(self, src, dst):
        reg,cells,pick,place,home,cfg,board,settings = self._context(src,dst)
        ip, tcp = cfg['robot_ip'], pose_math.vec(cfg['expected_tcp_offset_m_rad'])
        preferred, margin = settings
        if not math.isfinite(preferred) or not math.isfinite(margin) or margin<=0:
            raise ValueError('Thông số lập tuyến không hợp lệ.')
        try:
            survey,nodes,_ = survey_for(self.registration.root,reg['registration_id'],tcp,ip,cells)
        except RouteRejected:
            survey,nodes = {'seeds':[]},{}  # survey is a seed cache, not permission
        def seeds(cell,h):
            return [x.q for x in nodes.get((cell,h),[])] + [np.array(s['q_rad']) for s in survey.get('seeds',[])]
        attempts=[]
        with self.arm.receive(ip) as rr:
            start,q,_=arm_state.state(rr,True)
            require_tcp_height(start)
            if not motion.at_home(q,home): raise RuntimeError('Robot phải ở Home trước khi lập tuyến.')
            with self.arm.control(ip) as ctl:
                self.arm.check_tcp(ctl,tcp)
                for h in sorted({float(preferred),*[float(x) for x in HEIGHTS if x<=preferred]},reverse=True):
                    z=(float(board['contact_z_mm'])+h)/1000
                    if z<=max(pick[2],place[2],(board['contact_z_mm']+board['piece_height_mm'])/1000): continue
                    for rank in range(3):
                        try:
                            pl=NativePlanner(ctl,start,q,home,z,ProxyModel(board['contact_z_mm']/1000,board['piece_height_mm']/1000),seeds,margin_mm=margin,joint_rank=rank)
                            a,b=pick.copy(),place.copy();a[2]=b[2]=z
                            # Low-Z paths are native-query diagnostics, not empty-tool
                            # proxy clearance or physical approval. Keep their samples.
                            def low(name,target):
                                nq,qs=pl.linear_samples(pl.pos,target,pl.q)
                                gap,reason=min((pl.model.check(x) for x in qs),key=lambda x:x[0])
                                leg=Leg(name,'L',target.copy(),nq.copy())
                                leg.start_pose=pl.pos.copy();leg.start_q=pl.q.copy();leg.samples=qs
                                leg.gap_mm=gap*1000;leg.closest_pair=reason
                                pl.legs.append(leg);pl.pos=target.copy();pl.q=nq.copy()
                            pl.joint(NAMES[0],a,src,h);low(NAMES[1],pick);low(NAMES[2],a)
                            pl.linear(NAMES[3],b);low(NAMES[4],place);low(NAMES[5],b);pl.return_home()
                            if tuple(x.name for x in pl.legs)!=NAMES or tuple(x.kind for x in pl.legs)!=KINDS:
                                raise RouteRejected('Tuyến thiếu chặng hoặc không đúng thứ tự.')
                            rows=pl.report()
                            if not all(height_report(row)['height_condition_met'] for row in rows):
                                raise RouteRejected('Mẫu TCP dưới giới hạn ứng dụng.')
                            after,aq,_=arm_state.state(rr,True)
                            if not pose_math.arrived(after,start) or np.max(abs(aq-q))>.005: raise RuntimeError('Robot đổi pose trong khi lập tuyến.')
                            if self.registration.load()['registration_id']!=reg['registration_id']: raise RuntimeError('Ánh xạ thay đổi.')
                            payload={'source':src,'destination':dst,'work_z_mm':FIXED_PICK_PLACE_Z_MM,'release_lift_mm':0.0,
                                     'registration_id':reg['registration_id'],'registration_digest':registration_digest(reg),'robot_config_digest':digest(robot_config(self.registration.root)),
                                     'home_q_rad':home.tolist(),'tcp_offset_m_rad':tcp.tolist(),'robot_ip':ip,
                                     'linear_speed_m_s':motion_settings.SPEED,'joint_speed_rad_s':.15,'linear_accel_m_s2':.03,'joint_accel_rad_s2':.2,
                                     'planning_settings':list(settings),'transit_z_mm':z*1000,'legs':rows}
                            return pl,payload
                        except RouteRejected as exc: attempts.append(str(exc))
        raise RuntimeError('Không lập được tuyến native: '+ '; '.join(attempts[-5:]))

    def preview(self, src, dst):
        with self._admit():
            _,plan=self._plan(src,dst)
            return {'stage':'preview_ready','route':plan,'motion_authorized':False,'real_collision_validated':False,'motion_command_attempted':False,'gripper_command_attempted':False}

    def _grip_read(self, config, baseline=None):
        if self.gripper.config!=config or self.gripper.uncertain: raise RuntimeError('Phiên SUSGRIP thay đổi hoặc chưa rõ phản hồi.')
        info=self.gripper.inspect(wait_for_io=True); s=info['status']; m=info['motion']
        if not (info['verified'] is True and info['normal_mode'] is True and s['ready'] is True and s['moving'] is False and s['emcy'] is False and s['error']==0 and math.isfinite(float(s['position_mm']))):
            raise RuntimeError('SUSGRIP không sẵn sàng hoặc lỗi.')
        current={'connection':list(info['connection']),'firmware':list(info['firmware']),'offset_mm':info['offset_mm'],'speed_mm_s':m['speed_mm_s'],'force_percent':m['force_percent'],'limits_mm':list(info['limits_mm'])}
        if baseline is not None and current!=baseline: raise RuntimeError('Thông số SUSGRIP thay đổi.')
        return info,current

    @staticmethod
    def _feedback(info, params, held):
        s=info['status']; pos=float(s['position_mm']); code=s['object_code']; state=s['object_state'];target=info['motion']['target_mm']
        if held:
            ok=(target==params['close_mm'] and code in (1,241) and state=={1:'CLOSING_CONTACT',241:'CLOSING_FULL_FORCE'}[code] and params['close_mm']<pos<params['open_mm'] and abs(pos-params['hold_mm'])<=1)
        else:
            ok=(target==params['open_mm'] and code==0 and state=='NONE' and abs(pos-params['open_mm'])<=1 and abs(pos-params['release_mm'])<=1)
        if not ok: raise RuntimeError('Phản hồi giữ/thả không khớp; không phát bước tiếp theo.')

    def execute(self, src, dst, *, confirmed, publishing=False, params, cancelled=lambda:False):
        """A new request does not depend on any previous preview or stored route.

        physical_assessor is the integrator's independent assessment interface.
        It receives the exact newly generated route, scene and hardware settings,
        and must return an object bound to that digest, with check_environment
        and verify_feedback methods. No default approval or UI substitution.
        """
        with self._admit():
            log={'cycle_id':uuid4().hex,'source':src,'destination':dst,'executor':'fixed_pick_place_cycle','work_z_mm':FIXED_PICK_PLACE_Z_MM,'release_lift_mm':0.0,'stage':'preflight','status':'blocked','events':[],'completed':False,'home_reached':False,'motion_command_attempted':False,'gripper_command_attempted':False,'started_utc':datetime.now(timezone.utc).isoformat()}
            path=self.directory/(log['cycle_id']+'.json')
            def save(): write_mapping(path,log)
            try:
                if cancelled(): raise RuntimeError('Đã hủy yêu cầu.')
                if not confirmed: raise RuntimeError('Chưa xác nhận giám sát và bố trí thật.')
                if publishing: raise RuntimeError('Tắt gửi trạng thái game khi chạy thủ công.')
                if not callable(self.physical_assessor):
                    raise RuntimeError('Chưa tích hợp đánh giá độc lập tuyến mang quân thật. Không cần hồ sơ tuyến cũ; chưa phát lệnh.')
                params=grip_parameters(**params)
                flags=robot_config(self.registration.root)['safety']
                if any(flags.get(k) is not True for k in ('enable_motion','tcp_payload_verified','collision_review_verified')): raise RuntimeError('Cấu hình motion/TCP/payload/collision chưa xác minh.')
                config=self.gripper.config
                if not config or config[0]!='hardware': raise RuntimeError('Cần SUSGRIP thật.')
                info,baseline=self._grip_read(config)
                if info['status']['object_code']!=0 or info['status']['object_state']!='NONE': raise RuntimeError('Tay gắp chưa rỗng.')
                if not all(baseline['limits_mm'][0]<=params[k]<=baseline['limits_mm'][1] for k in params): raise ValueError('Độ mở ngoài giới hạn phiên.')
                pl,plan=self._plan(src,dst)
                rows,stamp=self._scene(src,dst,plan['registration_id'])
                camera=self.registration.camera_status()
                if camera['reasons']: raise RuntimeError('; '.join(camera['reasons']))
                context={'route':plan,'scene':rows,'gripper':baseline,'grip_parameters':params}
                bound=digest(context);review=self.physical_assessor(deepcopy(context))
                if getattr(review,'route_digest',None)!=bound or not callable(getattr(review,'check_environment',None)) or not callable(getattr(review,'verify_feedback',None)):
                    raise RuntimeError('Chưa có đánh giá độc lập khớp tuyến thực.')
                log['route_digest']=bound;log['route']=plan;log['grip_parameters']=params
                ip,tcp=plan['robot_ip'],pose_math.vec(plan['tcp_offset_m_rad']);home=pose_math.vec(plan['home_q_rad'])
                def guard(phase):
                    if cancelled(): raise RuntimeError('Đã hủy: '+phase)
                    if registration_digest(self.registration.load())!=plan['registration_digest'] or digest(robot_config(self.registration.root))!=plan['robot_config_digest'] or list(planning_settings(self.registration.root))!=plan['planning_settings'] or not np.array_equal(home_q(self.registration.root),home) or self.arm.direct_config_status()['robot_ip']!=ip or not np.array_equal(pose_math.vec(self.arm.direct_config_status()['expected_tcp_offset_m_rad']),tcp) or digest(context)!=bound or digest(pl.report())!=digest(plan['legs']): raise RuntimeError('Tuyến/cấu hình thay đổi.')
                    if review.check_environment(phase) is not True: raise RuntimeError('Điều kiện vật lý không còn phù hợp: '+phase)
                def verify(phase,held,feedback):
                    self._feedback(feedback,params,held)
                    if review.verify_feedback(phase,deepcopy(feedback)) is not True: raise RuntimeError('Đánh giá phản hồi không đạt: '+phase)
                def grip(name,target,held):
                    guard(name);self._grip_read(config,baseline)
                    e={'action':name,'device':'GRIPPER','completed':False};log['events'].append(e);log['stage']=name;log['gripper_command_attempted']=True;save()
                    self.gripper.move(target,task_preflight=self.arm.require_stationary,confirmed=confirmed,publishing=publishing,cancelled=cancelled,expected_config=config)
                    feedback,_=self._grip_read(config,baseline);e['feedback']=feedback;verify(name,held,feedback);e['completed']=True;save()
                def arm(leg,held):
                    guard(leg.name);feedback,_=self._grip_read(config,baseline);verify(leg.name,held,feedback)
                    e={'action':leg.name,'device':'ARM','motion_command_attempted':False,'completed':False};log['events'].append(e);log['stage']=leg.name;save()
                    try:
                        with self.arm.receive(ip) as rr:
                            with self.arm.control(ip) as ctl:
                                self.arm.check_tcp(ctl,tcp);pl.ctl=ctl
                                def recheck(p,q,l):
                                    if l.name not in LOW: pl.recheck(p,q,l);return
                                    if not pose_math.arrived(p,l.start_pose) or np.max(abs(q-l.start_q))>.02: raise RuntimeError('Điểm bắt đầu chặng thấp thay đổi.')
                                    end,_=pl.linear_samples(p,l.pose,q)
                                    if np.max(abs(end-l.q))>.02: raise RuntimeError('Nhánh IK thay đổi.')
                                p,q=motion.execute(ctl,rr,[leg],e,motion_settings.SPEED,lambda:guard(leg.name),joint_speed=.15,linear_accel=.03,joint_accel=.2,pre_leg=recheck,post_leg=pl.check_end,pose_check=require_tcp_height,arrival_check=cycle_arrived)
                        feedback,_=self._grip_read(config,baseline);verify(leg.name,held,feedback)
                        if leg.name=='home_J': log['home_reached']=motion.at_home(q,home)
                        e['completed']=True
                    finally:
                        log['motion_command_attempted']|=bool(e['motion_command_attempted']);save()
                guard('initial')
                current,new_stamp=self._scene(src,dst,plan['registration_id'])
                if not same_board(rows,current) or new_stamp<stamp: raise RuntimeError('Bàn thay đổi sau đánh giá tuyến.')
                camera=self.registration.camera_status()
                if camera['reasons']: raise RuntimeError('; '.join(camera['reasons']))
                with self.arm.receive(ip) as rr:
                    p,q,_=arm_state.state(rr,True);require_tcp_height(p)
                    if not motion.at_home(q,home) or not pose_math.arrived(p,pl.legs[0].start_pose): raise RuntimeError('Robot không còn ở điểm xuất phát đã đánh giá.')
                self._grip_read(config,baseline)
                log['status']='running';save()
                grip('open_empty',params['open_mm'],False)
                for leg in pl.legs[:2]: arm(leg,False)
                grip('close_pick',params['close_mm'],True)
                for leg in pl.legs[2:5]: arm(leg,True)
                grip('open_place',params['open_mm'],False)
                for leg in pl.legs[5:]: arm(leg,False)
                if not log['home_reached']: raise RuntimeError('Chưa về Home.')
                after=time.monotonic();guard('final');final,_=self._scene(dst,src,plan['registration_id'],after=after)
                if set(final)!=(set(rows)-{src})|{dst} or final[dst][0]!=rows[src][0] or any(final[c][0]!=rows[c][0] or np.linalg.norm(np.array(final[c][1])-np.array(rows[c][1]))>1.0 for c in rows if c!=src): raise RuntimeError('Bàn sau chu trình không khớp.')
                log.update(status='complete',stage='complete',completed=True)
            except Exception as exc:
                log['error']=str(exc)
                if log['status']=='running':log['status']='stopped'
            finally:
                log['finished_utc']=datetime.now(timezone.utc).isoformat();save()
            return log

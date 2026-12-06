"""Supervised grasp teaching and native-query-only pick/place preview.
No motion command or gripper register write is exposed by this module.
Exact taught work poses are never silently lowered/raised to find IK.
Placement uses the explicit application release offset; stored teaching is unchanged.
"""
import json
import time
from datetime import datetime, timezone
import numpy as np
from vision.fixed_camera import atomic_json, CELLS
from vision.contact_reference import contact_z_mm
from robot_controller.work_height import reference_report, require_tcp_height, release_target, RELEASE_LIFT_MM, FIXED_PICK_PLACE_Z_MM
from robot_controller.phase_geometry import diagnose_phase
from vision.project_datum import project_datum, reference_z_mm
from robot_controller import ur3e_driver as motion
from robot_controller import pose_math
from robot_controller import kinematics as cycle
from robot_controller.route_plan import Leg, RouteCandidate
from robot_controller.planning_context import planning_context
from robot_controller.adaptive_motion import NativePlanner, HEIGHTS, RouteRejected
from robot_controller.proxy_geometry import ProxyModel
from robot_controller.alternative_preview import AlternativePlanner, SearchBudget
from robot_controller.precision_model import PrecisionModel, PROFILE, scene_from_snapshot, Piece, nominal_held_center
from calibration_identity import (digest, profile_mismatches, verify_profile_scopes,
                                  historical_preview, profile_scopes, rebind_saved_profile)
from robot_controller.piece_spec import PIECE_DIAMETER_MM
from project_config import home_q, planning_settings
from calibration_store import load_profile, save_profile, read_mapping, validate_profile


class PickPlace:
    def __init__(self, registration, driver, board_test=None, gripper=None):
        if gripper is None: raise ValueError("A gripper session is required")
        self.reg, self.driver, self.board, self.grip = registration, driver, board_test, gripper
        self.directory = registration.root / 'calibration_v7/pick_place'
        self.path = self.directory / 'taught.json'

    def context(self):
        reg = self.reg.load()
        cfg = self.driver.direct_config_status()
        return reg, {'registration_id':reg['registration_id'], 'robot_ip':cfg['robot_ip'],
                     'expected_tcp_offset_m_rad':list(cfg['expected_tcp_offset_m_rad'])}

    def _stored_profile(self, key):
        return load_profile(self.path, key)

    def _strict_profile(self, reg, key, data):
        mismatches = profile_mismatches(data, key)
        if mismatches:
            raise ValueError('Hiệu chuẩn gắp không khớp: ' + ', '.join(mismatches) +
                             '. Nếu bố trí không đổi, dùng lại hồ sơ đã lưu trong mục dạy pose; nếu khác, cần dạy lại.')
        verify_profile_scopes(reg, key, data)
        return data

    def load(self):
        """Strict physical profile; never accepts a historical preview view."""
        reg, key = self.context()
        return self._strict_profile(reg, key, self._stored_profile(key))

    def profile_status(self):
        """Read-only, independent of game and motion; never rewrites a profile."""
        result = {'saved_registration_id': None, 'active_registration_id': None,
                  'mismatches': None, 'sample_roles': [], 'strict_valid': False,
                  'reuse_evidence_available': False, 'reasons': []}
        data = None
        try:
            data = validate_profile(read_mapping(self.path))
            result['saved_registration_id'] = data['registration_id']
            result['sample_roles'] = sorted(data['samples'])
        except FileNotFoundError:
            result['reasons'].append('Chưa có hồ sơ taught.json.')
        except Exception as exc:
            result['reasons'].append('Hồ sơ đã lưu: '+str(exc))
        try:
            reg, key = self.context()
            result['active_registration_id'] = key['registration_id']
        except Exception as exc:
            result['reasons'].append('Hiệu chuẩn hiện tại: '+str(exc))
            return result
        if data is None:
            return result
        result['mismatches'] = profile_mismatches(data, key)
        try:
            self._strict_profile(reg, key, data)
            result['strict_valid'] = True
        except Exception as exc:
            result['reasons'].append(str(exc))
        if set(data['samples']) != {'pick', 'place'}:
            result['reasons'].append('Chưa có đủ mẫu gắp và đặt cùng registration.')
        if result['mismatches'] == ['registration_id'] and set(data['samples']) == {'pick', 'place'}:
            try:
                view = self.load_preview(context=(reg, key))
                result['reuse_evidence_available'] = bool(view.get('preview_compatibility'))
            except Exception as exc:
                result['reuse_error'] = str(exc)
        return result

    def load_preview(self, *, context=None):
        """Historical data view for preview only. No change to stored samples."""
        reg, key = self.context() if context is None else context
        data = self._stored_profile(key)
        mismatches = profile_mismatches(data, key)
        if not mismatches:
            verify_profile_scopes(reg, key, data)
            return data
        if mismatches != ['registration_id']:
            raise ValueError('Không khớp hồ sơ gắp: ' + ', '.join(mismatches) + '. Không dùng mẫu cũ.')
        try:
            binding = read_mapping(self.reg.binding)
            old = old_binding = None
            if 'calibration_ids' not in data:
                old, old_binding = self.reg.historical_pair(data['registration_id'], reg, binding)
            return historical_preview(data, reg, key, binding, old, old_binding)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            raise ValueError('Không đủ bằng chứng dùng mẫu cũ để xem trước: ' + str(exc) +
                             '. Giữ dữ liệu gốc; cần xác minh hiệu chuẩn.') from exc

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
        from susgrip_control.controller import integer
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

    @staticmethod
    def targets(reg,data,src,dst,*,fixed_z=False):
        if src not in CELLS or dst not in CELLS or src==dst: raise ValueError('Chọn hai ô khác nhau.')
        if set(data['samples'])!={'pick','place'}:raise ValueError('Cần ghi đủ pose gắp và đặt.')
        cells={r['cell']:pose_math.vec(r['reference_tcp_pose_m_rad']) for r in reg['cells']}
        targets=[]
        for role,cell in [('pick',src),('place',dst)]:
            s=data['samples'][role]; p=cells[cell].copy()
            measured=reg.get('measured_contact_reference')
            if fixed_z:
                p[2]=FIXED_PICK_PLACE_Z_MM/1000
            elif measured is not None:
                # Preserve taught absolute Z; transfer only the measured contact slope.
                taught=pose_math.vec(s['tcp_m_rad'])
                delta=contact_z_mm(measured,p[:2]*1000)-contact_z_mm(measured,cells[s['cell']][:2]*1000)
                p[2]=taught[2]+delta/1000
            else:
                p[2]+=float(s['offset_xyz_mm'][2])/1000
            p[3:]=pose_math.vec(s['tcp_m_rad'])[3:]
            if role=='place' and not fixed_z: p=release_target(p)
            if fixed_z: require_tcp_height(p)
            targets.append(p)
        return targets

    def preview(self,src,dst,confirmed,snapshot=None,diameter_mm=PIECE_DIAMETER_MM,use_yolo_xy=False,*,fixed_z=False):
        if not confirmed: raise ValueError('Xác nhận nguồn có quân, đích trống và robot đã về Home; chỉ lập tuyến.')
        return self._plan(src,dst,snapshot,diameter_mm,use_yolo_xy,strict_candidate=False,fixed_z=fixed_z)

    def plan_candidate(self,src,dst,confirmed,snapshot,diameter_mm=PIECE_DIAMETER_MM,use_yolo_xy=False):
        """Return (RouteCandidate, preview log) for a trusted reviewer, not execution.

        Uses the same planner and current strict profile; no historical profile,
        saved preview JSON, or absent occupancy snapshot accepted. Caller must
        obtain fresh scene evidence and arrange resource ownership. No new writes
        to robot/gripper. Check device feedback; the preview grants no motion authority.
        """
        if snapshot is None: raise ValueError('Candidate requires current occupancy snapshot')
        if not confirmed: raise ValueError('Xác nhận nguồn có quân, đích trống và robot đã về Home; chỉ lập tuyến.')
        return self._plan(src,dst,snapshot,diameter_mm,use_yolo_xy,strict_candidate=True)

    def _plan(self,src,dst,snapshot,diameter_mm,use_yolo_xy,*,strict_candidate,fixed_z=False):
        self.grip.require_empty_idle_feedback()
        reg,key=self.context()
        data=self.load() if (strict_candidate or fixed_z) else self.load_preview(context=(reg,key))
        a,b=self.targets(reg,data,src,dst,fixed_z=True) if fixed_z else self.targets(reg,data,src,dst)
        # A prior empty-tool survey is a seed cache, not a prerequisite for a
        # read-only pick/place query. No change to the actual motion admission path.
        try:
            identity,cells,board,survey,nodes,survey_source,_=planning_context(self.reg,src,key['expected_tcp_offset_m_rad'],key['robot_ip'])
            survey_note='matching survey used as IK seeds'
        except RouteRejected as exc:
            identity=reg['registration_id']; cells={r['cell']:r['reference_tcp_pose_m_rad'] for r in reg['cells']}
            board=self.reg.board_settings(); survey={'seeds':[]}; nodes={}; survey_source=None
            survey_note='Native query only; matching survey unavailable: '+str(exc)
        datum=reference_z_mm()
        height_policy=reference_report(datum,board['contact_z_mm']+board['piece_height_mm'])
        if strict_candidate:
            require_tcp_height(a); require_tcp_height(b)
        if identity!=key['registration_id']: raise ValueError('Registration changed')
        diameter_mm=float(diameter_mm)
        if not np.isfinite(diameter_mm) or not 0<diameter_mm<=100:raise ValueError('Đường kính quân không hợp lệ.')
        pieces,scene=scene_from_snapshot(snapshot,identity,diameter_mm,board['piece_height_mm'])
        if snapshot is not None:
            if snapshot.get('source_status')!='unique' or not any(p.cell==src for p in pieces):raise ValueError('YOLO chưa thấy đúng một quân nguồn.')
            if any(p.cell==dst for p in pieces):raise ValueError('Ô đích có quân; chưa hỗ trợ ăn quân.')
        if use_yolo_xy:
            if snapshot is None:raise ValueError('Cần ảnh YOLO mới để hiệu chỉnh XY.')
            a[:2]=next(p.xy for p in pieces if p.cell==src)
        home=home_q(self.reg.root); preferred,margin=planning_settings(self.reg.root)
        def seeds(cell,h):
            return [np.array(s['q_rad']) for s in data['samples'].values()]+[x.q for x in nodes.get((cell,h),[])]+[np.array(s['q_rad']) for s in survey.get('seeds',[])]
        log={'cell':src,'destination':dst,'stage':'preview','dry_run':True,'motion_authorized':False,
             'motion_command_attempted':False,'gripper_actuated':False,'real_collision_validated':False,
             'pick_pose_m_rad':a.tolist(),'place_pose_m_rad':b.tolist(),'release_lift_mm':0.0 if fixed_z else RELEASE_LIFT_MM,
             'taught_place_reference_z_mm':float(data['samples']['place']['tcp_m_rad'][2]*1000) if fixed_z else float(b[2]*1000-RELEASE_LIFT_MM),'device':data['device'],'attempts':[],
             'registration_id':identity,'taught_digest':digest(data),'piece_diameter_mm':diameter_mm,
             'proxy_review_margin_mm':margin, 'survey_source':survey_source, 'survey_note':survey_note,
             'candidate_transit_reference_z_mm':datum, 'candidate_transit_policy':'project TCP datum + selected height; query only',
             'measured_contact_reference':reg.get('measured_contact_reference'),
             'project_datum':project_datum(),
             'piece_height_mm':board['piece_height_mm'],
             'piece_dimensions_source':'operator measured nominal set; verify variation',
             'work_z_policy':'fixed_base_5.75_mm' if fixed_z else ('taught absolute Z + measured P1-P4 slope' if reg.get('measured_contact_reference') is not None else 'legacy flat reference (no measured contact metadata)'),
             'legacy_proxy_plane_mm':board['contact_z_mm']+board['piece_height_mm'],
             'notice':'Native IK and estimated empty-tool screening only; low grasp poses and loaded geometry require validation. No execution.',
             'xy_policy':'YOLO snapshot XY preview only' if use_yolo_xy else 'nominal grid center', 'scene':scene,'geometry_profile':{**PROFILE,'held_piece_model':'upright source cylinder; rigid grasp transform','held_transform_basis':'unverified support plane and source pose, with separate nominal FK anchor'}}
        # Report both references; do not silently replace the measured plane,
        # rewrite the taught poses, or grant contact permission.
        measured=reg.get('measured_contact_reference')
        comparison={}
        for role,p in (('pick',a),('place',b)):
            z_mm=float(p[2]*1000)
            measured_z=None if measured is None else contact_z_mm(measured,p[:2]*1000)
            comparison[role]={'target_tcp_z_mm':z_mm,'nominal_plane_z_mm':float(board['contact_z_mm']),
                              'delta_nominal_mm':z_mm-float(board['contact_z_mm']),
                              'measured_plane_z_mm':measured_z,
                              'delta_measured_mm':None if measured_z is None else z_mm-measured_z}
        log['contact_plane_comparison']={'endpoints':comparison,'physical_surface_validated':False,
                                         'motion_authorized':False}
        log['working_height_policy']=height_policy
        log['contact_plane_comparison']['measured_reference_scope']=height_policy['p1_p4_scope']
        if 'preview_compatibility' in data:
            log['preview_compatibility'] = data['preview_compatibility']
        with self.driver.receive(key['robot_ip']) as rr:
            pos,q,_=motion.state(rr,True)
            if not cycle.at_home(q,home):raise ValueError('Về Home bằng mục Robot trước khi lập tuyến gắp đặt.')
            with self.driver.control(key['robot_ip']) as ctl:
                self.driver.check_tcp(ctl,np.array(key['expected_tcp_offset_m_rad']))
                # Exact low endpoints and vertical paths are checked natively, separately from
                # empty-tool hover proxy. We do not relax proxy floor or authorize contact.
                alternate_deadline=None
                for h in sorted({float(preferred),*[float(x) for x in HEIGHTS if x<=preferred]},reverse=True):
                    z=(datum+h)/1000
                    if z<=max(a[2],b[2],(board['contact_z_mm']+board['piece_height_mm'])/1000):continue
                    for rank in range(3):
                        try:
                            pl=NativePlanner(ctl,pos,q,home,z,ProxyModel(board['contact_z_mm']/1000,board['piece_height_mm']/1000),seeds,margin_mm=margin,joint_rank=rank)
                            ah=a.copy(); ah[2]=z; bh=b.copy(); bh[2]=z
                            pl.joint('approach_source',ah,src,h)
                            # Use same native branch for the descent and retrace to hover.
                            # These segments are visualization only, not empty-tool proxy-certified.
                            def vertical_preview(name,target):
                                nq,qs=pl.linear_samples(pl.pos,target,pl.q)
                                gap,reason=min((pl.model.check(x) for x in qs),key=lambda x:x[0])
                                leg=Leg(name,'L',target.copy(),nq.copy())
                                leg.samples=qs;leg.start_q=pl.q.copy();leg.start_pose=pl.pos.copy();leg.gap_mm=gap*1000;leg.closest_pair=reason
                                pl.legs.append(leg);pl.q=nq.copy();pl.pos=target.copy()
                            vertical_preview('lower_pick',a); vertical_preview('lift_with_piece',ah)
                            try:pl.linear('transfer_with_piece',bh)
                            except RouteRejected as transfer_error:
                                # Research preview only: same legacy threshold, native joint checks,
                                # exact taught pick/place poses; diagnose carried geometry below.
                                log['attempts'].append({'height_mm':h,'rank':rank,'reason':str(transfer_error),'method':'MoveL'})
                                if alternate_deadline is None:alternate_deadline=time.monotonic()+12.
                                for use_rrt in (False,True):
                                    if time.monotonic()>alternate_deadline:raise SearchBudget('Alternate transfer preview budget exhausted')
                                    alt=AlternativePlanner(ctl,pl.pos,pl.q,home,z,pl.model,seeds,margin_mm=margin,deadline=alternate_deadline,allow_rrt=use_rrt)
                                    alt.legs=list(pl.legs)
                                    try:
                                        alt.transfer_preview('transfer_with_piece',bh,dst,h)
                                        pl=alt;break
                                    except RouteRejected as e:
                                        log['attempts'].append({'height_mm':h,'rank':rank,'reason':str(e),'method':'RRT-Connect' if use_rrt else 'multi-IK joint preview'})
                                else:raise transfer_error
                            vertical_preview('lower_place',b);vertical_preview('lift_empty',bh)
                            NativePlanner.return_home(pl)  # keep existing Home preview and sequence name
                            after,aq,_=motion.state(rr,True)
                            if not pose_math.arrived(after,pos) or np.max(abs(aq-q))>.005:raise RuntimeError('Robot moved during preview')
                            route=pl.report()
                            # Separate diagnostics per phase. Keep original native/hover route search
                            # and never promote any diagnostic candidate to a runnable plan.
                            held=next((p for p in pieces if p.cell==src),None)
                            if held is None:
                                held=Piece(src,tuple(a[:2]),float(diameter_mm)/2000,board['piece_height_mm']/1000)
                            closed=data['samples']['pick']['position_mm']
                            log['held_geometry_nominal']={'shape':'cylinder','radius_mm':held.radius*1000,
                                'height_mm':held.height*1000,'center_tcp_mm':(nominal_held_center(held.height)*1000).tolist(),
                                'basis':'Operator-declared TCP at bottom of upright piece; not measured grasp transform',
                                'validated':False,'motion_authorized':False}
                            log['held_geometry_nominal']['basis']='Reference dimensions only; active grasp transform is upright at source, see phase_clearance'
                            log['held_geometry_nominal']['used_for_phase_geometry']=False
                            opened=data['device']['open_mm']
                            for r in route:
                                name=r['name']; carrying=name in ('lift_with_piece','transfer_with_piece','lower_place')
                                released=name in ('lift_empty','home_J')
                                obstacles=list(pieces)
                                if released:
                                    obstacles=[p for p in pieces if p.cell!=src]+[Piece(dst,tuple(b[:2]),held.radius,held.height)]
                                elif not carrying and not any(p.cell==src for p in obstacles):
                                    obstacles.append(held)
                                contact_endpoint={'lower_pick':'source_end','lift_with_piece':'source_start',
                                    'lower_place':'destination_end','lift_empty':'destination_start'}.get(name)

                                if released:
                                    observed=PrecisionModel(board['contact_z_mm']/1000,board['piece_height_mm']/1000,obstacles,data['samples']['place']['position_mm'])
                                    r['observed_release_opening_hypothesis']=observed.diagnose(r['sampled_q_rad'],contact_endpoint=contact_endpoint)
                                r['geometry_phase']={'carrying':carrying,'released':released,
                                    'low_z_transition':name in ('lower_pick','lift_with_piece','lower_place','lift_empty'),
                                    'contact_endpoint':{'lower_pick':'source_end','lift_with_piece':'source_start',
                                        'lower_place':'destination_end','lift_empty':'destination_start'}.get(name),
                                    'legacy_proxy_plane_scope':'transit screening; low-Z values diagnostic only',
                                    'contact_exemption_applied':False}
                                r['phase_clearance']=diagnose_phase(r,work_z_mm=datum,pieces=pieces,held=held,pick=a,place=b,src=src,dst=dst,open_mm=opened,observed_grasp_mm=closed,observed_release_mm=data['samples']['place']['position_mm'],grasp_q=route[1]['target_q_rad'])
                                r['precision_geometry']=r['phase_clearance']['working_plane_comparison']
                                if carrying:
                                    r['held_offset_hypothesis']=r['phase_clearance']['lower_plane_hypothesis']
                                r['geometry_note']='Upright source cylinder with rigid grasp transform; support plane, jaw sweep and accessories unverified. Working-plane comparison is reference only.'
                            for r in route:
                                r['screening_scope']='native IK + diagnostic proxy only' if r['name'] in ('lower_pick','lift_with_piece','lower_place','lift_empty') else 'native + empty-tool proxy only'
                                r['motion_authorized']=False
                            log.update(stage='preview_ready',transit_z_add_mm=h,transit_tcp_z_mm=z*1000,planned_route=route,
                                alternate_transfer_preview=any(r['type']=='PREVIEW_J_PATH' for r in route),
                                sequence=[{'action':'gripper_open','mm':data['device']['open_mm']},
                                    {'action':'arm_preview','leg':'approach_source'}, {'action':'arm_preview','leg':'lower_pick'},
                                    {'action':'gripper_close','mm':data['device']['close_mm']}, {'action':'operator_verify_grasp'},
                                    {'action':'arm_preview','leg':'lift_with_piece'},{'action':'arm_preview','leg':'transfer_with_piece'},
                                    {'action':'arm_preview','leg':'lower_place'},{'action':'gripper_open','mm':data['device']['open_mm']},
                                    {'action':'operator_verify_release'},{'action':'arm_preview','leg':'lift_empty'},
                                    {'action':'arm_preview','leg':'home_J'},{'action':'camera_verify'}])
                            if strict_candidate:
                                if not all(r['phase_clearance']['tcp_height']['height_condition_met'] for r in route):
                                    raise ValueError('Candidate TCP height below application minimum; inspect sampled route')
                                if self.context()[1]!=key or digest(self.load())!=digest(data):
                                    raise RuntimeError('Candidate context changed during planning')
                                candidate=RouteCandidate.from_native(pl.legs,src,dst,identity,digest(data),digest(snapshot))
                                atomic_json(self.directory/'last_preview.json',log)
                                return candidate,log
                            atomic_json(self.directory/'last_preview.json',log);return log
                        except ValueError as e:log['attempts'].append({'height_mm':h,'rank':rank,'reason':str(e)})
        log.update(stage='no_candidate',error='Không tìm thấy tuyến xem trước với pose gắp/đặt đã dạy; không có lệnh chuyển động.')
        atomic_json(self.directory/'last_preview.json',log)
        if strict_candidate: raise ValueError(log['error'])
        return log

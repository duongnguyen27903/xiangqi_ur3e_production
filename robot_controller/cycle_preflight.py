"""Consolidate existing native-query preview and review, without issuing motion."""
from robot_controller.cycle_preview import audit
from robot_controller.grasp_verification import classify
from vision.fixed_camera import atomic_json
import math
from vision.project_datum import project_datum, reference_z_mm


def compare_contact_candidate(plan, candidate_mm=None):
    """Record operator-proposed reference for diagnosis only, never a motion target."""
    ref=(plan.get('measured_contact_reference') or {}).get('reference_z_mm')
    candidate=reference_z_mm() if candidate_mm is None else float(candidate_mm)
    if not math.isfinite(candidate):raise ValueError('Invalid contact candidate')
    observed=None if ref is None else float(ref)
    return {'candidate_z_mm':candidate,'measured_min_z_mm':observed,
            'below_measured_min_mm':None if observed is None else observed-candidate,
            'below_taught_pick_mm':float(plan['pick_pose_m_rad'][2])*1000-candidate,
            'below_taught_place_mm':float(plan['place_pose_m_rad'][2])*1000-candidate,
            'physical_surface_validated':False,'motion_authorized':False,
            'note':'Operator-declared project datum; no target, offset, or collision bound changed.'}


def feedback_after_move(pick_place, info, target):
    """Interpret the already-returned real response; no extra device request/write."""
    if not info.get('connection') or info['connection'][0] != 'hardware':
        return None
    try:
        taught = pick_place.load()
        d = taught['device']
        phase = 'pick' if target == d['close_mm'] else 'place' if target == d['open_mm'] else None
        if phase is None:
            return None
        return classify(taught, info, phase)
    except Exception as exc:
        # A diagnostic failure must not rewrite the outcome of an already sent command.
        return {'classification': 'unknown', 'reason': str(exc), 'motion_authorized': False,
                'grasp_verified': False, 'release_verified': False}


# Manual operation of an independently commissioned route. The evidence is
# provided by the responsible integrator, never synthesized from a preview.
def review_route(service, src, dst, reg, taught, *, candidate=None, observations=None, fixed_z=False):
    """Load and bind a physically commissioned native route; do not plan or move.

    The record is an external, trusted local commissioning input. Its digest
    binds the actual route, scene and settings to the independent report. The
    report must cover the real robot, tool/payload, swept path and safeguarded
    workcell. A file hash is not proof of physical safety; no approval is
    generated here. Live controller safety and supervision remain necessary.
    """
    from pathlib import Path
    import hashlib
    import json
    import time
    import numpy as np
    from calibration_identity import digest
    from project_config import robot_config, home_q
    from robot_controller import motion_settings, pose_math
    from robot_controller.kinematics import at_home
    from robot_controller.route_plan import Leg
    from robot_controller.safety_service import SafetyService
    from robot_controller.work_height import (require_tcp_height, cycle_arrived,
                                               POSITION_TOLERANCE_MM)

    cells = {f'{r}{c}' for r in 'ABCDEFGHIJ' for c in range(9)}
    if src not in cells or dst not in cells or src == dst:
        raise ValueError('Chọn hai ô khác nhau trên bàn cờ.')
    if candidate is not None or observations is not None:
        raise ValueError('Manual commissioned execution does not accept preview candidates.')
    folder = (Path(service.pp.directory) / 'reviewed_routes').resolve()
    path = folder / (f'{src}_{dst}_z575.json' if fixed_z else f'{src}_{dst}.json')
    if not path.is_file():
        raise RuntimeError(f'Chưa có hồ sơ tuyến vật lý đã xác minh {src} → {dst}; không gửi lệnh.')
    if path.resolve().parent != folder:
        raise ValueError('Reviewed route must be a local commissioning record.')
    raw = path.read_bytes()
    record = json.loads(raw)
    if record.get('schema') != 'commissioned-pick-place-v1':
        raise ValueError('Require an independent commissioning record, not preview JSON.')
    payload = record['route']
    if fixed_z and payload.get('work_z_policy') != 'fixed_base_5.75_mm':
        raise ValueError('Require explicit fixed Base Z route review')
    if not fixed_z and payload.get('work_z_policy') == 'fixed_base_5.75_mm':
        raise ValueError('Fixed Base Z route is not a legacy taught route')
    approval = record['review']
    if not isinstance(approval.get('reviewer'), str) or not approval['reviewer'].strip():
        raise ValueError('Missing responsible integrator in physical review.')
    if approval.get('review_scope') != 'physical_loaded_cycle_and_safeguarded_workcell':
        raise ValueError('Independent review must cover the full loaded physical cycle and safeguarded workcell.')
    if approval.get('route_sha256') != digest(payload):
        raise ValueError('Physical review is not bound to this exact route and workcell.')
    evidence_name = approval.get('evidence_file')
    if not isinstance(evidence_name, str) or Path(evidence_name).name != evidence_name:
        raise ValueError('Missing independent physical review report.')
    evidence = (folder / evidence_name).resolve()
    if evidence.parent != folder or evidence == path.resolve() or not evidence.is_file():
        raise ValueError('Independent physical review report missing.')
    if hashlib.sha256(evidence.read_bytes()).hexdigest() != approval.get('evidence_sha256'):
        raise ValueError('Physical review report differs from the commissioned evidence.')

    root = service.pp.reg.root
    def config_check():
        current = robot_config(root)
        if digest(current) != payload['robot_config_sha256']:
            raise RuntimeError('Robot configuration differs from physical route review.')
        flags = current['safety']
        if any(flags.get(k) is not True for k in ('enable_motion', 'tcp_payload_verified', 'collision_review_verified')):
            raise RuntimeError('Existing robot motion/TCP/payload/collision settings not verified.')
    config_check()
    reg_now, key = service.pp.context()
    home = home_q(root)
    pick, place = service.pp.targets(reg, taught, src, dst, fixed_z=True) if fixed_z else service.pp.targets(reg, taught, src, dst)
    if (payload.get('source') != src or payload.get('destination') != dst or
            payload.get('registration_id') != reg['registration_id'] or
            reg_now['registration_id'] != reg['registration_id'] or
            payload.get('taught_sha256') != digest(taught) or
            payload.get('context') != key or
            not np.array_equal(pose_math.vec(payload['home_q_rad']), home)):
        raise ValueError('Commissioned route does not match current calibration, source/destination or Home.')
    expected_motion = {'linear_speed_m_s': motion_settings.SPEED,
                       'joint_speed_rad_s': .15,
                       'linear_accel_m_s2': .03,
                       'joint_accel_rad_s2': .2}
    if payload.get('motion_settings') != expected_motion:
        raise ValueError('Execution speed/acceleration differs from physical review.')

    rows = payload['legs']
    legs = SafetyService.native_sequence(tuple(
        Leg(row['name'], row['type'], None if row['target_m_rad'] is None else pose_math.vec(row['target_m_rad']).copy(),
            pose_math.vec(row['target_q_rad']).copy()) for row in rows), pick, place, home)
    starts = [(pose_math.vec(row['start_m_rad']).copy(), pose_math.vec(row['start_q_rad']).copy()) for row in rows]
    if not at_home(starts[0][1], home):
        raise ValueError('Reviewed route must start at configured Home.')
    for i, (leg, start) in enumerate(zip(legs, starts)):
        require_tcp_height(start[0])
        if leg.pose is not None:
            require_tcp_height(leg.pose)
        if i and (not cycle_arrived(start[0], legs[i-1].pose) or not at_home(start[1], legs[i-1].q)):
            raise ValueError('Commissioned route has inconsistent successive starts.')

    def occupancy(rows):
        result = {}
        for item in rows:
            cell, piece = item['cell'], item['piece']
            xyz = np.asarray(item['reference_xyz_mm'], dtype=float)
            if cell not in cells or cell in result or not isinstance(piece, str) or not piece or xyz.shape != (3,) or not np.isfinite(xyz).all():
                raise ValueError('Invalid commissioned board occupancy.')
            result[cell] = (piece, xyz[:2].copy())
        return result
    approved = occupancy(payload['scene'])
    if src not in approved or dst in approved:
        raise ValueError('Commissioned scene must have exactly one source piece and empty destination.')
    def same_board(expected, actual):
        if set(expected) != set(actual):
            raise RuntimeError('Board occupancy differs from commissioned scene.')
        for cell, (piece, xy) in expected.items():
            other, other_xy = actual[cell]
            if piece != other or np.linalg.norm(xy - other_xy) > POSITION_TOLERANCE_MM + 1e-9:
                raise RuntimeError('Board changed at '+cell)
    snapshot, live = service._fresh_scene(src, dst, reg['registration_id'])
    camera = service.pp.reg.camera_status()
    if camera['reasons']:
        raise RuntimeError('; '.join(camera['reasons']))
    same_board(approved, live)

    class ReviewedRoute:
        def __init__(self):
            self.legs = legs
            self.index = 0
            self.home_arrived_at = None
            self.initial_snapshot = snapshot
            self.review_evidence = {'record': path.name, 'reviewer': approval['reviewer'],
                                    'route_sha256': approval['route_sha256'],
                                    'evidence_sha256': approval['evidence_sha256']}

        def check_environment(self, phase):
            # Check that independent workcell approval remains bound and not
            # revoked/changed. Dynamic intrusion protection is provided by the
            # commissioned safeguards and local supervision, not by YOLO.
            # The executor also checks live native controller state on each leg.
            if not evidence.is_file() or path.read_bytes() != raw:
                raise RuntimeError('Commissioned review changed; stop.')
            config_check()
            if phase in ('initial', 'open_empty'):
                service._scene_stamp(self.initial_snapshot)

        def recheck(self, ctl, pose, q, leg):
            # Exact reviewed command and actual starting branch. Native limit
            # screening is already performed by motion.execute immediately after.
            if self.index >= len(legs) or leg.data() != legs[self.index].data():
                raise RuntimeError('Unexpected reviewed leg.')
            p0, q0 = starts[self.index]
            if not cycle_arrived(pose, p0) or not at_home(q, q0):
                raise RuntimeError('Actual start differs from reviewed route: '+leg.name)

        def check_end(self, pose, q, leg):
            if self.index >= len(legs) or leg.data() != legs[self.index].data():
                raise RuntimeError('Unexpected reviewed endpoint.')
            if not at_home(q, leg.q) or (leg.pose is not None and not cycle_arrived(pose, leg.pose)):
                raise RuntimeError('Actual endpoint/IK branch differs: '+leg.name)
            self.index += 1
            if leg.name == 'home_J':
                self.home_arrived_at = time.monotonic()

        def verify(self, phase, info):
            # SUSGRIP is the grasp/release feedback source. No camera-held-piece
            # check and no extra physical gripper command.
            held = phase in ('close_pick', 'lift_with_piece', 'transfer_with_piece', 'lower_place')
            expected = 'grasp_candidate' if held else 'release_candidate'
            if classify(taught, info, 'pick' if held else 'place')['classification'] != expected:
                return False
            if phase == 'final_board':
                if self.index != len(legs) or self.home_arrived_at is None:
                    return False
                # A newly acquired image after Home; never reuse the start frame.
                _, after = service._fresh_scene(dst, src, reg['registration_id'], after=self.home_arrived_at)
                if set(after) != (set(live) - {src}) | {dst} or after[dst][0] != live[src][0]:
                    return False
                same_board({c:v for c,v in live.items() if c != src},
                           {c:v for c,v in after.items() if c != dst})
            return True

    return ReviewedRoute()


def review(pick_place, plan):
    """No promotion of a diagnostic route, even if controller reports no fault."""
    taught = pick_place.load_preview() if plan.get('preview_compatibility') is not None else pick_place.load()
    a = audit(plan, taught)
    report = {'source': plan['cell'], 'destination': plan['destination'],
              'stage': 'preview_reviewed', 'motion_authorized': False,
              'motion_command_attempted': False, 'gripper_actuated': False,
              'real_collision_validated': False, 'audit': a,
              'piece_diameter_mm': plan.get('piece_diameter_mm'),
              'contact_candidate':compare_contact_candidate(plan),
              'project_datum':project_datum(),
              'reference_z_min_mm': (plan.get('measured_contact_reference') or {}).get('reference_z_mm'),
              'notice': 'Native IK and diagnostic geometry only. Runtime capability and physical execution admission are evaluated separately.'}
    atomic_json(pick_place.directory/'last_cycle_preflight.json', report)
    return report

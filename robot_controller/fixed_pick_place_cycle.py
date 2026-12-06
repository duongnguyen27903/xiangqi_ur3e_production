"""New fixed-Z sequential cycle. No dependency on legacy HardwareCycle or UI.

ARM and GRIPPER are device-local sessions; the cycle owns sequencing and
physical route review. Preview is not approval. The application must ensure
its existing manual commissioning paths do not interleave this transaction.
"""
from datetime import datetime, timezone
from copy import deepcopy
from threading import Lock
from contextlib import contextmanager
from uuid import uuid4
import math
import time
import numpy as np

from calibration_identity import digest
from calibration_store import write_mapping as atomic_json
from project_config import home_q, robot_config
from robot_controller import motion_cycle as motion, ur3e_driver as arm_state, pose_math, motion_settings
from robot_controller.route_plan import Leg
from robot_controller.safety_service import SafetyService
from robot_controller.grasp_verification import classify
from robot_controller.cycle_preflight import review_route
from robot_controller.work_height import FIXED_PICK_PLACE_Z_MM, require_tcp_height, cycle_arrived


class FixedPickPlaceCycle:
    def __init__(self, profile, arm, gripper, snapshot_provider):
        self.pp = profile  # calibration/profile and existing native path planner only
        self.arm = arm
        self.gripper = gripper
        self.snapshot_provider = snapshot_provider
        self._operation = Lock()  # only this cycle's preview/run admission

    @contextmanager
    def _admit(self):
        if not self._operation.acquire(blocking=False):
            raise RuntimeError('Chu trình Z 5,75 đang thực hiện; không xếp hàng.')
        try:
            yield
        finally:
            self._operation.release()

    @staticmethod
    def _scene_stamp(snapshot):
        stamp = snapshot['captured_monotonic']
        if isinstance(stamp, bool) or not isinstance(stamp, (int, float)):
            raise ValueError('Invalid live observation timestamp')
        stamp = float(stamp)
        if not math.isfinite(stamp) or not 0 <= time.monotonic()-stamp <= 5.0:
            raise ValueError('Live board observation is stale; acquire a new frame')
        return stamp

    def _fresh_scene(self, src, dst, registration_id, *, after=None):
        # Standalone live-scene contract; no old cycle dependency.
        snapshot = deepcopy(self.snapshot_provider(src, dst) if after is None else self.snapshot_provider(src, dst, after=after))
        if not isinstance(snapshot, dict) or snapshot.get('error') or snapshot.get('mapping_blocked'):
            raise ValueError('Live board observation failed')
        stamp = self._scene_stamp(snapshot)
        if after is not None and stamp <= after:
            raise ValueError('Require a new camera observation after motion')
        if snapshot.get('registration_id') != registration_id:
            raise ValueError('Live board registration changed')
        if snapshot.get('source_status') != 'unique' or snapshot.get('source', {}).get('cell') != src:
            raise ValueError('Source must contain exactly one observed piece')
        if snapshot.get('destination', {}).get('cell') != dst:
            raise ValueError('Observation destination mismatch')
        if snapshot.get('unassigned') or snapshot.get('destination_detected_pieces'):
            raise ValueError('Unassigned piece or occupied destination')
        if not isinstance(snapshot.get('candidates'), list):
            raise ValueError('Missing live occupancy list')
        occupancy = {}
        for item in snapshot['candidates']:
            cell, piece = item['cell'], item['piece']
            xyz = np.asarray(item['reference_xyz_mm'], dtype=float)
            if (not isinstance(cell, str) or len(cell)!=2 or cell[0] not in 'ABCDEFGHIJ' or cell[1] not in '012345678'
                    or cell in occupancy or item.get('ambiguous') is not False or not isinstance(piece, str) or not piece
                    or xyz.shape!=(3,) or not np.isfinite(xyz).all()):
                raise ValueError('Invalid or ambiguous occupancy')
            occupancy[cell] = (piece, xyz[:2].copy())
        if src not in occupancy or dst in occupancy:
            raise ValueError('Source/destination occupancy mismatch')
        return snapshot, occupancy

    def preview(self, src, dst, *, confirmed, publishing=False):
        """Reuse the native path algorithm only; export an unapproved candidate."""
        with self._admit():
            SafetyService.check_request(lambda: False, confirmed, publishing)
            reg, key = self.pp.context()
            taught = self.pp.load()
            snapshot, _ = self._fresh_scene(src, dst, reg['registration_id'])
            report = self.pp.preview(src, dst, True, snapshot, fixed_z=True)
            if report.get('stage') != 'preview_ready':
                return report
            if self.pp.context()[1] != key or digest(self.pp.load()) != digest(taught) or report.get('taught_digest') != digest(taught):
                raise RuntimeError('Calibration/profile changed during preview')
            pick, place = self.pp.targets(reg, taught, src, dst, fixed_z=True)
            home = home_q(self.pp.reg.root)
            rows = report['planned_route']
            if any(row.get('type') not in ('J', 'L') for row in rows):
                report['review_candidate_error'] = 'Tuyến thay thế chỉ xem trước; không xuất ứng viên.'
                return report
            SafetyService.native_sequence(tuple(
                Leg(row['name'], row['type'], None if row['target_m_rad'] is None else pose_math.vec(row['target_m_rad']).copy(),
                    pose_math.vec(row['target_q_rad']).copy()) for row in rows), pick, place, home)
            if not all(row['phase_clearance']['tcp_height']['height_condition_met'] for row in rows):
                report['review_candidate_error'] = 'Mẫu TCP thấp hơn giới hạn ứng dụng; không xuất ứng viên.'
                return report
            for row in rows:
                require_tcp_height(row['start_m_rad'])
                if row['target_m_rad'] is not None:
                    require_tcp_height(row['target_m_rad'])
            payload = {'source': src, 'destination': dst, 'work_z_policy': 'fixed_base_5.75_mm',
                       'registration_id': reg['registration_id'], 'context': key,
                       'taught_sha256': digest(taught), 'robot_config_sha256': digest(robot_config(self.pp.reg.root)),
                       'home_q_rad': home.tolist(),
                       'motion_settings': {'linear_speed_m_s': motion_settings.SPEED, 'joint_speed_rad_s': .15,
                                           'linear_accel_m_s2': .03, 'joint_accel_rad_s2': .2},
                       'legs': [{k: row[k] for k in ('name','type','target_m_rad','target_q_rad','start_m_rad','start_q_rad')} for row in rows],
                       'scene': [{k: row[k] for k in ('cell','piece','reference_xyz_mm')} for row in snapshot['candidates']]}
            path = self.pp.directory / 'review_candidates' / f'{src}_{dst}_z575_{uuid4().hex}.json'
            atomic_json(path, {'schema': 'pick-place-review-candidate-v1', 'route': payload,
                               'route_sha256': digest(payload), 'motion_authorized': False, 'real_collision_validated': False})
            report['review_candidate_path'] = str(path)
            report['expected_review_record'] = str(self.pp.directory / 'reviewed_routes' / f'{src}_{dst}_z575.json')
            return report

    def execute(self, src, dst, *, confirmed, publishing=False, cancelled=lambda: False):
        """New sequential executor, not the old HardwareCycle execution entry."""
        with self._admit():
            log = {'cycle_id': uuid4().hex, 'source': src, 'destination': dst,
                   'executor': 'fixed_pick_place_cycle', 'work_z_mm': FIXED_PICK_PLACE_Z_MM,
                   'release_lift_mm': 0.0, 'status': 'blocked', 'stage': 'preflight',
                   'started_utc': datetime.now(timezone.utc).isoformat(), 'events': [],
                   'completed': False, 'home_reached': False,
                   'motion_command_attempted': False, 'gripper_command_attempted': False}
            path = self.pp.directory / 'hardware_cycles' / (log['cycle_id'] + '.json')
            def save():
                atomic_json(path, log)
            try:
                SafetyService.check_request(cancelled, confirmed, publishing)
                reg, key = self.pp.context()
                taught = self.pp.load()
                pick, place = self.pp.targets(reg, taught, src, dst, fixed_z=True)
                for target in (pick, place):
                    require_tcp_height(target)
                    if not math.isclose(float(target[2])*1000, FIXED_PICK_PLACE_Z_MM, abs_tol=1e-8):
                        raise RuntimeError('Fixed Base Z mismatch')
                home = home_q(self.pp.reg.root)
                ip, tcp = key['robot_ip'], pose_math.vec(key['expected_tcp_offset_m_rad'])
                # Independent commissioned-route reader, NOT the previous executor.
                route = review_route(self, src, dst, reg, taught, fixed_z=True)
                legs = SafetyService.execution_legs(route, pick, place, home)
                bound = digest([leg.data() for leg in legs])
                profile_hash = digest(taught)
                device = taught['device']
                config = self.gripper.config
                if not config or config[0] != 'hardware' or self.gripper.uncertain:
                    raise RuntimeError('Verified real gripper connection required')
                log.update(pick_pose_m_rad=pick.tolist(), place_pose_m_rad=place.tolist(),
                           route_digest=bound, registration_id=key['registration_id'],
                           review_evidence=route.review_evidence)

                def guard(phase):
                    if cancelled(): raise RuntimeError('Cancelled: '+phase)
                    if (self.pp.context()[1] != key or digest(self.pp.load()) != profile_hash
                            or digest([leg.data() for leg in legs]) != bound
                            or not np.array_equal(home_q(self.pp.reg.root), home)):
                        raise RuntimeError('Route/calibration/profile changed')
                    SafetyService.checked_callback(route.check_environment, phase)

                def check_grip(phase, held, info=None):
                    if self.gripper.config != config or self.gripper.uncertain:
                        raise RuntimeError('Gripper session changed or uncertain')
                    info = self.gripper.inspect(wait_for_io=True) if info is None else info
                    SafetyService.device_check(info, device)
                    result = classify(taught, info, 'pick' if held else 'place')
                    if result['classification'] != ('grasp_candidate' if held else 'release_candidate'):
                        raise RuntimeError('Unexpected gripper feedback: '+result['classification'])
                    if route.verify(phase, info) is not True:
                        raise RuntimeError('Review feedback failed: '+phase)
                    return result

                def gripper_step(name, target, held):
                    guard(name)
                    SafetyService.device_check(self.gripper.inspect(wait_for_io=True), device)
                    # The cycle requires a stationary arm at the grasp/release boundary.
                    # Pass the real read-only preflight through the existing local device API.
                    event = {'action': name, 'device': 'GRIPPER', 'target_mm': target, 'completed': False}
                    log['stage'] = name; log['events'].append(event)
                    log['gripper_command_attempted'] = True; save()
                    info = self.gripper.move(target, task_preflight=self.arm.require_stationary,
                                             confirmed=confirmed, publishing=publishing, cancelled=cancelled,
                                             expected_config=config)
                    event['feedback'] = info
                    event['classification'] = check_grip(name, held, info)
                    event['completed'] = True; save()

                def arm_step(leg, held):
                    guard(leg.name)
                    # Same device feedback at route checkpoints; not an ARM driver dependency.
                    info = self.gripper.inspect(wait_for_io=True)
                    SafetyService.device_check(info, device)
                    if self.gripper.config != config or self.gripper.uncertain or classify(taught, info, 'pick' if held else 'place')['classification'] != ('grasp_candidate' if held else 'release_candidate'):
                        raise RuntimeError('Gripper state changed before '+leg.name)
                    event = {'action': leg.name, 'device': 'ARM', 'held': held,
                             'motion_command_attempted': False, 'completed': False}
                    log['stage'] = leg.name; log['events'].append(event); save()
                    try:
                        with self.arm.receive(ip) as rr:
                            arm_state.state(rr, True)
                            with self.arm.control(ip) as ctl:
                                self.arm.check_tcp(ctl, tcp)
                                actual, q = motion.execute(ctl, rr, [leg], event, motion_settings.SPEED,
                                    lambda: guard(leg.name), joint_speed=.15,
                                    pre_leg=lambda p, q, l: SafetyService.checked_callback(route.recheck, ctl, p, q, l),
                                    post_leg=lambda p, q, l: SafetyService.checked_callback(route.check_end, p, q, l),
                                    pose_check=require_tcp_height, arrival_check=cycle_arrived)
                        event.update(actual_m_rad=actual.tolist(), actual_q_rad=q.tolist())
                        check_grip(leg.name, held)
                        if leg.name == 'home_J': log['home_reached'] = motion.at_home(q, home)
                        event['completed'] = True
                    finally:
                        log['motion_command_attempted'] |= bool(event['motion_command_attempted'])
                        save()

                guard('initial')
                with self.arm.receive(ip) as rr:
                    pose, q, _ = arm_state.state(rr, True)
                    require_tcp_height(pose)
                    if not motion.at_home(q, home): raise RuntimeError('Start from reviewed Home')
                check_grip('initial_empty', False)
                log['status'] = 'running'; save()
                # The only sequencing logic: every call returns before the next starts.
                gripper_step('open_empty', device['open_mm'], False)
                for leg in legs[:2]: arm_step(leg, False)
                gripper_step('close_pick', device['close_mm'], True)
                for leg in legs[2:5]: arm_step(leg, True)
                gripper_step('open_place', device['open_mm'], False)
                for leg in legs[5:]: arm_step(leg, False)
                if not log['home_reached']: raise RuntimeError('Home not confirmed')
                guard('final'); check_grip('final_board', False)
                log.update(stage='complete', status='complete', completed=True)
            except Exception as exc:
                log['error'] = str(exc)
                if log['status'] == 'running': log['status'] = 'stopped'
                # Never auto-open, recover, retry, or command Home after a fault.
            finally:
                log['finished_utc'] = datetime.now(timezone.utc).isoformat(); save()
            return log

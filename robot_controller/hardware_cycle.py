"""Independent pick/place preparation and reviewed-cycle execution.

The product currently provides candidate preparation only; a preview cannot
execute. The real executor has no default review operation and is not wired
to the UI or game. No automatic motion or recovery.
"""
from datetime import datetime, timezone
from copy import deepcopy
import math
import time
from uuid import uuid4
import numpy as np
from robot_controller import motion_cycle as motion
from robot_controller import ur3e_driver as arm
from robot_controller import motion_settings
from robot_controller import pose_math
from project_config import home_q, robot_config
from robot_controller.route_plan import LEG_NAMES, Leg, RoutePlan, RouteCandidate
from calibration_identity import digest
from robot_controller.grasp_verification import classify
from calibration_store import write_mapping as atomic_json
from robot_controller.safety_service import SafetyService
from robot_controller.work_height import MIN_TCP_Z_MM, require_tcp_height, RELEASE_LIFT_MM, POSITION_TOLERANCE_MM, cycle_arrived


class PickPlaceService:
    """Prepare a candidate and retain the independent supervised executor.

    The executor requires real review results, including environment, endpoint
    and feedback verification. It is not invoked by the current product.
    """
    def __init__(self, pick_place, work_lock, *, resources=None, snapshot_provider=None):
        self.pp = pick_place
        self.work_lock = work_lock
        self.resources = resources
        self.snapshot_provider = snapshot_provider
        self._prepared = None
        if resources is not None and (resources.work_lock is not work_lock or
                                      pick_place.grip.resources is not resources):
            raise ValueError('HardwareCycle and gripper must share ResourceManager')

    UNAVAILABLE_REASON = 'Chưa có quy trình gắp–đặt thật đã được xác minh vật lý.'

    def admission_report(self):
        """Independent application gates, not a hardware readiness or motion permit."""
        with self.work_lock:
            reasons = [self.UNAVAILABLE_REASON]
            flags = {}
            try:
                safety = robot_config(self.pp.reg.root)['safety']
                flags = {k: safety.get(k) for k in ('enable_motion', 'tcp_payload_verified', 'collision_review_verified')}
                if any(v is not True for v in flags.values()):
                    reasons.append('Chưa nghiệm thu và cấp quyền motion/TCP-payload/collision trong cấu hình robot.')
            except Exception as exc:
                reasons.append('Cấu hình robot: '+str(exc))
            profile = self.pp.profile_status()
            camera = self.pp.reg.camera_status()
            session = self.pp.grip.session_status()
            reasons.extend(profile['reasons'])
            reasons.extend(camera['reasons'])
            if session['blocker']:
                reasons.append(session['blocker'])
            return {'reasons': list(dict.fromkeys(reasons)), 'cycle_execution': 'not_integrated',
                    'route_verification': {'native_contract_available': True,
                                            'physical_review_integrated': False,
                                            'manual_reviewed_route_entry': True,
                                            'missing_evidence': ['physical_collision_environment',
                                                                 'grasp_retention_and_placement']},
                    'safety_flags': flags, 'calibration': profile, 'camera': camera,
                    'gripper_session': session}

    def discard_prepared(self):
        """Invalidate a pending manual candidate; no hardware operation."""
        with self.work_lock:
            self._prepared = None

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
        """Use a live, server-side camera adapter, never browser/preview JSON."""
        if not callable(self.snapshot_provider):
            raise RuntimeError('Live occupancy provider not configured')
        snapshot = deepcopy(self.snapshot_provider(src, dst) if after is None else self.snapshot_provider(src, dst, after=after))
        if not isinstance(snapshot, dict) or snapshot.get('error') or snapshot.get('mapping_blocked'):
            raise ValueError('Live board observation failed: '+str(snapshot))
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
            cell = item['cell']; piece = item['piece']
            xyz = np.asarray(item['reference_xyz_mm'], dtype=float)
            if (not isinstance(cell, str) or len(cell)!=2 or cell[0] not in 'ABCDEFGHIJ' or cell[1] not in '012345678'
                    or cell in occupancy or item.get('ambiguous') is not False or not isinstance(piece, str) or not piece
                    or xyz.shape!=(3,) or not np.isfinite(xyz).all()):
                raise ValueError('Invalid or ambiguous occupancy')
            occupancy[cell] = (piece, xyz[:2].copy())
        if src not in occupancy or dst in occupancy:
            raise ValueError('Source/destination occupancy mismatch')
        return snapshot, occupancy

    def prepare(self, src, dst, *, confirmed, publishing=False):
        """Plan arbitrary source/destination once, under the device ownership lock.

        The candidate is server-local, single-use and never an execution permit.
        Native planner's existing gripper-disconnected guard remains in force.
        """
        with self.work_lock, self.pp.grip.lock:
            self._prepared = None
            if self.resources is not None: self.resources.require_cycle_access()
            if not confirmed or publishing:
                raise RuntimeError('Supervised confirmation required; game publishing must be off')
            reg, key = self.pp.context()
            taught = self.pp.load()  # no historical-profile promotion
            pick, place = self.pp.targets(reg, taught, src, dst)
            require_tcp_height(pick); require_tcp_height(place)
            if self.pp.grip.blocks_arm():
                raise RuntimeError('Existing planning guard: disconnect verified empty gripper before native planning')
            snapshot, occupancy = self._fresh_scene(src, dst, reg['registration_id'])
            candidate, report = self.pp.plan_candidate(src, dst, True, snapshot)
            if (self.pp.context()[1]!=key or digest(self.pp.load())!=digest(taught)
                    or report.get('stage')!='preview_ready' or report.get('dry_run') is not True
                    or any(report.get(k) is not False for k in ('motion_authorized','motion_command_attempted','gripper_actuated','real_collision_validated'))):
                raise RuntimeError('Native candidate/context mismatch')
            SafetyService.candidate_legs(candidate,src,dst,reg,taught,pick,place,
                                         home_q(self.pp.reg.root),snapshot=snapshot)
            # Keep exact input and native candidate in RAM. No JSON reload path.
            self._prepared = (candidate, snapshot, occupancy, deepcopy(key), time.monotonic())
            return {**report,'coordinator_stage':'native_candidate_prepared',
                    'native_contract_validated':True,
                    'physical_review_validated':False,
                    'motion_authorized':False}

    def _consume_prepared(self, src, dst, reg, key, taught):
        """Take once. Refresh occupancy; independent reviewer receives both observations."""
        prepared,self._prepared=self._prepared,None
        if prepared is None: raise RuntimeError('Prepare a new native route first')
        candidate, snapshot, occupancy, old_key, prepared_at=prepared
        if (candidate.source!=src or candidate.destination!=dst or old_key!=key
                or candidate.registration_id!=reg['registration_id'] or candidate.taught_digest!=digest(taught)
                or candidate.snapshot_digest!=digest(snapshot)):
            raise ValueError('Prepared route no longer matches source/destination or calibration')
        current, live=self._fresh_scene(src,dst,reg['registration_id'])
        if self._scene_stamp(current) <= max(float(snapshot['captured_monotonic']), prepared_at):
            raise RuntimeError('Need a distinct camera frame received after route preparation; replan')
        if set(live)!=set(occupancy): raise RuntimeError('Board occupancy changed; replan')
        for cell,(piece,xy) in occupancy.items():
            new_piece,new_xy=live[cell]
            if new_piece!=piece or np.linalg.norm(new_xy-xy)>POSITION_TOLERANCE_MM+1e-9:
                raise RuntimeError('Observed piece changed at '+cell+'; replan')
        # The 1 mm test is observation consistency ONLY. It does not grant
        # collision clearance or certify the camera's accuracy.
        return candidate,(snapshot,current)

    def execute_manual(self, src, dst, *, confirmed, publishing=False):
        """Explicit local execution of an independently commissioned route."""
        from functools import partial
        from robot_controller.cycle_preflight import review_route
        return self._execute_reviewed(src, dst, review_route=partial(review_route, self),
                                      confirmed=confirmed, publishing=publishing)

    def run(self, src, dst, *, confirmed, publishing=False, cancelled=lambda: False, game_owner=None, candidate=None, use_prepared=False):
        """Current product entry: report unsupported physical execution without device I/O."""
        log = {'cycle_id': uuid4().hex, 'source': src, 'destination': dst,
               'started_utc': datetime.now(timezone.utc).isoformat(),
               'stage': 'preflight', 'status': 'blocked', 'events': [],
               'motion_command_attempted': False, 'gripper_command_attempted': False,
               'completed': False, 'home_reached': False}
        with self.work_lock:
            try:
                SafetyService.check_request(self.resources, game_owner, cancelled, confirmed, publishing)
                log['error'] = self.UNAVAILABLE_REASON
            except Exception as exc:
                log['error'] = str(exc)
            finally:
                self._prepared = None
                log['finished_utc'] = datetime.now(timezone.utc).isoformat()
                atomic_json(self.pp.directory / 'hardware_cycles' / (log['cycle_id'] + '.json'), log)
        return log

    def _execute_reviewed(self, src, dst, *, review_route, confirmed, publishing=False, cancelled=lambda: False, game_owner=None, candidate=None, use_prepared=False):
        """Retain the implemented executor, unwired; requires real review at call time.

        review_route receives (src, dst, reg, taught, *, candidate, observations)
        after fresh observations have been acquired. No default or fabricated
        approval is provided. This is not a UI, game, or network entry point.
        """
        log = {'cycle_id': uuid4().hex, 'source': src, 'destination': dst,
               'started_utc': datetime.now(timezone.utc).isoformat(),
               'stage': 'preflight', 'status': 'blocked', 'events': [],
               'motion_command_attempted': False, 'gripper_command_attempted': False,
               'completed': False, 'home_reached': False}
        directory = self.pp.directory / 'hardware_cycles'
        path = directory / (log['cycle_id'] + '.json')

        def save():
            atomic_json(path, log)

        with self.work_lock, self.pp.grip.lock:
            try:
                SafetyService.admit(self.resources, game_owner, cancelled, confirmed, publishing, review_route)
                reg, key = self.pp.context()
                taught = self.pp.load()
                original = digest(taught)
                pick, place = self.pp.targets(reg, taught, src, dst)
                log['minimum_tcp_z_mm'] = MIN_TCP_Z_MM
                log['release_lift_mm'] = RELEASE_LIFT_MM
                log['position_tolerance_mm'] = POSITION_TOLERANCE_MM
                log['pick_pose_m_rad'] = pick.tolist()
                log['place_pose_m_rad'] = place.tolist()
                require_tcp_height(pick); require_tcp_height(place)
                device = taught['device']
                grip = self.pp.grip
                if not grip.config or grip.config[0] != 'hardware' or grip.uncertain:
                    raise RuntimeError('Verified hardware gripper connection required')
                def device_check(info):
                    SafetyService.device_check(info, device)
                device_check(grip.inspect())
                home = home_q(self.pp.reg.root)
                ip = key['robot_ip']; tcp = pose_math.vec(key['expected_tcp_offset_m_rad'])
                # A prepared native candidate is consumed once; independent review still required.
                observations=None
                if use_prepared:
                    if candidate is not None or game_owner is not None:
                        raise ValueError('Prepared manual route cannot be combined with another route/game')
                    candidate,observations=self._consume_prepared(src,dst,reg,key,taught)
                    log['observed_snapshot_digest']=digest(observations[1])
                route, legs = SafetyService.prepare_route(review_route,src,dst,reg,taught,pick,place,home,candidate,observations=observations)
                if observations is not None:
                    self._scene_stamp(observations[1])
                    if digest(observations[0]) != candidate.snapshot_digest or digest(observations[1]) != log['observed_snapshot_digest']:
                        raise RuntimeError('Reviewer changed the bound board observation')
                for leg in legs:
                    if leg.pose is not None: require_tcp_height(leg.pose)
                if candidate is not None:
                    log['candidate_snapshot_digest']=candidate.snapshot_digest
                route_identity = digest([x.data() for x in legs])
                def context_check():
                    if self.pp.context()[1] != key or digest(self.pp.load()) != original:
                        raise RuntimeError('Robot/registration/taught configuration changed')
                    if digest([x.data() for x in legs]) != route_identity:
                        raise RuntimeError('Reviewed route changed')
                    if not np.array_equal(home_q(self.pp.reg.root), home):
                        raise RuntimeError('Home changed')
                def guard(phase):
                    if self.resources is not None:
                        self.resources.require_cycle_access(game_owner)
                    if cancelled(): raise RuntimeError('Game task cancelled: '+phase)
                    context_check()
                    SafetyService.checked_callback(route.check_environment,phase)
                def verify(phase, info):
                    if route.verify(phase, info) is not True:
                        raise RuntimeError('Independent verification failed: ' + phase)
                guard('initial')
                with self.pp.driver.receive(ip) as rr:
                    pose, q, _ = arm.state(rr, True)
                    require_tcp_height(pose)
                    if not motion.at_home(q, home): raise RuntimeError('Cycle must start at reviewed Home')
                # Keep the gripper session connected throughout; other app actions
                # remain excluded by work_lock and the gripper session lock.
                # Close the arm's RTDE control program between legs, allowing the
                # existing stationary/STOPPED check to protect each gripper command.
                log['status'] = 'running'
                log['registration_id'] = key['registration_id']
                log['taught_digest'] = original
                log['route_digest'] = route_identity
                if hasattr(route, 'review_evidence'):
                    log['review_evidence'] = route.review_evidence
                save()
                verify('initial_empty', grip.inspect())
                def grip_step(name, target, phase):
                    guard(name)
                    device_check(grip.inspect())
                    if name == 'open_empty' and observations is not None:
                        self._scene_stamp(observations[1])
                    log['stage'] = name
                    event = {'action': name, 'target_mm': target, 'attempted': True, 'completed': False}
                    log['events'].append(event); log['gripper_command_attempted'] = True
                    save()
                    if self.resources is None:
                        info = grip.move(target, confirmed=confirmed, publishing=publishing)
                    else:
                        info = grip.move(target, confirmed=confirmed, publishing=publishing, game_owner=game_owner)
                    device_check(info)
                    result = classify(taught, info, phase)
                    event['feedback'] = info; event['classification'] = result
                    save()
                    expected = 'grasp_candidate' if phase == 'pick' else 'release_candidate'
                    if result['classification'] != expected:
                        raise RuntimeError('Unexpected gripper response: '+result['classification'])
                    verify(name, info)
                    event['completed'] = True; save()
                def arm_step(leg, held):
                    guard(leg.name)
                    info = grip.inspect(); device_check(info)
                    phase = 'pick' if held else 'place'
                    expected = 'grasp_candidate' if held else 'release_candidate'
                    if classify(taught, info, phase)['classification'] != expected:
                        raise RuntimeError('Gripper state changed before '+leg.name)
                    log['stage'] = leg.name
                    event = {'action': leg.name, 'held': held, 'motion_command_attempted': False, 'completed': False}
                    log['events'].append(event); save()
                    try:
                        with self.pp.driver.receive(ip) as rr:
                            arm.state(rr, True)
                            with self.pp.driver.control(ip) as ctl:
                                self.pp.driver.check_tcp(ctl, tcp)
                                # Re-use the existing native checks, settling and stop-on-fault
                                # behavior. No fallback plan, no automatic recovery or retry.
                                actual, q = motion.execute(ctl, rr, [leg], event, motion_settings.SPEED,
                                    lambda: guard(leg.name), joint_speed=.15,
                                    pre_leg=lambda p, q, l: SafetyService.checked_callback(route.recheck,ctl,p,q,l),
                                    post_leg=lambda p,q,l: SafetyService.checked_callback(route.check_end,p,q,l),
                                    pose_check=require_tcp_height,arrival_check=cycle_arrived)
                        event['actual_m_rad'] = actual.tolist(); event['actual_q_rad'] = q.tolist()
                        if leg.name == 'home_J': log['home_reached'] = motion.at_home(q, home)
                        info = grip.inspect(); device_check(info)
                        if classify(taught, info, phase)['classification'] != expected:
                            raise RuntimeError('Gripper state changed during '+leg.name)
                        verify(leg.name, info)
                        event['completed'] = True
                    finally:
                        log['motion_command_attempted'] |= bool(event['motion_command_attempted'])
                        save()
                if observations is not None:
                    self._scene_stamp(observations[1])
                grip_step('open_empty', device['open_mm'], 'place')
                for leg in legs[:2]: arm_step(leg, False)
                grip_step('close_pick', device['close_mm'], 'pick')
                for leg in legs[2:5]: arm_step(leg, True)
                grip_step('open_place', device['open_mm'], 'place')
                for leg in legs[5:]: arm_step(leg, False)
                if not log['home_reached']: raise RuntimeError('Home not confirmed')
                guard('final'); verify('final_board', grip.inspect())
                log.update(stage='complete', status='complete', completed=True)
            except Exception as exc:
                log['error'] = str(exc)
                if log['status'] == 'running': log['status'] = 'stopped'
                # Never issue Home/open/close or retry after any failure.
            finally:
                self._prepared = None  # every attempted cycle invalidates any pending candidate
                log['finished_utc'] = datetime.now(timezone.utc).isoformat()
                save()
        return log


# Compatibility for existing callers and development tests.
HardwareCycle = PickPlaceService

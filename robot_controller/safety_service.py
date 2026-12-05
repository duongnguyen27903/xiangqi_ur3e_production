"""Execution admission and device/route checks; no UI, planner or hardware writes."""
import numpy as np
from robot_controller import pose_math
from robot_controller.route_plan import LEG_NAMES, Leg, RoutePlan, RouteCandidate
from calibration_identity import digest

class SafetyService:
    @staticmethod
    def check_request(resources, game_owner, cancelled, confirmed, publishing):
        if resources is not None:
            resources.require_cycle_access(game_owner)
        elif game_owner is not None:
            raise RuntimeError('Game cycle requires a shared ResourceManager')
        if cancelled(): raise RuntimeError('Game task cancelled before start')
        if not confirmed or publishing:
            raise RuntimeError('Supervised cycle confirmation required; game publishing must be off')

    @staticmethod
    def admit(resources, game_owner, cancelled, confirmed, publishing, review_route):
        SafetyService.check_request(resources, game_owner, cancelled, confirmed, publishing)
        if not callable(review_route):
            raise RuntimeError('A real reviewed-route operation is required; preview cannot execute')

    @staticmethod
    def checked_callback(callback, *args):
        # Existing callbacks may signal success by returning None (raise-on-fault).
        # Explicit False or an unexpected result is never a successful review.
        result=callback(*args)
        if result is not None and result is not True:
            raise RuntimeError('Reviewed route callback rejected or invalid result')
        return result

    @staticmethod
    def candidate_legs(candidate,src,dst,reg,taught,pick,place,home,*,snapshot=None):
        """Validate native data locally. NOT a physical review or motion permit."""
        if not isinstance(candidate,RouteCandidate):
            raise ValueError('Expected in-memory native RouteCandidate, not preview JSON')
        if (candidate.source!=src or candidate.destination!=dst or
                candidate.registration_id!=reg['registration_id'] or candidate.taught_digest!=digest(taught) or
                not candidate.snapshot_digest or taught.get('preview_compatibility') is not None):
            raise ValueError('Candidate binding differs from current strict context')
        if snapshot is not None and (not isinstance(snapshot,dict) or digest(snapshot)!=candidate.snapshot_digest or
                snapshot.get('registration_id')!=candidate.registration_id):
            raise ValueError('Route observation binding mismatch')
        return SafetyService.native_sequence(candidate.native_legs(),pick,place,home)

    @staticmethod
    def prepare_route(review_route,src,dst,reg,taught,pick,place,home,candidate=None,*,observations=None):
        """Call an explicitly supplied real review operation at execution time; no default."""
        if not callable(review_route):
            raise RuntimeError('A real reviewed-route operation is required')
        if candidate is None:
            if observations is not None:
                raise RuntimeError('Observations require a bound candidate')
            route=review_route(src,dst,reg,taught,candidate=None,observations=None)
            return route,SafetyService.execution_legs(route,pick,place,home)
        initial = observations[0] if observations is not None else None
        if observations is not None and not isinstance(initial,dict):
            raise ValueError('Route observation binding mismatch')
        expected = [l.data() for l in SafetyService.candidate_legs(
            candidate,src,dst,reg,taught,pick,place,home,snapshot=initial)]
        if observations is not None:
            _,current=observations
            if current.get('registration_id')!=candidate.registration_id:
                raise ValueError('Route observation binding mismatch')
        route=review_route(src,dst,reg,taught,candidate=candidate,observations=observations)
        legs=SafetyService.execution_legs(route,pick,place,home)
        if [l.data() for l in legs]!=expected:
            raise ValueError('Reviewed route differs from native candidate; replan/review required')
        return route,legs

    @staticmethod
    def device_check(info, device):
        s = info['status']; m = info['motion']
        if (list(info['connection']) != list(device['connection']) or
            list(info['firmware']) != list(device['firmware']) or
            info['offset_mm'] != device['offset_mm'] or
            any(m[k] != device[k] for k in ('speed_mm_s', 'force_percent')) or
            not info['verified'] or not info['normal_mode'] or not s['ready'] or
            s['moving'] or s['emcy'] or s['error'] != 0):
            raise RuntimeError('Gripper profile or ready state changed')

    @staticmethod
    def execution_legs(route, pick, place, home):
        for name in ('recheck', 'check_end', 'check_environment', 'verify'):
            if not callable(getattr(route, name, None)):
                raise ValueError('Reviewed route missing callback: '+name)
        return SafetyService.native_sequence(route.legs,pick,place,home)

    @staticmethod
    def native_sequence(legs,pick,place,home):
        """Shared structural/endpoint validation; no device or review callbacks."""
        legs = RoutePlan.of(legs).execution_legs()
        if (tuple(x.name for x in legs) != LEG_NAMES or
            any(not isinstance(x, Leg) for x in legs) or
            tuple(x.kind for x in legs) != ('J','L','L','L','L','L','J')):
            raise ValueError('Unexpected commissioned leg sequence')
        if (not np.allclose(legs[1].pose, pick, atol=1e-8, rtol=0) or
            not np.allclose(legs[4].pose, place, atol=1e-8, rtol=0) or
            legs[-1].pose is not None or not np.allclose(legs[-1].q, home, atol=1e-8, rtol=0)):
            raise ValueError('Commissioned endpoints differ from taught pick/place/Home')
        return legs

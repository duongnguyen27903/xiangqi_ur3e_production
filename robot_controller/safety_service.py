"""Execution admission and device/route checks; no UI, planner or hardware writes."""
import numpy as np
from typing import Protocol
from robot_controller import pose_math
from robot_controller.route_plan import LEG_NAMES, Leg, RoutePlan, RouteCandidate
from calibration_identity import digest

class ReviewedRoute(Protocol):
    legs: object
    def recheck(self, ctl, pose, q, leg): ...
    def check_end(self, pose, q, leg): ...
    def check_environment(self, phase): ...
    def verify(self, phase, feedback): ...

class RouteAuthority(Protocol):
    def prepare(self, src, dst, reg, taught) -> ReviewedRoute: ...

class SafetyService:
    @staticmethod
    def authority_status(authority):
        """Describe exact callable contracts; capability is not route approval."""
        capabilities = {name: callable(getattr(authority, name, None))
                        for name in ('prepare', 'prepare_candidate', 'prepare_observed_candidate')}
        return {'configured': authority is not None,
                'type': type(authority).__name__ if authority is not None else None,
                **capabilities,
                'game_blocker': None if capabilities['prepare'] else
                    ('Chưa lắp bộ xét duyệt tuyến thực tế (authority=None).' if authority is None else
                     'Bộ xét duyệt tuyến chưa hỗ trợ hợp đồng game prepare().')}

    @staticmethod
    def admit(resources, game_owner, cancelled, confirmed, publishing, authority):
        if resources is not None:
            resources.require_cycle_access(game_owner)
        elif game_owner is not None:
            raise RuntimeError('Game cycle requires a shared ResourceManager')
        if cancelled(): raise RuntimeError('Game task cancelled before start')
        if not confirmed or publishing:
            raise RuntimeError('Supervised cycle confirmation required; game publishing must be off')
        status = SafetyService.authority_status(authority)
        if not (status['prepare'] or status['prepare_observed_candidate']):
            raise RuntimeError('No commissioned loaded-route authority; preview cannot execute')

    @staticmethod
    def checked_callback(callback, *args):
        # Existing callbacks may signal success by returning None (raise-on-fault).
        # Explicit False or an unexpected result is never a successful review.
        result=callback(*args)
        if result is not None and result is not True:
            raise RuntimeError('Reviewed route callback rejected or invalid result')
        return result

    @staticmethod
    def prepare_route(authority,src,dst,reg,taught,pick,place,home,candidate=None,*,observations=None):
        if candidate is None:
            if observations is not None or not callable(getattr(authority,'prepare',None)):
                raise RuntimeError('No independent route review for this execution path')
            route=authority.prepare(src,dst,reg,taught)
            return route,SafetyService.execution_legs(route,pick,place,home)
        if not isinstance(candidate,RouteCandidate):
            raise ValueError('Expected in-memory native RouteCandidate, not preview JSON')
        if (candidate.source!=src or candidate.destination!=dst or
                candidate.registration_id!=reg['registration_id'] or candidate.taught_digest!=digest(taught) or
                not candidate.snapshot_digest or taught.get('preview_compatibility') is not None):
            raise ValueError('Candidate binding differs from current strict context')
        expected=[l.data() for l in candidate.native_legs()]
        if observations is None:
            review=getattr(authority,'prepare_candidate',None)
            if not callable(review): raise RuntimeError('Independent authority cannot review native candidates')
            route=review(candidate,reg,taught)
        else:
            initial,current=observations
            if digest(initial)!=candidate.snapshot_digest or current.get('registration_id')!=candidate.registration_id:
                raise ValueError('Route observation binding mismatch')
            review=getattr(authority,'prepare_observed_candidate',None)
            if not callable(review): raise RuntimeError('Independent physical reviewer for observed native route not configured')
            route=review(candidate,reg,taught,initial,current)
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
        legs = RoutePlan.of(route.legs).execution_legs()
        if (tuple(x.name for x in legs) != LEG_NAMES or
            any(not isinstance(x, Leg) for x in legs) or
            tuple(x.kind for x in legs) != ('J','L','L','L','L','L','J')):
            raise ValueError('Unexpected commissioned leg sequence')
        if (not np.allclose(legs[1].pose, pick, atol=1e-8, rtol=0) or
            not np.allclose(legs[4].pose, place, atol=1e-8, rtol=0) or
            legs[-1].pose is not None or not np.allclose(legs[-1].q, home, atol=1e-8, rtol=0)):
            raise ValueError('Commissioned endpoints differ from taught pick/place/Home')
        return legs

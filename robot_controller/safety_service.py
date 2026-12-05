"""Execution admission and device/route checks; no UI, planner or hardware writes."""
import numpy as np
from typing import Protocol
from robot_controller import pose_math
from robot_controller.route_plan import LEG_NAMES, Leg, RoutePlan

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
    def admit(resources, game_owner, cancelled, confirmed, publishing, authority):
        if resources is not None:
            resources.require_cycle_access(game_owner)
        elif game_owner is not None:
            raise RuntimeError('Game cycle requires a shared ResourceManager')
        if cancelled(): raise RuntimeError('Game task cancelled before start')
        if not confirmed or publishing:
            raise RuntimeError('Supervised cycle confirmation required; game publishing must be off')
        if authority is None or not callable(getattr(authority, 'prepare', None)):
            raise RuntimeError('No commissioned loaded-route authority; preview cannot execute')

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

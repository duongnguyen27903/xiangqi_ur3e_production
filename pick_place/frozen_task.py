"""Immutable command data only; never authorizes or operates hardware."""
from dataclasses import dataclass
import hashlib
import json
import math

BOARD_NAMES = ('approach_source', 'lower_pick', 'lift_with_piece', 'transfer_with_piece', 'lower_place', 'lift_empty', 'home_J')
BOARD_KINDS = ('J', 'L', 'L', 'L', 'L', 'L', 'J')


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


@dataclass(frozen=True)
class FrozenStep:
    action: str
    device: str
    held: bool
    leg_index: int = -1
    target_mm: int = -1


@dataclass(frozen=True)
class FrozenTask:
    context_json: str
    steps: tuple
    route_digest: str

    @classmethod
    def build(cls, context):
        # JSON round-trip removes all references to mutable planner/scene objects.
        data = json.loads(canonical(context))
        route = data['route']
        legs = route['legs']
        offboard = route['destination'] == 'CAPTURE_DROP'
        names = BOARD_NAMES[:4] + BOARD_NAMES[-1:] if offboard else BOARD_NAMES
        kinds = ('J', 'L', 'L', 'J', 'J') if offboard else BOARD_KINDS
        if tuple(x['name'] for x in legs) != names or tuple(x['type'] for x in legs) != kinds:
            raise ValueError('Unexpected route structure')
        def vec(value):
            if not isinstance(value, list) or len(value) != 6 or any(type(x) not in (int, float) or not math.isfinite(x) for x in value):
                raise ValueError('Invalid six-axis target')
        for leg in legs:
            vec(leg['target_q_rad']); vec(leg['start_q_rad']); vec(leg['start_m_rad'])
            if leg['target_m_rad'] is not None: vec(leg['target_m_rad'])
            elif leg['type'] == 'L': raise ValueError('Missing Cartesian target')
            if not leg['sampled_q_rad']: raise ValueError('Missing route samples')
            for q in leg['sampled_q_rad']: vec(q)
        for field in ('linear_speed_m_s', 'joint_speed_rad_s', 'linear_accel_m_s2', 'joint_accel_rad_s2'):
            x = route[field]
            if type(x) not in (int, float) or not math.isfinite(x) or x <= 0:
                raise ValueError('Invalid motion settings')
        params = data['grip_parameters']
        for field in ('open_mm', 'close_mm', 'hold_mm', 'release_mm'):
            if type(params[field]) is not int or not 0 <= params[field] <= 130:
                raise ValueError('Invalid grip parameter')
        if not params['close_mm'] < params['hold_mm'] < params['open_mm'] or abs(params['release_mm']-params['open_mm']) > 1:
            raise ValueError('Invalid grip relation')
        steps = [FrozenStep('open_empty', 'GRIPPER', False, target_mm=params['open_mm'])]
        release_at = 4 if offboard else 5
        for i, name in enumerate(names):
            if i == 2: steps.append(FrozenStep('close_pick', 'GRIPPER', True, target_mm=params['close_mm']))
            if i == release_at: steps.append(FrozenStep('open_place', 'GRIPPER', False, target_mm=params['open_mm']))
            steps.append(FrozenStep(name, 'ARM', 2 <= i < release_at, leg_index=i))
        data['command_sequence'] = [dict(action=s.action, device=s.device, held=s.held, leg_index=s.leg_index, target_mm=s.target_mm) for s in steps]
        blob = canonical(data)
        return cls(blob, tuple(steps), hashlib.sha256(blob.encode()).hexdigest())

    def context(self):
        """Fresh detached copy for logging/assessment; cannot change frozen data."""
        return json.loads(self.context_json)

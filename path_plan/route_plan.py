"""Shared motion/preview data; never grants permission to execute or imports a driver."""
from dataclasses import dataclass
import numpy as np
from geometry import pose_math

@dataclass
class Leg:
    name: str
    kind: str
    pose: object
    q: np.ndarray

    def data(self):
        return {'name':self.name,'type':self.kind,'target_m_rad':None if self.pose is None else self.pose.tolist(),'target_q_rad':self.q.tolist()}


# Structural contract only. Authority, environment and device checks remain separate.
LEG_NAMES=('approach_source','lower_pick','lift_with_piece','transfer_with_piece','lower_place','lift_empty','home_J')

@dataclass(frozen=True)
class RoutePlan:
    """Ordered legs; carries no permission and never executes hardware."""
    legs: tuple

    @classmethod
    def of(cls, legs):
        return cls(tuple(legs))

    def native_report(self):
        return [{**l.data(),'start_q_rad':l.start_q.tolist(),'start_m_rad':l.start_pose.tolist(),
                 'min_proxy_gap_mm':round(l.gap_mm,3),'closest_proxy_pair':l.closest_pair,
                 'sampled_q_rad':[q.tolist() for q in l.samples]} for l in self.legs]

    @staticmethod
    def offline_leg(name, kind, path):
        # Keep the legacy report shape: these paths are NOT MoveJ/MoveL legs.
        samples=list(path)
        if not samples: raise ValueError('Empty offline preview leg')
        leg=Leg(name,kind,None,samples[-1]); leg.samples=samples
        return leg

    def offline_report(self):
        return [{'name':l.name,'type':l.kind,'preview_q_rad':[q.tolist() for q in l.samples]}
                for l in self.legs]

    def execution_legs(self):
        """Reject non-executable kinds before any move. This is NOT physical route verification."""
        for leg in self.legs:
            if not isinstance(leg,Leg) or leg.kind not in ('J','L'):
                raise ValueError('Unsupported execution leg; preview path cannot execute')
            if not isinstance(leg.name,str) or not leg.name:
                raise ValueError('Missing leg name')
            pose_math.vec(leg.q)
            if leg.pose is not None: pose_math.vec(leg.pose)
            if leg.kind=='L' and leg.pose is None: raise ValueError('Missing Cartesian pose')
        return self.legs



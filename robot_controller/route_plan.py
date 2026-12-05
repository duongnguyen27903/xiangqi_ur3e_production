"""Shared motion/preview data; never grants permission to execute or imports a driver."""
from dataclasses import dataclass
import numpy as np
from robot_controller import pose_math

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


@dataclass(frozen=True)
class RouteCandidate:
    """Immutable in-memory native planner candidate; NOT reviewed or authorized.

    Tuple storage prevents mutation of native Leg arrays after handoff. No
    JSON loader, no hardware dependency. Scene digest is identity, not freshness.
    """
    source: str
    destination: str
    registration_id: str
    taught_digest: str
    snapshot_digest: str
    targets: tuple

    @classmethod
    def from_native(cls, legs, source, destination, registration_id, taught_digest, snapshot_digest):
        native=RoutePlan.of(legs).execution_legs()
        if tuple(l.name for l in native)!=LEG_NAMES or tuple(l.kind for l in native)!=('J','L','L','L','L','L','J'):
            raise ValueError('Candidate requires seven native pick/place legs')
        if not all(isinstance(x,str) and x for x in (source,destination,registration_id,taught_digest,snapshot_digest)) or source==destination:
            raise ValueError('Invalid candidate binding')
        return cls(source,destination,registration_id,taught_digest,snapshot_digest,
                   tuple((l.name,l.kind,None if l.pose is None else tuple(map(float,l.pose)),tuple(map(float,l.q))) for l in native))

    def native_legs(self):
        legs=tuple(Leg(n,k,None if p is None else np.array(p,float),np.array(q,float)) for n,k,p,q in self.targets)
        return RoutePlan.of(legs).execution_legs()

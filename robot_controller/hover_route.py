"""A0-only route selection; no production route authority."""
import numpy as np
from robot_controller.pose_math import vec
from robot_controller.cartesian_motion import segment, PlanRejected

def plan(control,start,q,target,bounds,home=None):
    try:
        segment(control,start,target,q,bounds)
        return [('A0_HOVER',target)]
    except PlanRejected as direct:
        if home is None: raise PlanRejected(f'Direct route rejected: {direct}; no taught Home') from direct
        # Fallback is planned completely before sending ANY move.
        hp=vec(home['pose']); hq=vec(home['q'])
        qh=segment(control,start,hp,q,bounds)
        if np.max(abs(qh-hq))>.10: raise PlanRejected('Home IK branch differs from taught Home')
        segment(control,hp,target,qh,bounds)
        return [('HOME',hp),('A0_HOVER',target)]

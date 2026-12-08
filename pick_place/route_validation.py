"""Native query-only checks on an already generated route. Never issues motion.
No approval for held geometry or actual environment is implied.
"""
import numpy as np
from geometry import pose_math
from path_plan.adaptive_motion import NativePlanner
from path_plan.proxy_geometry import ProxyModel
from path_plan.route_plan import Leg, RoutePlan
from board.work_height import height_report, require_tcp_height
from path_plan.offline_pick_place import LOW

class QueryOnly:
    """Expose only the existing IK/limit queries, not control/session methods."""
    __slots__=('__queries',)
    def __init__(self, ctl):
        self.__queries={name:getattr(ctl,name) for name in ('getInverseKinematicsHasSolution','getInverseKinematics','isPoseWithinSafetyLimits','isJointsWithinSafetyLimits')}
    def __getattr__(self,name):
        try:return self.__queries[name]
        except KeyError:raise AttributeError(name) from None


def materialize(rows):
    legs=[]
    for row in rows:
        leg=Leg(row['name'],row['type'],None if row['target_m_rad'] is None else pose_math.vec(row['target_m_rad']).copy(),pose_math.vec(row['target_q_rad']).copy())
        leg.start_pose=pose_math.vec(row['start_m_rad']).copy();leg.start_q=pose_math.vec(row['start_q_rad']).copy()
        leg.samples=[pose_math.vec(q).copy() for q in row['sampled_q_rad']]
        leg.gap_mm=row['min_proxy_gap_mm'];leg.closest_pair=row['closest_proxy_pair'];legs.append(leg)
    return RoutePlan.of(legs).execution_legs()

class NativeRouteValidator:
    def __init__(self,ctl,plan,board):
        self.query=QueryOnly(ctl)
        self.plan=plan
        self.model=ProxyModel(float(board['contact_z_mm'])/1000,float(board['piece_height_mm'])/1000)

    def _checker(self,p,q):
        return NativePlanner(self.query,p,q,pose_math.vec(self.plan['home_q_rad']),self.plan['transit_z_mm']/1000,self.model,lambda *args:[],margin_mm=self.plan['planning_settings'][1])

    def recheck(self,p,q,leg):
        require_tcp_height(p)
        if leg.pose is not None: require_tcp_height(leg.pose)
        checker=self._checker(p,q)
        if leg.name not in LOW:checker.recheck(p,q,leg);return
        if not pose_math.arrived(p,leg.start_pose) or np.max(abs(q-leg.start_q))>.02:raise RuntimeError('Low leg start changed')
        end,samples=checker.linear_samples(p,leg.pose,q)
        if np.max(abs(end-leg.q))>.02:raise RuntimeError('Low leg native IK branch changed')
        # Preserve application height screening on native sample results.
        row={**leg.data(),'start_m_rad':p.tolist(),'sampled_q_rad':[x.tolist() for x in samples]}
        if not height_report(row)['height_condition_met']:raise RuntimeError('Native sample TCP height limit')

    @staticmethod
    def check_end(p,q,leg):
        NativePlanner.check_end(p,q,leg)

    def validate(self,legs,start,q):
        """Validate every candidate leg before command dispatch. No replanning."""
        p=pose_math.vec(start);q=pose_math.vec(q)
        for leg in legs:
            if not pose_math.arrived(p,leg.start_pose) or np.max(abs(q-leg.start_q))>.02:raise RuntimeError('Candidate chain/start mismatch')
            self.recheck(p,q,leg)
            # Verify nominal sampled joint values against native limits too.
            for sample in leg.samples:
                if not self.query.isJointsWithinSafetyLimits(sample.tolist()):raise RuntimeError('Native limit rejects candidate sample')
            q=leg.q.copy()
            if leg.pose is not None:p=leg.pose.copy()
        return {'native_validated':True,'checked_legs':[leg.name for leg in legs],'physical_clearance_validated':False}

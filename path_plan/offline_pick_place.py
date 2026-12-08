"""Pure nominal route candidate generation. No device, configuration I/O or permission.
All poses are m/rad; board policy is mm. Native validation is separate.
"""
import math
import numpy as np
import cv2
from geometry import pose_math
from geometry.nominal_kinematics import nominal_ik, sample_edge
from path_plan.proxy_geometry import ProxyModel
from path_plan.route_plan import Leg, RoutePlan
from path_plan.planning_context import RouteRejected
from board.work_height import require_tcp_height, height_report

HEIGHTS=(20,30,50,75,100,150)
NAMES=('approach_source','lower_pick','lift_with_piece','transfer_with_piece','lower_place','lift_empty','home_J')
KINDS=('J','L','L','L','L','L','J')
LOW=frozenset(('lower_pick','lift_with_piece','lower_place','lift_empty'))

class OfflinePlanner:
    def __init__(self, start, q, home, model, seeds, margin, rank):
        self.pos=pose_math.vec(start).copy(); self.q=pose_math.vec(q).copy()
        self.home=pose_math.vec(home).copy(); self.model=model; self.seeds=seeds
        self.margin=margin/1000; self.rank=rank; self.legs=[]; self.cache={}

    def solve(self, pose, seed):
        pose=pose_math.vec(pose); seed=pose_math.vec(seed)
        key=(tuple(pose),tuple(seed))
        if key not in self.cache:
            solutions=nominal_ik(pose,[seed],max_seeds=1)
            self.cache[key]=None if not solutions else solutions[0].copy()
        q=self.cache[key]
        if q is None: raise RouteRejected('Nominal IK did not converge')
        return q.copy()

    @staticmethod
    def samples(a,b):
        qs=sample_edge(a,b,step=.035)
        if any(np.max(np.abs(q))>2*np.pi+1e-9 for q in qs):
            raise RouteRejected('Nominal joint range exceeded; not native safety limits')
        return qs

    def record(self,name,kind,pose,q,samples):
        gap,reason=min((self.model.check(x) for x in samples),key=lambda x:x[0])
        if name not in LOW and gap<self.margin:
            raise RouteRejected(f'Nominal proxy gap {gap*1000:.2f} mm at {reason}')
        leg=Leg(name,kind,None if pose is None else pose.copy(),q.copy())
        leg.start_pose=self.pos.copy();leg.start_q=self.q.copy()
        leg.samples=[x.copy() for x in samples];leg.gap_mm=gap*1000;leg.closest_pair=reason
        self.legs.append(leg);self.q=q.copy()
        if pose is not None:self.pos=pose.copy()

    def approach(self,pose,cell,h):
        options=[]
        for seed in [self.q,*self.seeds(cell,h),self.home]:
            try:
                q=self.solve(pose,seed)
                if not any(np.max(abs(q-a))<1e-4 for a in options):options.append(q)
            except RouteRejected:continue
        options.sort(key=lambda q:np.linalg.norm(q-self.q)); rank=self.rank
        for q in options:
            try:
                qs=self.samples(self.q,q)
                if min(self.model.check(x)[0] for x in qs)<self.margin:continue
                if rank:rank-=1;continue
                self.record(NAMES[0],'J',pose,q,qs);return
            except RouteRejected:continue
        raise RouteRejected('No nominal approach branch')

    def linear(self,name,target):
        target=pose_math.vec(target); start=self.pos.copy();q=self.q.copy()
        R0=cv2.Rodrigues(start[3:])[0];R1=cv2.Rodrigues(target[3:])[0]
        w=cv2.Rodrigues(R0.T@R1)[0].reshape(3)
        steps=max(1,math.ceil(np.linalg.norm(target[:3]-start[:3])/.005),math.ceil(np.linalg.norm(w)/.02))
        qs=[q.copy()]
        for i in range(1,steps+1):
            t=i/steps;p=np.r_[start[:3]+t*(target[:3]-start[:3]),cv2.Rodrigues(R0@cv2.Rodrigues(w*t)[0])[0].reshape(3)]
            nq=self.solve(p,q)
            if np.max(abs(nq-q))>.35:raise RouteRejected('Nominal IK branch discontinuity')
            qs.extend(self.samples(q,nq)[1:]);q=nq
        self.record(name,'L',target,q,qs)

    def joint_target(self,name,pose,q):
        self.record(name,'J',pose,q,self.samples(self.q,q))


def plan_candidate(*,source,start,q,home,pick,place,tcp,board,settings,seed_provider,drop_q=None):
    """Return detached sampled candidate. Does not certify native or physical clearance."""
    start,q,home,pick,place,tcp=map(pose_math.vec,(start,q,home,pick,place,tcp))
    if not np.allclose(tcp,[0,0,.175,0,0,0],rtol=0,atol=1e-6):
        raise ValueError('Nominal model requires the existing 175 mm tool-Z TCP')
    if np.max(abs(q-home))>.01:raise ValueError('Planning requires Home snapshot')
    require_tcp_height(start);require_tcp_height(pick);require_tcp_height(place)
    preferred,margin=map(float,settings)
    if not math.isfinite(preferred) or not math.isfinite(margin) or margin<=0:raise ValueError('Invalid planning settings')
    contact=float(board['contact_z_mm']);piece=float(board['piece_height_mm'])
    if not all(map(math.isfinite,(contact,piece))) or piece<=0:raise ValueError('Invalid board model')
    model=ProxyModel(contact/1000,piece/1000); attempts=[]
    for h in sorted({preferred,*[float(x) for x in HEIGHTS if x<=preferred]},reverse=True):
        z=(contact+h)/1000
        if z<=max(pick[2],(contact+piece)/1000,place[2] if drop_q is None else pick[2]):continue
        for rank in range(3):
            try:
                pl=OfflinePlanner(start,q,home,model,seed_provider,margin,rank)
                a=pick.copy();a[2]=z
                pl.approach(a,source,h);pl.linear(NAMES[1],pick);pl.linear(NAMES[2],a)
                if drop_q is not None:
                    taught=pose_math.vec(drop_q);sol=pl.solve(place,taught)
                    if np.max(abs(sol-taught))>.02:raise RouteRejected('Nominal capture-drop taught branch mismatch')
                    pl.joint_target(NAMES[3],place,sol)
                    names,kinds=NAMES[:4]+NAMES[-1:],('J','L','L','J','J')
                else:
                    b=place.copy();b[2]=z
                    pl.linear(NAMES[3],b);pl.linear(NAMES[4],place);pl.linear(NAMES[5],b)
                    names,kinds=NAMES,KINDS
                pl.joint_target('home_J',None,home)
                if tuple(x.name for x in pl.legs)!=names or tuple(x.kind for x in pl.legs)!=kinds:raise RouteRejected('Incomplete route')
                rows=RoutePlan.of(pl.legs).native_report()
                if not all(height_report(row)['height_condition_met'] for row in rows):raise RouteRejected('Nominal TCP height limit')
                return {'legs':rows,'transit_z_mm':z*1000,'planning_backend':'offline_nominal_ur3e','native_validated':False,'motion_authorized':False}
            except RouteRejected as exc:attempts.append(str(exc))
    raise RouteRejected('No offline candidate: '+'; '.join(attempts[-6:]))

"""V7.22: OFFLINE research planner. Never imports RTDE or sends motion.
Nominal UR3e DH + approximate capsule geometry, not safety-rated collision model.
Native survey poses remain candidates, never permissions. All generated paths are previews.
"""
import heapq
import math
import json
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation

from project_config import DEFAULT_HOME_DEG
from robot_controller.nominal_kinematics import DH, vec, frames, fk, pose_error, segment_distance, nominal_ik, sample_edge
from robot_controller.proxy_geometry import ProxyModel
from robot_controller.planning_context import CELLS, Candidate, load_candidates
from robot_controller.route_plan import RoutePlan

HOME = np.deg2rad(DEFAULT_HOME_DEG)  # historical offline default, not a motion target
NOTICE = ('OFFLINE ONLY: nominal UR3e geometry, estimated capsule sizes, unknown real gripper/obstacles; '
          'not a validated collision-free path, not a robot program, not authorized for motion.')






















def edge(model,a,b,cartesian=False):
    samples=sample_edge(a,b)
    if cartesian:
        start=fk(a); end=fk(b); R0=Rotation.from_rotvec(start[3:]);R1=Rotation.from_rotvec(end[3:]); delta=(R0.inv()*R1).as_rotvec()
        # Preview fidelity tolerance only, not a safety limit. Local joint interpolants approximate MoveL.
        for i,q in enumerate(samples):
            t=i/(len(samples)-1); pose=fk(q)
            if np.linalg.norm(pose[:3]-(start[:3]+t*(end[:3]-start[:3])))>.004:return False
            if ( (R0*Rotation.from_rotvec(delta*t)).inv()*Rotation.from_rotvec(pose[3:]) ).magnitude()>.035:return False
    return all(model.valid(q) for q in samples)


def rrt_connect(model,a,b,iterations=350,seed=22):
    """Bounded bidirectional RRT-Connect, joint-space preview only."""
    a,b=vec(a),vec(b)
    if not(model.valid(a) and model.valid(b)):return None
    if edge(model,a,b):return [a,b]
    rng=np.random.default_rng(seed); trees=[([a],[-1]),([b],[-1])]; flipped=False
    def extend(tree,target):
        qs,parents=tree; idx=int(np.argmin(np.linalg.norm(np.array(qs)-target,axis=1))); d=target-qs[idx]; norm=np.linalg.norm(d)
        if norm<1e-9:return idx,True
        q=qs[idx]+d*min(1.,.28/norm)
        if not edge(model,qs[idx],q):return None,False
        qs.append(q);parents.append(idx);return len(qs)-1,norm<=.28
    def trace(tree,i):
        qs,par=tree; path=[]
        while i>=0:path.append(qs[i]);i=par[i]
        return path[::-1]
    lo=np.maximum(-2*np.pi,np.minimum(a,b)-1.6);hi=np.minimum(2*np.pi,np.maximum(a,b)+1.6)
    for i in range(iterations):
        t=trees[1][0][0] if i%5==0 else rng.uniform(lo,hi)
        idx,_=extend(trees[0],t)
        if idx is not None:
            target=trees[0][0][idx]
            for _ in range(60):
                j,done=extend(trees[1],target)
                if j is None:break
                if done:
                    path=trace(trees[0],idx)+trace(trees[1],j)[-2::-1]
                    if flipped:path=path[::-1]
                    return path
        trees.reverse();flipped=not flipped
    return None


class Planner:
    def __init__(self,data,expected_registration=None,model=None,home=HOME):
        self.data=data; self.nodes=load_candidates(data,expected_registration); self.model=model or ProxyModel();self.home=vec(home)
        self.pose_by_key={(r['cell'],r['z_add_mm']):vec(r['pose_m_rad']) for r in data['rows']}
    def candidates(self,cell,h,extra=False):
        k=(cell,h); out=list(self.nodes[k]); p=self.pose_by_key[k]
        if extra:
            seeds=[a.q for a in out]+[vec(a['q_rad']) for a in self.data['seeds']]
            # Explore elbow sign, wrist branch and shoulder branch, independently of qnear.
            for a in list(seeds)[:3]:
                for base,elbow,wrist in ((0,-1,1),(math.pi,1,-1),(0,1,-1),(math.pi,-1,-1)):
                    q=a.copy();q[0]=(q[0]+base+np.pi)%(2*np.pi)-np.pi;q[2]*=elbow;q[4]*=wrist;seeds.append(q)
            for q in nominal_ik(p,seeds,16):
                if not any(np.max(np.abs((q-a.q+np.pi)%(2*np.pi)-np.pi))<.03 for a in out):out.append(Candidate(cell,h,q,p,'nominal_multistart',False))
        return sorted(out,key=lambda a:(not self.model.valid(a.q),not a.native,-self.model.check(a.q)[0]))
    def coverage(self):
        rows=[]
        for cell in CELLS:
            native=[]; proxy=[]
            for h in (20,30,50,75,100,150):
                candidates=self.nodes[cell,h]
                if candidates:native.append(h)
                if any(self.model.valid(a.q) for a in candidates):proxy.append(h)
            rows.append({'cell':cell,'native_heights':native,'proxy_clear_heights':proxy,'proxy_clearance_known_real':False})
        return {'registration_id':self.data['registration_id'],'native_cells':sum(bool(r['native_heights']) for r in rows),'proxy_cells':sum(bool(r['proxy_clear_heights']) for r in rows),'rows':rows,'motion_authorized':False,'notice':NOTICE}
    def approaches(self,cell,work_h,extra=False):
        # Prefer +50 when possible, then other surveyed heights; never assume a fixed transit.
        lows=[a for a in self.candidates(cell,work_h,extra) if self.model.valid(a.q)]
        out=[]
        for h in (50,75,100,150,30,20):
            if h<=work_h:continue
            for high in self.candidates(cell,h,False):
                if not self.model.valid(high.q):continue
                for low in lows:
                    if edge(self.model,high.q,low.q,cartesian=True):
                        out.append((high,low))
        return out
    def transfer(self,a,b):
        # A graph over adjacent grid positions at one height, preserving vertical tool orientation.
        # No arbitrary joint-space rotations while simulating a carried piece.
        if a.height!=b.height:return None
        h=a.height;start=(a.cell,-1);goal=(b.cell,-2); nodes={start:a,goal:b}
        for cell in CELLS:
            for i,c in enumerate(self.nodes[cell,h]):
                if self.model.valid(c.q):nodes[cell,i]=c
        bycell={c:[] for c in CELLS}
        for k in nodes:bycell[k[0]].append(k)
        pq=[(0.,start)];dist={start:0.};prev={};expanded=set()
        while pq:
            cost,k=heapq.heappop(pq)
            if k in expanded:continue
            if k==goal:
                path=[k]
                while k!=start:k=prev[k];path.append(k)
                return [nodes[x].q for x in path[::-1]]
            expanded.add(k); c=k[0];x=ord(c[0]);y=int(c[1]);neigh=[c]
            for dx,dy in ((1,0),(-1,0),(0,1),(0,-1)):
                if 65<=x+dx<=74 and 0<=y+dy<=8:neigh.append(chr(x+dx)+str(y+dy))
            for nc in neigh:
                for n in bycell[nc]:
                    if n in expanded or n==k:continue
                    q=nodes[k].q; t=nodes[n].q
                    d=float(np.linalg.norm(t-q)); new=cost+d
                    if new>=dist.get(n,math.inf) or not edge(self.model,q,t,cartesian=True):continue
                    dist[n]=new;prev[n]=k;heapq.heappush(pq,(new,n))
        return None
    def plan(self,source,dest=None,work_h=20,extra=False):
        if source not in CELLS or (dest is not None and dest not in CELLS):raise ValueError('Invalid cell')
        if work_h not in (20,30,50):raise ValueError('Preview height must be 20, 30, or 50')
        report={'source':source,'destination':dest,'work_z_add_mm':work_h,'motion_authorized':False,'motion_command_attempted':False,'notice':NOTICE,'registration_id':self.data['registration_id'],'status':'no_preview_found','legs':[], 'native_path_validated':False,'real_collision_validated':False,'gripper_actuated':False}
        src=self.approaches(source,work_h,extra); dst=self.approaches(dest,work_h,extra) if dest else []
        report['source_approaches']=len(src);report['destination_approaches']=len(dst)
        # bounded search, ranked by distance from Home; direct before RRT
        src.sort(key=lambda ab: (not ab[0].native or not ab[1].native,np.linalg.norm(ab[0].q-self.home)))
        def leg(name,kind,path):return RoutePlan.of([RoutePlan.offline_leg(name,kind,path)]).offline_report()[0]
        for high,low in src:
            path=rrt_connect(self.model,self.home,high.q,iterations=120)
            if path is None:continue
            legs=[leg('home_to_source','J_preview',path),leg('source_lower','L_sample_preview',[high.q,low.q]),leg('source_lift','L_sample_preview',[low.q,high.q])]
            if dest:
                for dh,dl in dst:
                    if dh.height!=high.height:continue
                    transfer=self.transfer(high,dh)
                    if transfer is None:continue
                    ret=rrt_connect(self.model,dh.q,self.home,iterations=120)
                    if ret is None:continue
                    legs+= [leg('transfer','L_grid_preview',transfer),leg('destination_lower','L_sample_preview',[dh.q,dl.q]),leg('destination_lift','L_sample_preview',[dl.q,dh.q]),leg('return_home','J_preview',ret)]
                    report.update(status='proxy_preview_found',transit_z_add_mm=high.height,legs=legs,survey_endpoints_only=all(x.native for x in (high,low,dh,dl)))
                    return self.annotate(report)
            else:
                report.update(status='proxy_preview_found',transit_z_add_mm=high.height,legs=legs+[leg('return_home','J_preview',path[::-1])],survey_endpoints_only=high.native and low.native)
                return self.annotate(report)
        return report

    def annotate(self,report):
        minimum=(math.inf,'','')
        for leg in report['legs']:
            points=leg['preview_q_rad']; gap=(math.inf,'')
            for a,b in zip(points,points[1:]):
                for q in sample_edge(a,b):
                    current=self.model.check(q)
                    if current[0]<gap[0]:gap=current
            leg['min_proxy_gap_mm']=round(gap[0]*1000,3);leg['closest_proxy_pair']=gap[1]
            if gap[0]<minimum[0]:minimum=(gap[0],gap[1],leg['name'])
        report.update(min_proxy_gap_mm=round(minimum[0]*1000,3),closest_proxy_pair=minimum[1],closest_proxy_leg=minimum[2])
        return report

    def route_coverage(self,work_h=20,progress=lambda n,total:None):
        rows=[]
        for i,cell in enumerate(CELLS):
            r=self.plan(cell,work_h=work_h)
            rows.append({k:r.get(k) for k in ('source','status','transit_z_add_mm','min_proxy_gap_mm','closest_proxy_pair')})
            progress(i+1,len(CELLS))
        return {'registration_id':self.data['registration_id'],'work_z_add_mm':work_h,'preview_cells':sum(r['status']=='proxy_preview_found' for r in rows),'total_cells':90,'rows':rows,'motion_authorized':False,'native_path_validated':False,'real_collision_validated':False,'notice':NOTICE}


def report_file(path):return json.loads(Path(path).read_text(encoding='utf-8'))

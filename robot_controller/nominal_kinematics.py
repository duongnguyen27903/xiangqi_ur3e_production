"""Nominal research geometry/IK. Translation in m, angles in rad. No hardware or planner."""
import math
import numpy as np
from scipy.spatial.transform import Rotation
from scipy.optimize import least_squares

DH = ((0,.15185,math.pi/2),(-.24355,0,0),(-.2132,0,0),(0,.13105,math.pi/2),(0,.08535,-math.pi/2),(0,.0921,0))

def vec(x):
    a=np.asarray(x,dtype=float)
    if a.shape!=(6,) or not np.isfinite(a).all(): raise ValueError('Expected six finite values')
    return a

def frames(q,tcp=.175):
    T=np.eye(4); f=[T.copy()]
    for th,(a,d,al) in zip(vec(q),DH):
        c,s=math.cos(th),math.sin(th); C,S=math.cos(al),math.sin(al)
        T=T@np.array(((c,-s*C,s*S,a*c),(s,c*C,-c*S,a*s),(0,S,C,d),(0,0,0,1)))
        f.append(T.copy())
    tip=T.copy(); tip[:3,3]+=tcp*T[:3,2]; f.append(tip)
    return f

def fk(q):
    f=frames(q)[-1]; return np.r_[f[:3,3],Rotation.from_matrix(f[:3,:3]).as_rotvec()]

def pose_error(q,p):
    t=frames(q)[-1]; r=Rotation.from_rotvec(p[3:]).as_matrix()
    return float(np.linalg.norm(t[:3,3]-p[:3])),float(Rotation.from_matrix(r.T@t[:3,:3]).magnitude())

def segment_distance(a,b,c,d):
    # Minimum of boundary projections and the interior stationary point.
    u=b-a; v=d-c; w=a-c; uu=float(u@u); vv=float(v@v); uv=float(u@v)
    def point(x,y,z):
        e=z-y; den=float(e@e); t=np.clip(float((x-y)@e)/den,0,1) if den>1e-14 else 0.
        return float(np.linalg.norm(x-y-t*e))
    m=min(point(a,c,d),point(b,c,d),point(c,a,b),point(d,a,b))
    det=uu*vv-uv*uv
    if det>1e-14:
        uw=float(u@w); vw=float(v@w); s=(uv*vw-vv*uw)/det; t=(uu*vw-uv*uw)/det
        if 0<=s<=1 and 0<=t<=1: m=min(m,float(np.linalg.norm(w+s*u-t*v)))
    return m

def nominal_ik(p,seeds,max_seeds=12):
    """Extra nominal solutions, NEVER marked controller-validated."""
    p=vec(p); R=Rotation.from_rotvec(p[3:]).as_matrix()
    def residual(q):
        t=frames(q)[-1]; return np.r_[10*(t[:3,3]-p[:3]),Rotation.from_matrix(R.T@t[:3,:3]).as_rotvec()]
    out=[]
    for seed in seeds[:max_seeds]:
        q0=np.clip(vec(seed),-2*np.pi+1e-6,2*np.pi-1e-6)
        sol=least_squares(residual,q0,bounds=(-2*np.pi,2*np.pi),max_nfev=100,ftol=1e-9,xtol=1e-9,gtol=1e-9)
        pe,re=pose_error(sol.x,p)
        if pe>.0002 or re>.001: continue
        if not any(np.max(np.abs((sol.x-q+np.pi)%(2*np.pi)-np.pi))<.02 for q in out):out.append(sol.x)
    return out

def sample_edge(a,b,step=.06):
    a=vec(a); b=vec(b); n=max(2,math.ceil(np.max(np.abs(b-a))/step))
    return [a+(b-a)*i/n for i in range(n+1)]

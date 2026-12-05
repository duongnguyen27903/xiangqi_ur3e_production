"""Controller IK/limit queries only; injected controller, never connects or moves. m/rad."""
import math
import numpy as np
import cv2
from robot_controller import pose_math

def at_home(q, home):
    return bool(np.max(np.abs(pose_math.vec(q)-pose_math.vec(home))) <= .01)

def joint_limits(ctl, start_q, end_q):
    # Sample joint interpolation for native safety limits, not swept geometry.
    n=max(1,math.ceil(float(np.max(np.abs(end_q-start_q)))/.10))
    for i in range(1,n+1):
        sample=start_q+(end_q-start_q)*i/n
        if not ctl.isJointsWithinSafetyLimits(sample.tolist()):
            raise ValueError(f'Controller joint limits: sample {i}/{n}, q={sample.tolist()}')

def ik(ctl, p, q):
    if not ctl.getInverseKinematicsHasSolution(p.tolist(),q.tolist()):
        raise ValueError(f'No IK solution at pose {p.tolist()}')
    if not ctl.isPoseWithinSafetyLimits(p.tolist()):
        raise ValueError(f'Pose outside native safety limits: {p.tolist()}')
    out=pose_math.vec(ctl.getInverseKinematics(p.tolist(),q.tolist()))
    if not ctl.isJointsWithinSafetyLimits(out.tolist()):
        raise ValueError(f'IK joint solution outside native limits: {out.tolist()}')
    return out

def linear_screen(ctl, start, end, q):
    # Same SO(3) interpolation as old screening, but record the failing sample.
    R0=cv2.Rodrigues(start[3:])[0]; R1=cv2.Rodrigues(end[3:])[0]
    w=cv2.Rodrigues(R0.T@R1)[0].reshape(3)
    steps=max(1,math.ceil(np.linalg.norm(end[:3]-start[:3])/.01),math.ceil(np.linalg.norm(w)/.02))
    for i in range(1,steps+1):
        t=i/steps
        p=np.r_[start[:3]+t*(end[:3]-start[:3]),cv2.Rodrigues(R0@cv2.Rodrigues(w*t)[0])[0].reshape(3)]
        try: q=ik(ctl,p,q)
        except Exception as e: raise ValueError(f'Cartesian sample {i}/{steps}: {e}') from e
    return q

def probe(ctl, pose, seeds):
    """Check the actual controller, not a nominal URDF. Pose limit API is not seed-specific."""
    p=pose_math.vec(pose).tolist()
    attempts=[]
    native=bool(ctl.isPoseWithinSafetyLimits(p))
    for name, seed in seeds:
        qnear=pose_math.vec(seed).tolist()
        has=bool(ctl.getInverseKinematicsHasSolution(p,qnear))
        a={'seed':name,'ik':has,'q_rad':None,'joint_limits':None}
        if has:
            q=pose_math.vec(ctl.getInverseKinematics(p,qnear)).tolist()
            a.update(q_rad=q,joint_limits=bool(ctl.isJointsWithinSafetyLimits(q)))
        attempts.append(a)
    valid=[a for a in attempts if a['ik'] and a['joint_limits']]
    if not any(a['ik'] for a in attempts): status='no_ik'
    elif not native: status='pose_limit'
    elif not valid: status='joint_limit'
    else: status='candidate'
    return {'status':status,'native_pose_limits':native,'attempts':attempts,
            'candidate_q_rad':valid[0]['q_rad'] if status=='candidate' else None,
            'collision_status':'unknown','motion_authorized':False}

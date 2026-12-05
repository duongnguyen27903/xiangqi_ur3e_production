"""Sampled Cartesian screening and execution. Native limits are not collision verification."""
import math
import time
import cv2
import numpy as np
from robot_controller.pose_math import vec, angle, arrived, inside
from robot_controller.motion_settings import SPEED, ACCEL
from robot_controller import ur3e_driver

class PlanRejected(ValueError):
    pass


def segment(control, start, end, q_start, bounds):
    """Screen sampled Cartesian route, not a collision checker or safety function."""
    start,end,q=vec(start),vec(end),vec(q_start)
    # interpolate orientation on SO(3), not raw rotation vectors near pi
    R0=cv2.Rodrigues(start[3:])[0]; R1=cv2.Rodrigues(end[3:])[0]
    w=cv2.Rodrigues(R0.T@R1)[0].reshape(3)
    steps=max(1,math.ceil(np.linalg.norm(end[:3]-start[:3])/.01),math.ceil(np.linalg.norm(w)/.02))
    # A full half-turn needs up to 158 orientation samples at 0.02 rad.
    # Keep the existing translation-length guard, not a cap on rotation samples.
    if bounds is not None and np.linalg.norm(end[:3]-start[:3])>1.5: raise PlanRejected('Route too long for one-shot test')
    if bounds is not None and not inside(start,bounds): raise PlanRejected('Start outside hover test envelope / below minimum height; use Pendant to reach a clear elevated pose first')
    for i in range(1,steps+1):
        t=i/steps; p=np.r_[start[:3]+t*(end[:3]-start[:3]),cv2.Rodrigues(R0@cv2.Rodrigues(w*t)[0])[0].reshape(3)]
        if bounds is not None and not inside(p,bounds): raise PlanRejected('Route outside hover test envelope')
        if not control.isPoseWithinSafetyLimits(p.tolist()) or not control.getInverseKinematicsHasSolution(p.tolist(),q.tolist()):
            raise PlanRejected('Pose outside controller limits or no IK solution')
        next_q=vec(control.getInverseKinematics(p.tolist(),q.tolist()))
        if not control.isJointsWithinSafetyLimits(next_q.tolist()) or (bounds is not None and np.max(np.abs(next_q-q))>.20):
            raise PlanRejected('Joint limits or discontinuous IK branch')
        q=next_q
    return q


def execute(control,rr,start,q,route,bounds,check_identity,telemetry=None,screened_q=None,speed=SPEED,accel=ACCEL):
    for name,target in route:
        check_identity()
        p,actual_q,_=ur3e_driver.state(rr,True)
        if not arrived(p,start) or np.max(abs(actual_q-q))>.05:
            raise RuntimeError('Start changed since planning; re-plan manually')
        expected_q=segment(control,p,target,actual_q,bounds) if screened_q is None else screened_q
        screened_q=None # applies only to the first segment
        # Allow time for rotation even for a nearly stationary TCP position.
        # 0.25 m/rad is a conservative timing heuristic, not a safety limit.
        travel=max(np.linalg.norm(p[:3]-target[:3]), .25*angle(p,target))
        timeout=max(15.,travel/speed*3+10., 3*(2*math.sqrt(travel/accel))+10.)
        deadline=time.monotonic()+timeout
        try:
            print('MOVING',name,target.tolist(),flush=True)
            if telemetry is not None: telemetry['motion_command_attempted']=True
            if not control.moveL(target.tolist(),speed,accel,True):
                raise RuntimeError('moveL rejected')
            if telemetry is not None: telemetry['motion_accepted']=True
            settled=0
            while time.monotonic()<deadline:
                if not control.isConnected() or not control.isProgramRunning():
                    raise RuntimeError('Control channel / program stopped')
                check_identity()
                pos,actual_q,qd=ur3e_driver.state(rr)
                if bounds is not None and not inside(pos,bounds): raise RuntimeError('TCP left hover test envelope')
                if arrived(pos,target) and np.max(abs(qd))<.005 and control.isSteady():
                    settled+=1
                    if settled>=3: break
                else: settled=0
                time.sleep(.05)
            else: raise TimeoutError('A0/Home motion timeout')
            if bounds is not None and np.max(abs(actual_q-expected_q))>.10:
                raise RuntimeError('Unexpected joint branch at destination')
            print('REACHED',name,pos.tolist(),flush=True)
            start,q=pos,actual_q
        except BaseException:
            try: control.stopL(.3)
            except Exception: print('Software stop failed: use physical safety stop immediately',flush=True)
            raise  # NO automatic Home after fault/stop/connection loss
    return start

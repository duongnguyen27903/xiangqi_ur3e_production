"""Shared, supervised UR3e transit planner. Native limits != collision detection.
No automatic recovery or gripper actuation. All stages screened before execution.
"""
import math
import time
import numpy as np
from ur3e import ur3e_driver as motion
from geometry import pose_math

from system.project_config import DEFAULT_HOME_DEG
from geometry.kinematics import at_home, joint_limits, ik, linear_screen
from path_plan.route_plan import Leg, RoutePlan
from path_plan.transit_planner import Planner

HOME_DEG = list(DEFAULT_HOME_DEG)  # compatibility alias













def execute(ctl,rr,legs,log,linear_speed,check_identity=lambda:None,joint_speed=.15,joint_accel=.2,linear_accel=.03,pre_leg=None,post_leg=None,pose_check=None,arrival_check=None,on_accepted=None):
    """Each leg waits for feedback; on any fault stop that leg and abort.
    Never send subsequent leg, including Home, after fault.
    """
    legs=RoutePlan.of(legs).execution_legs()
    log['legs']=[]
    actual,q,_=motion.state(rr,True)
    if pose_check is not None: pose_check(actual)
    for leg in legs:
        log['stage']='execute_'+leg.name
        check_identity()
        actual,q,_=motion.state(rr,True)
        if pose_check is not None:
            pose_check(actual)
            if leg.pose is not None: pose_check(leg.pose)
        if pre_leg is not None: pre_leg(actual,q,leg)
        # Re-screen against actual state before issuing each motion.
        if leg.kind=='J':
            joint_limits(ctl,q,leg.q)
            if leg.pose is not None: ik(ctl,leg.pose,q)
            travel=float(np.max(np.abs(q-leg.q))); speed=joint_speed;acc=joint_accel
        else:
            linear_screen(ctl,actual,leg.pose,q)
            travel=max(float(np.linalg.norm(actual[:3]-leg.pose[:3])),.25*pose_math.angle(actual,leg.pose));speed=linear_speed;acc=linear_accel
        deadline=time.monotonic()+max(20.,3*travel/speed+10.,6*math.sqrt(travel/acc)+10.)
        record={**leg.data(),'attempted':True,'accepted':False,'reached':False,'speed':speed,'acceleration':acc}
        log['legs'].append(record);log['motion_command_attempted']=True
        try:
            if leg.kind=='J': accepted=ctl.moveJ(leg.q.tolist(),speed,acc,True)
            else: accepted=ctl.moveL(leg.pose.tolist(),speed,acc,True)
            if not accepted: raise RuntimeError('move'+leg.kind+' rejected by controller')
            record['accepted']=True;log['motion_accepted']=True
            if on_accepted is not None: on_accepted(leg.name)
            settled=0
            while time.monotonic()<deadline:
                if not ctl.isConnected() or not ctl.isProgramRunning(): raise RuntimeError('Control channel / program stopped')
                check_identity();actual,q,qd=motion.state(rr)
                if pose_check is not None: pose_check(actual)
                pose_ok=leg.pose is None or (arrival_check or pose_math.arrived)(actual,leg.pose)
                joint_ok=leg.kind!='J' or at_home(q,leg.q)
                if pose_ok and joint_ok and np.max(np.abs(qd))<.005 and ctl.isSteady():
                    settled+=1
                    if settled>=3: break
                else: settled=0
                time.sleep(.05)
            else: raise TimeoutError('Motion did not settle at target')
            if post_leg is not None: post_leg(actual,q,leg)
            record.update(reached=True,actual_m_rad=actual.tolist(),actual_q_rad=q.tolist())
        except BaseException as e:
            record['error']=str(e)
            try:
                if leg.kind=='J': ctl.stopJ(.3)
                else: ctl.stopL(.3)
            except Exception as stop_error: record['stop_error']=str(stop_error)
            raise
    return actual,q

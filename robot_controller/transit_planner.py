"""Supervised transit route construction; injected controller queries only."""
import numpy as np
from robot_controller import pose_math
from robot_controller.kinematics import at_home, joint_limits, ik, linear_screen
from robot_controller.route_plan import Leg

class Planner:
    def __init__(self,ctl,pos,q,home,transit_z,log):
        self.ctl=ctl; self.pos=pose_math.vec(pos).copy(); self.q=pose_math.vec(q).copy()
        self.home=pose_math.vec(home); self.transit_z=float(transit_z); self.log=log; self.legs=[]

    def _stage(self,name): self.log['stage']='plan_'+name

    def linear(self,name,p):
        p=pose_math.vec(p).copy()
        if np.linalg.norm(p[:3]-self.pos[:3])<1e-7 and pose_math.angle(p,self.pos)<1e-7: return
        self._stage(name)
        q=linear_screen(self.ctl,self.pos,p,self.q)
        self.legs.append(Leg(name,'L',p,q));self.pos=p;self.q=q

    def joint_pose(self,name,p):
        self._stage(name)
        p=pose_math.vec(p).copy(); q=ik(self.ctl,p,self.q)
        joint_limits(self.ctl,self.q,q)
        self.legs.append(Leg(name,'J',p,q));self.pos=p;self.q=q

    def lift(self,name,z):
        if self.pos[2]<z:
            p=self.pos.copy();p[2]=z;self.linear(name,p)

    def visit(self,name,target):
        target=pose_math.vec(target).copy(); height=max(self.transit_z,float(target[2]))
        approach=target.copy();approach[2]=height
        if at_home(self.q,self.home):
            # Don't impose a Cartesian line from the singular Home.
            self.joint_pose(name+'_approach_J',approach)
        else:
            # Within board work, keep a raised Cartesian transfer. If already
            # above transit, don't descend during lateral movement.
            height=max(height,float(self.pos[2]));self.lift(name+'_lift',height)
            approach[2]=height;self.linear(name+'_transfer_L',approach)
        self.linear(name+'_lower',target)

    def return_home(self):
        if at_home(self.q,self.home): return
        self.lift('home_lift',self.transit_z)
        self._stage('home_J')
        joint_limits(self.ctl,self.q,self.home)
        self.legs.append(Leg('home_J','J',None,self.home.copy()));self.q=self.home.copy()

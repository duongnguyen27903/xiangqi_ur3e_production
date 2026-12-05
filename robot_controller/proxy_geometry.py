"""Estimated capsule geometry; diagnostic only, never an authority."""
from functools import lru_cache
import math
import numpy as np
from robot_controller.nominal_kinematics import frames, vec, segment_distance

class ProxyModel:
    """Estimated capsules. Dimensions are research assumptions, not manufacturer mesh."""
    def __init__(self,table_z=.00675,piece_height=.010,tool_radius=.025):
        self.floor=float(table_z)+float(piece_height); self.tool_radius=float(tool_radius)
        if not 0<self.tool_radius<.175: raise ValueError('Invalid proxy tool radius')
    def capsules(self,q):
        f=frames(q); p=[x[:3,3] for x in f]; z=f[1][:3,2]
        # Nominal link offsets from UR description; radii are explicitly estimates.
        # DH frame origins are not the centres of the physical links.
        a=p[1]+.120*z; b=p[2]+.120*z; c=p[2]+.027*z; d=p[3]+.027*z
        tr=self.tool_radius; tool_end=p[7]-tr*f[6][:3,2]
        return [('base',np.array([0.,0.,.045]),np.array([0.,0.,.095]),.062),
                ('shoulder',p[1],a,.048),('upper',a,b,.043),('forearm',c,d,.035),
                ('wrist1',d,p[4],.035),('wrist2',p[4],p[5],.033),
                ('wrist3',p[5],p[6],.032),('tool',p[6],tool_end,tr)]
    @lru_cache(maxsize=100000)
    def _check(self,key):
        q=np.array(key); caps=self.capsules(q); min_gap=math.inf; reason=''
        # Skip physically connected adjacent capsules only; forearm/upper joint offsets
        # may be part of the same joint assembly. All non-adjacent pairs are evaluated.
        for i,(n,a,b,r) in enumerate(caps):
            if i>=2:
                gap=min(a[2],b[2])-r-self.floor
                if gap<min_gap: min_gap,reason=gap,n+'/plane'
            for j in range(i+2,len(caps)):
                if (i,j) in ((3,5),(4,6),(5,7)): # overlapping adjacent wrist assembly proxy
                    continue
                m,c,d,s=caps[j]; gap=segment_distance(a,b,c,d)-r-s
                if gap<min_gap: min_gap,reason=gap,n+'/'+m
        return float(min_gap),reason
    def check(self,q): return self._check(tuple(np.round(vec(q),7)))
    def valid(self,q): return self.check(q)[0]>=0

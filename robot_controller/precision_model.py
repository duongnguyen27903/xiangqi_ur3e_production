"""Research-only geometry for low-Z manipulation. Never authorizes hardware motion.
The envelope is not CAD, and the measured TCP contact datum is not a certified plane.
All dimensions in metres internally. Unknown accessories/cables remain unmodelled.
"""
from dataclasses import dataclass
import math
import numpy as np
from robot_controller.proxy_geometry import ProxyModel
from robot_controller.nominal_kinematics import frames, vec, segment_distance
from scipy.spatial.transform import Rotation

PROFILE = {'reference':'Apicoo SusGrip Smart Gripper manual, March 2025, section 2.1',
           'source_url':'https://apicoorobotics.com/wp-content/uploads/2025/04/Manual_2F_rev2f_4_2.pdf',
           'stroke_mm':128, 'tcp_offset_mm':175,
           'body_envelope_mm':[118,72,120], 'finger_length_mm':55,
           'finger_cross_section_mm':[12,24],
           'dimension_status':'body and finger envelope assumptions for legacy reference; finger cross section, flange offset and jaw axes not measured',
           'unmodelled':['yellow bracket','silver accessory','cables','exact finger linkage','factory calibration and swept volume'],
           'held_piece_model':'circular cylinder; nominal bottom at TCP; tool-local center -height/2',
           'held_transform_basis':'operator-declared geometry; not a measured grasp transform',
           'validated':False}

@dataclass(frozen=True)
class Piece:
    cell: str
    xy: tuple
    radius: float
    height: float


def scene_from_snapshot(snapshot, registration_id, diameter_mm, height_mm):
    """Fresh YOLO snapshot supplied by caller, never a saved log. Unknowns stay explicit."""
    if snapshot is None:
        return [], {'status':'unknown','note':'No occupancy snapshot; never assume empty board.'}
    if snapshot.get('error') or snapshot.get('mapping_blocked') or snapshot.get('registration_id')!=registration_id:
        raise ValueError('Ảnh YOLO lỗi hoặc không khớp đăng ký bàn cờ.')
    if snapshot.get('unassigned') or any(x.get('ambiguous') for x in snapshot.get('candidates',[])):
        raise ValueError('YOLO còn quân chưa gán / trùng ô; kiểm tra lại ảnh trước khi lập mô hình.')
    diameter=float(diameter_mm);height=float(height_mm)
    if not math.isfinite(diameter) or not 0<diameter<=100 or not math.isfinite(height) or height<=0:
        raise ValueError('Đường kính/chiều cao quân không hợp lệ.')
    pieces=[]; seen=set()
    for d in snapshot.get('candidates',[]):
        cell=d['cell']; xy=np.asarray(d['reference_xyz_mm'][:2],float)/1000
        if cell in seen or xy.shape!=(2,) or not np.isfinite(xy).all():raise ValueError('Invalid piece snapshot')
        seen.add(cell);pieces.append(Piece(cell,tuple(xy),diameter/2000,height/1000))
    return pieces, {'status':'snapshot_unverified','count':len(pieces),'mapping_mode':snapshot.get('mapping_mode'),
                    'diameter_mm':diameter,'note':'YOLO may miss pieces; diameter and XY need physical verification.'}


def box_bounds(T,center,size):
    """World AABB enclosing a local oriented box, deliberately pessimistic."""
    center=np.asarray(center,float); half=np.asarray(size,float)/2
    c=T[:3,:3]@center+T[:3,3]; h=np.abs(T[:3,:3])@half
    return c-h,c+h


def nominal_held_center(height):
    """Tool-local center of upright cylinder, TCP at bottom, tool +Z down.

    Operator-declared geometry, not a measured grasp transform.
    Translation in metres. No execution permission.
    """
    h=float(height)
    if not math.isfinite(h) or not 0<h<=.1:
        raise ValueError('Invalid held piece height')
    return np.array([0.,0.,-h/2])


def cylinder_bounds(T, center, radius, height):
    """Exact axis-aligned envelope of a rigid circular cylinder along local Z.

    Pairwise AABB gaps remain conservative diagnostics, not exact collision tests.
    """
    T=np.asarray(T,float); center=np.asarray(center,float)
    r,h=float(radius),float(height)
    if (T.shape!=(4,4) or center.shape!=(3,) or not np.isfinite(T).all()
            or not np.isfinite(center).all() or not math.isfinite(r)
            or not math.isfinite(h) or r<=0 or h<=0):
        raise ValueError('Invalid cylinder geometry')
    R=T[:3,:3]
    if not np.allclose(R.T@R,np.eye(3),atol=1e-8,rtol=0) or not np.isclose(np.linalg.det(R),1.,atol=1e-8,rtol=0):
        raise ValueError('Cylinder transform must be a proper rotation')
    c=R@center+T[:3,3]
    half=r*np.hypot(R[:,0],R[:,1])+h/2*np.abs(R[:,2])
    return c-half,c+half


def box_gap(a,b):
    lo,hi=a; l2,h2=b
    sep=np.maximum(l2-hi,lo-h2)
    if np.any(sep>0):return float(np.linalg.norm(np.maximum(sep,0)))
    return float(np.max(sep))


def capsule_box_lower(a,b,r,box):
    # Enclose capsule in AABB: conservative overlap indication, not exact distance.
    return box_gap((np.minimum(a,b)-r,np.maximum(a,b)+r),box)


class PrecisionModel:
    def __init__(self,table_z,piece_height,pieces=(),opening_mm=60):
        self.floor=float(table_z);self.height=float(piece_height);self.pieces=tuple(pieces)
        self.opening=float(opening_mm)/1000
        if not math.isfinite(self.opening) or not 0<=self.opening<=.130:raise ValueError('Invalid jaw opening')
        self.arm=ProxyModel(table_z,0)
    def tool_boxes(self,q):
        T=frames(q)[-1]
        # The manufacturer envelope is referenced to flange, not to the calibrated TCP.
        # Assumptions: gripper X opening axis, 175 mm from flange to TCP, nominal finger
        # tip 175 mm from flange (operator declaration). Custom attachment and actual envelope remain unvalidated.
        parts=[('body',[0,0,-.115],[.118,.072,.120]),
               ('flange',[0,0,-.170],[.090,.090,.010])]
        for sign,name in [(-1,'finger_left'),(1,'finger_right')]:
            parts.append((name,[sign*(self.opening/2+.006),0,-.0275],[.012,.024,.055]))
        return [(n,box_bounds(T,c,s)) for n,c,s in parts]
    def pair_gaps(self,q,*,target=None,allow_finger_contact=False,held=None,held_center_local=None,held_rotation_local=None):
        q=vec(q); caps=self.arm.capsules(q)[:-1]; boxes=self.tool_boxes(q); gaps=[]
        for i,(n,a,b,r) in enumerate(caps):
            if i>=2:gaps.append((min(a[2],b[2])-r-self.floor,n+'/table'))
            for j in range(i+2,len(caps)):
                if (i,j) in ((3,5),(4,6)):continue
                m,c,d,s=caps[j];gaps.append((segment_distance(a,b,c,d)-r-s,n+'/'+m))
        # Near-wrist assembly is not resolved; don't claim its collision coverage.
        for n,box in boxes:
            gaps.append((float(box[0][2]-self.floor),n+'/table'))
            for m,a,b,r in caps[:5]:gaps.append((capsule_box_lower(a,b,r,box),m+'/'+n))
        if held is not None:
            T=frames(q)[-1]
            center=nominal_held_center(held.height) if held_center_local is None else held_center_local
            if held_rotation_local is None:
                carried=cylinder_bounds(T,center,held.radius,held.height)
            else:
                # Center and orientation form ONE rigid grasp transform. A standing
                # source piece is upright in Base, not automatically tilted with TCP.
                C=T.copy()
                C[:3,3]=T[:3,:3]@np.asarray(center,float)+T[:3,3]
                C[:3,:3]=T[:3,:3]@np.asarray(held_rotation_local,float)
                carried=cylinder_bounds(C,np.zeros(3),held.radius,held.height)
            gaps.append((float(carried[0][2]-self.floor),'held/table'))
            for m,a,b,r in caps[:5]:gaps.append((capsule_box_lower(a,b,r,carried),m+'/held'))
        for p in self.pieces:
            if held is not None and p.cell==held.cell:continue
            x,y=p.xy;r=p.radius
            ob=(np.array([x-r,y-r,self.floor]),np.array([x+r,y+r,self.floor+p.height]))
            for n,box in boxes:
                if allow_finger_contact and p.cell==target and n.startswith('finger_'):continue
                gaps.append((box_gap(box,ob),n+'/piece_'+p.cell))
            for m,a,b,r0 in caps[2:]:gaps.append((capsule_box_lower(a,b,r0,ob),m+'/piece_'+p.cell))
            if held is not None:gaps.append((box_gap(carried,ob),'held/piece_'+p.cell))
        return gaps

    def check(self,q,**kwargs):
        gap,pair=min(self.pair_gaps(q,**kwargs),key=lambda x:x[0]);return float(gap),pair

    def diagnose(self,qs,*,contact_endpoint=None,**kwargs):
        # Diagnostics only: do not exempt contact samples, clip negative gaps,
        # or treat sampled separation as continuous/safety-rated validation.
        samples=[self.check(q,**kwargs) for q in qs]
        if not samples or any(not math.isfinite(g) for g,_ in samples):
            raise ValueError('Missing or invalid geometry samples')
        i=min(range(len(samples)),key=lambda j:samples[j][0])
        gap,pair=samples[i]
        def row(j):
            g,p=samples[j]
            return {'sample_index':j,'estimated_gap_mm':round(g*1000,3),'closest_pair':p}
        if contact_endpoint not in (None,'source_start','source_end','destination_start','destination_end'):
            raise ValueError('Unknown contact endpoint')
        endpoint=None if contact_endpoint is None else (0 if contact_endpoint.endswith('_start') else len(samples)-1)
        other=[j for j in range(len(samples)) if j!=endpoint]
        return {'estimated_gap_mm':round(gap*1000,3),'closest_pair':pair,
                'possible_overlap':gap<=0,'motion_authorized':False,'real_collision_validated':False,
                'sample_count':len(samples),'minimum_sample':row(i),
                'contact_endpoint':contact_endpoint,
                'contact_sample':None if endpoint is None else row(endpoint),
                'other_sample_minimum':row(min(other,key=lambda j:samples[j][0])) if other else None,
                'nonpositive_sample_indices':[j for j,(g,_) in enumerate(samples) if g<=0],
                'contact_exemption_applied':False}


def supported_piece_center_hypothesis(pose, table_z, height, xy):
    """Hypothesis only: a standing piece rests on nominal plane at taught pose.
    This is not a measurement of TCP-to-piece transform; never used for authorization.
    """
    p=vec(pose); center=np.array([*xy,float(table_z)+float(height)/2])
    if not np.isfinite(center).all() or not 0<float(height)<=.1:raise ValueError('Invalid supported piece hypothesis')
    return Rotation.from_rotvec(p[3:]).as_matrix().T@(center-p[:3])

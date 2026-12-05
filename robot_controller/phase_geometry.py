"""Independent phase-aware geometry diagnostics, no driver and no motion authority.
4.8 mm is a TCP limit, NOT a measured board. The hypothetical support plane
at that height is a sensitivity comparison, not clearance certification.
"""
import math
import numpy as np
from scipy.spatial.transform import Rotation
from robot_controller.nominal_kinematics import frames, vec
from robot_controller.precision_model import PrecisionModel, Piece, cylinder_bounds
from robot_controller.work_height import MIN_TCP_Z_MM, height_report

LOW_LEGS = {'lower_pick','lift_with_piece','lower_place','lift_empty'}
CONTACT = {'lower_pick':'source_end','lift_with_piece':'source_start',
           'lower_place':'destination_end','lift_empty':'destination_start'}
CARRYING = {'lift_with_piece','transfer_with_piece','lower_place'}
RELEASED = {'lift_empty','home_J'}


def pose_transform(pose):
    p=vec(pose); T=np.eye(4)
    T[:3,:3]=Rotation.from_rotvec(p[3:]).as_matrix(); T[:3,3]=p[:3]
    return T


def upright_grasp_transform(tcp, support_z, held):
    # Upright cylinder at its standing source location. Both center and axis
    # are transformed into the grasp frame; no arbitrary tilt at pickup.
    center=np.array([*held.xy,support_z+held.height/2])
    R=tcp[:3,:3]
    return R.T@(center-tcp[:3,3]), R.T


def held_support_gap(tcp,center,rotation,held,support_z):
    T=tcp.copy(); T[:3,3]=tcp[:3,:3]@center+tcp[:3,3]
    T[:3,:3]=tcp[:3,:3]@rotation
    lo,_=cylinder_bounds(T,np.zeros(3),held.radius,held.height)
    return float(lo[2]-support_z)


def support_contact_status(gap_m):
    if not math.isfinite(gap_m): raise ValueError('Invalid support gap')
    # Only floating-point roundoff, not a penetration tolerance.
    if gap_m < -1e-12: return 'estimated_penetration'
    if abs(gap_m)<=1e-12: return 'expected_support_contact'
    return 'separated'


def supported_contact_report(model,qs,held,pick,place,grasp_q,name):
    support=model.floor
    initial=frames(grasp_q)[-1]
    center,rotation=upright_grasp_transform(initial,support,held)
    # Independent commanded-pose comparison: never substitute it for FK samples.
    start=pose_transform(pick); c0,r0=upright_grasp_transform(start,support,held)
    target=pose_transform(pick if name=='lift_with_piece' else place)
    planned=held_support_gap(target,c0,r0,held,support)
    endpoint=0 if name=='lift_with_piece' else (len(qs)-1 if name=='lower_place' else None)
    raw=[]; review=[]; contacts=[]; near_contacts=[]
    for i,q in enumerate(qs):
        gaps=model.pair_gaps(q,held=held,held_center_local=center,held_rotation_local=rotation)
        for gap,pair in gaps:
            if not math.isfinite(gap): raise ValueError('Nonfinite geometry gap')
            row={'sample_index':i,'pair':pair,'gap_mm':float(gap)*1000}
            raw.append(row)
            # Exempt only exact zero (roundoff) of this particular pair, at
            # the intended contact sample. All other pairs remain checked.
            if i==endpoint and pair=='held/table' and support_contact_status(gap)=='expected_support_contact':
                contacts.append(row)
            elif i==endpoint and pair=='held/table' and 0 < gap <= .001:
                near_contacts.append(row)
            else: review.append(row)
    if not raw or not review: raise ValueError('Missing support geometry samples')
    minimum=min(raw,key=lambda r:r['gap_mm']); other=min(review,key=lambda r:r['gap_mm'])
    endpoint_row=next((r for r in raw if r['sample_index']==endpoint and r['pair']=='held/table'),None)
    return {'source_piece_upright':True,'orientation_model':'rigid relative to upright source; no imposed tilt',
            'support_plane_mm':support*1000,'support_plane_validated':False,
            'contact_sample_index':endpoint,'commanded_endpoint_gap_mm':None if endpoint is None else planned*1000,
            'commanded_endpoint_status':None if endpoint is None else support_contact_status(planned),
            'nominal_fk_endpoint':endpoint_row,
            'nominal_fk_endpoint_status':None if endpoint_row is None else support_contact_status(endpoint_row['gap_mm']/1000),
            'raw_minimum':minimum,'non_contact_minimum':other,'expected_zero_contacts':contacts,
            'expected_near_support_contacts':near_contacts,
            'estimated_penetration_count':int(sum(r['gap_mm'] < -1e-9 for r in raw)),
            'motion_authorized':False,'real_collision_validated':False}


def diagnose_phase(leg, *, work_z_mm, pieces, held, pick, place, src, dst,
                   open_mm, observed_grasp_mm, observed_release_mm, grasp_q=None):
    name=leg['name']; carrying=name in CARRYING; released=name in RELEASED
    obstacles=list(pieces)
    if released:
        obstacles=[p for p in obstacles if p.cell!=src]+[Piece(dst,tuple(place[:2]),held.radius,held.height)]
    elif not carrying and not any(p.cell==src for p in obstacles):
        obstacles.append(held)
    opening=observed_grasp_mm if carrying else open_mm
    qs=leg['sampled_q_rad']; endpoint=CONTACT.get(name)
    # Open approach checks both fingers against the source: no target exemption.
    # Held/source is a single body, and placed/destination is a standing obstacle.
    def evaluate(support_mm, opening_mm, center=None, rotation=None):
        model=PrecisionModel(support_mm/1000,held.height,obstacles,opening_mm)
        return model.diagnose(qs,held=held if carrying else None,
                              held_center_local=center,held_rotation_local=rotation,contact_endpoint=endpoint)
    if carrying:
        if grasp_q is None: raise ValueError('Source joint solution required for upright grasp')
        anchor=frames(grasp_q)[-1]
        work_center,work_rotation=upright_grasp_transform(anchor,float(work_z_mm)/1000,held)
        low_center,low_rotation=upright_grasp_transform(anchor,MIN_TCP_Z_MM/1000,held)
        work=evaluate(float(work_z_mm),opening,work_center,work_rotation)
        low=evaluate(MIN_TCP_Z_MM,opening,low_center,low_rotation)
    else:
        work=evaluate(float(work_z_mm),opening)
        low=evaluate(MIN_TCP_Z_MM,opening)
    results={'schema':'phase-geometry-v2','jaw_state':'holding' if carrying else 'open',
             'opening_mm':float(opening),'legacy_proxy_scope':'transit' if name not in LOW_LEGS else 'reference_only_low_z',
             'tcp_height':height_report(leg),'working_plane_comparison':work,
             'lower_plane_hypothesis':low,'hypothetical_support_plane_mm':MIN_TCP_Z_MM,
             'physical_surface_validated':False,'source_finger_exemption':False,
             'jaw_sweep_validated':False,'motion_authorized':False}
    if carrying:
        results['lower_plane_grasp_offset_tcp_mm']=(low_center*1000).tolist()
        results['lower_plane_grasp_rotation_tcp']=low_rotation.tolist()
        model=PrecisionModel(MIN_TCP_Z_MM/1000,held.height,obstacles,opening)
        results['support_contact']=supported_contact_report(model,qs,held,pick,place,grasp_q,name)
    if released:
        results['observed_release_lower_plane_hypothesis']=evaluate(MIN_TCP_Z_MM,observed_release_mm)
    return results

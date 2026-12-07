"""Independent phase-aware geometry diagnostics, no driver and no motion authority.
4.8 mm is a TCP limit, NOT a measured board. The hypothetical support plane
at that height is a sensitivity comparison, not clearance certification.
"""
import math
import numpy as np
from scipy.spatial.transform import Rotation
from geometry.nominal_kinematics import frames, vec
from path_plan.precision_model import PrecisionModel, Piece, cylinder_bounds
from board.work_height import MIN_TCP_Z_MM, height_report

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

def jaw_sweep_report(q, *, support_mm, pieces, piece_height, start_mm, end_mm, target=None):
    """Conservative swept AABB for the existing *nominal linear-jaw* model.

    The arm is stationary. The union of endpoint finger AABBs bounds the
    full linear translation; no new jaw dimensions or tolerances are assumed.
    Target contact is reported separately, never deleted from the evidence.
    Not evidence of the real linkage, deflection, grasp, or safety clearance.
    """
    from path_plan.precision_model import box_gap, capsule_box_lower
    a=PrecisionModel(float(support_mm)/1000,piece_height,pieces,start_mm)
    b=PrecisionModel(float(support_mm)/1000,piece_height,pieces,end_mm)
    first=dict(a.tool_boxes(q)); last=dict(b.tool_boxes(q))
    gaps=[]
    def add(gap,pair,intended=False):
        if not math.isfinite(gap): raise ValueError('Nonfinite jaw sweep gap')
        gaps.append({'pair':pair,'gap_mm':float(gap)*1000,'target_contact_candidate':intended})
    caps=a.arm.capsules(q)[:-1]
    for name in ('finger_left','finger_right'):
        lo=np.minimum(first[name][0],last[name][0]); hi=np.maximum(first[name][1],last[name][1]); swept=(lo,hi)
        add(lo[2]-a.floor,name+'/table')
        for link,p0,p1,r in caps[:5]:
            add(capsule_box_lower(p0,p1,r,swept),link+'/'+name)
        for p in pieces:
            x,y=p.xy; r=p.radius
            obstacle=(np.array([x-r,y-r,a.floor]),np.array([x+r,y+r,a.floor+p.height]))
            add(box_gap(swept,obstacle),name+'/piece_'+p.cell,p.cell==target)
    other=[v for v in gaps if not v['target_contact_candidate']]
    target_rows=[v for v in gaps if v['target_contact_candidate']]
    return {'model':'nominal_linear_jaw_endpoint_union_aabb',
            'start_mm':float(start_mm),'end_mm':float(end_mm),'support_mm':float(support_mm),
            'minimum':min(gaps,key=lambda v:v['gap_mm']),
            'non_target_minimum':min(other,key=lambda v:v['gap_mm']),
            'possible_non_target_overlap':any(v['gap_mm']<=0 for v in other),
            'target_contacts':target_rows,'pair_gaps':gaps,
            'jaw_sweep_validated':False,'motion_authorized':False,'real_collision_validated':False}


def diagnose_route(plan, rows, params, *, initial_opening_mm=None):
    """One route, seven motion phases and stationary jaw sweeps, no device I/O.

    All results belong to the exact supplied native route. The support planes
    and the gripper envelope retain their existing diagnostic-only semantics.
    """
    from board.piece_spec import PIECE_DIAMETER_MM, PIECE_HEIGHT_MM
    from path_plan.route_plan import LEG_NAMES
    src,dst=plan['source'],plan['destination']
    pieces=[Piece(cell,tuple(float(v)/1000 for v in item[1]),PIECE_DIAMETER_MM/2000,PIECE_HEIGHT_MM/1000)
            for cell,item in rows.items()]
    held=next(p for p in pieces if p.cell==src)
    legs={leg['name']:leg for leg in plan['legs']}
    if tuple(leg['name'] for leg in plan['legs'])!=LEG_NAMES:
        raise ValueError('Expected complete ordered native route')
    pick=legs['lower_pick']['target_m_rad']; place=legs['lower_place']['target_m_rad']
    phases={leg['name']:diagnose_phase(leg,work_z_mm=plan['work_z_mm'],pieces=pieces,held=held,
            pick=pick,place=place,src=src,dst=dst,open_mm=params['open_mm'],
            observed_grasp_mm=params['hold_mm'],observed_release_mm=params['release_mm'],
            grasp_q=legs['lower_pick']['target_q_rad']) for leg in plan['legs']}
    # Destination placement is the existing model's nominal target, not a new measurement.
    placed=[p for p in pieces if p.cell!=src]+[Piece(dst,tuple(place[:2]),held.radius,held.height)]
    def sweep(q, obstacles, start, end, target=None):
        return {'working_plane_comparison':jaw_sweep_report(q,support_mm=plan['work_z_mm'],pieces=obstacles,piece_height=held.height,start_mm=start,end_mm=end,target=target),
                'lower_plane_hypothesis':jaw_sweep_report(q,support_mm=MIN_TCP_Z_MM,pieces=obstacles,piece_height=held.height,start_mm=start,end_mm=end,target=target)}
    jaws={'open_empty': {'state':'initial_opening_not_observed'} if initial_opening_mm is None else
                sweep(legs['approach_source']['start_q_rad'],pieces,initial_opening_mm,params['open_mm']),
          # Include the entire commanded range, not just the expected contact width.
          'close_pick':sweep(legs['lower_pick']['target_q_rad'],pieces,params['open_mm'],params['close_mm'],src),
          'open_place':sweep(legs['lower_place']['target_q_rad'],placed,params['hold_mm'],params['open_mm'],dst)}
    return {'schema':'single-native-route-geometry-v1','phases':phases,'jaw_sweeps':jaws,
            'motion_authorized':False,'real_collision_validated':False}


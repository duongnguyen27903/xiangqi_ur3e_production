"""Independent application TCP height policy; not a safety-rated robot limit.
All poses in metres/radians, public height values in millimetres.
The operator's observed low pose does not establish a physical surface.
"""
import math
import numpy as np
from robot_controller import pose_math
from robot_controller.nominal_kinematics import frames, vec

MIN_TCP_Z_MM = 4.8
FIXED_PICK_PLACE_Z_MM = 5.75  # explicit operator-requested Base TCP target
RELEASE_LIFT_MM = 1.0
POSITION_TOLERANCE_MM = 1.0


def release_target(taught_place):
    """Application release target, 1 mm above the taught place pose; no mutation."""
    p=vec(taught_place).copy()
    p[2]+=RELEASE_LIFT_MM/1000
    return p


def cycle_arrived(actual, target):
    """Position tolerance only, not a collision allowance. Preserve angular check."""
    actual=vec(actual); target=vec(target)
    return bool(np.linalg.norm(actual[:3]-target[:3])<=POSITION_TOLERANCE_MM/1000+1e-12
                and pose_math.angle(actual,target)<=math.radians(1))


def display_gap_mm(gap):
    """Near-zero nonnegative display only. Never hide the sign of penetration."""
    g=float(gap)
    if not math.isfinite(g): raise ValueError('Invalid geometry gap')
    if g<0: return f'{g:.3f}' if g<=-.0005 else f'{g:.3g}'
    if g<=1: return '≈0'
    return f'{g:.0f}'


def require_tcp_height(pose):
    z = float(vec(pose)[2]) * 1000
    if z < MIN_TCP_Z_MM - 1e-9:
        raise ValueError(f'TCP Base Z {z:.6f} mm below application limit {MIN_TCP_Z_MM:g} mm')
    return z


def height_report(leg):
    """Nominal FK samples + explicit Cartesian endpoints; no continuous proof."""
    qs = leg['sampled_q_rad']
    if not qs:
        raise ValueError('Missing TCP height samples')
    heights = [float(frames(q)[-1][2, 3])*1000 for q in qs]
    if not all(math.isfinite(z) for z in heights):
        raise ValueError('Nonfinite TCP height')
    endpoints = {k: float(vec(leg[k])[2])*1000 for k in ('start_m_rad','target_m_rad') if leg.get(k) is not None}
    low = [i for i,z in enumerate(heights) if z < MIN_TCP_Z_MM - 1e-9]
    bad = [k for k,z in endpoints.items() if z < MIN_TCP_Z_MM - 1e-9]
    return {'limit_mm':MIN_TCP_Z_MM,'nominal_fk_min_mm':round(min(heights),6),
            'cartesian_endpoints_mm':endpoints,'below_limit_sample_indices':low,
            'below_limit_endpoints':bad,'height_condition_met':not low and not bad,
            'continuous_motion_validated':False,'motion_authorized':False}


def reference_report(work_z_mm, proxy_plane_mm):
    work=float(work_z_mm); proxy=float(proxy_plane_mm)
    if not all(math.isfinite(x) for x in (work,proxy)) or work<MIN_TCP_Z_MM or proxy<work:
        raise ValueError('Invalid working Z references')
    return {'working_reference_mm':work,'minimum_tcp_z_mm':MIN_TCP_Z_MM,
            'release_lift_mm':RELEASE_LIFT_MM,'position_tolerance_mm':POSITION_TOLERANCE_MM,
            'working_to_limit_mm':round(work-MIN_TCP_Z_MM,6),
            'legacy_transit_screen_mm':proxy,
            'p1_p4_scope':'operator-taught approach observations; slope reference only, not physical surface',
            'physical_surface_z_mm':None,'physical_surface_validated':False,
            'low_pose_evidence':'operator reported 4.8 mm without collision alarm; not surface measurement',
            'motion_authorized':False}

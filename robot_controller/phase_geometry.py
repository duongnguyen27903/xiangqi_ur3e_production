"""Independent phase-aware geometry diagnostics, no driver and no motion authority.
4.8 mm is a TCP limit, NOT a measured board. The hypothetical support plane
at that height is a sensitivity comparison, not clearance certification.
"""
from robot_controller.precision_model import PrecisionModel, Piece, supported_piece_center_hypothesis
from robot_controller.work_height import MIN_TCP_Z_MM, height_report

LOW_LEGS = {'lower_pick','lift_with_piece','lower_place','lift_empty'}
CONTACT = {'lower_pick':'source_end','lift_with_piece':'source_start',
           'lower_place':'destination_end','lift_empty':'destination_start'}
CARRYING = {'lift_with_piece','transfer_with_piece','lower_place'}
RELEASED = {'lift_empty','home_J'}


def diagnose_phase(leg, *, work_z_mm, pieces, held, pick, place, src, dst,
                   open_mm, observed_grasp_mm, observed_release_mm):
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
    def evaluate(support_mm, opening_mm, center=None):
        model=PrecisionModel(support_mm/1000,held.height,obstacles,opening_mm)
        return model.diagnose(qs,held=held if carrying else None,
                              held_center_local=center,contact_endpoint=endpoint)
    work=evaluate(float(work_z_mm),opening)
    low=evaluate(MIN_TCP_Z_MM,opening)
    results={'schema':'phase-geometry-v1','jaw_state':'holding' if carrying else 'open',
             'opening_mm':float(opening),'legacy_proxy_scope':'transit' if name not in LOW_LEGS else 'reference_only_low_z',
             'tcp_height':height_report(leg),'working_plane_comparison':work,
             'lower_plane_hypothesis':low,'hypothetical_support_plane_mm':MIN_TCP_Z_MM,
             'physical_surface_validated':False,'source_finger_exemption':False,
             'jaw_sweep_validated':False,'motion_authorized':False}
    if carrying:
        offset=supported_piece_center_hypothesis(pick,MIN_TCP_Z_MM/1000,held.height,held.xy)
        results['lower_plane_grasp_offset_hypothesis']=evaluate(MIN_TCP_Z_MM,opening,offset)
        results['lower_plane_grasp_offset_tcp_mm']=(offset*1000).tolist()
    if released:
        results['observed_release_lower_plane_hypothesis']=evaluate(MIN_TCP_Z_MM,observed_release_mm)
    return results

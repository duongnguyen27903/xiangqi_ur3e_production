"""Offline state machine: no adapters for RTDE or Modbus writes by design."""
import copy
from calibration_identity import digest
import json
import math
from datetime import datetime, timezone
from robot_controller.grasp_verification import classify, simulated_feedback

from robot_controller.route_plan import LEG_NAMES
SCENARIOS=('normal','miss','ambiguous','fault','release_failed','camera_failed')


def expected_sequence(d):
    return [{'action':'gripper_open','mm':d['open_mm']},
            {'action':'arm_preview','leg':'approach_source'},{'action':'arm_preview','leg':'lower_pick'},
            {'action':'gripper_close','mm':d['close_mm']},{'action':'operator_verify_grasp'},
            *[{'action':'arm_preview','leg':n} for n in LEG_NAMES[2:5]],
            {'action':'gripper_open','mm':d['open_mm']},{'action':'operator_verify_release'},
            *[{'action':'arm_preview','leg':n} for n in LEG_NAMES[5:]],{'action':'camera_verify'}]


def audit(plan, taught, margin=5):
    margin=float(plan.get("proxy_review_margin_mm",margin))
    if not math.isfinite(margin) or margin<=0:raise ValueError("Invalid review margin")
    if plan.get('stage')!='preview_ready' or plan.get('dry_run') is not True or any(plan.get(k) is not False for k in ('motion_authorized','motion_command_attempted','gripper_actuated','real_collision_validated')):
        raise ValueError('Require a read-only preview')
    if set(taught.get('samples',{}))!={'pick','place'} or plan.get('device')!=taught.get('device'):
        raise ValueError('Taught profile mismatch')
    if plan.get('registration_id')!=taught.get('registration_id') or plan.get('taught_digest')!=digest(taught):
        raise ValueError('Preview not bound to current taught profile; generate fresh preview')
    if plan.get('preview_compatibility') != taught.get('preview_compatibility'):
        raise ValueError('Historical profile evidence changed; generate fresh preview')
    if plan.get('sequence')!=expected_sequence(taught['device']):raise ValueError('Unexpected cycle sequence')
    route=plan['planned_route']
    if tuple(x['name'] for x in route)!=LEG_NAMES:raise ValueError('Unexpected route order')
    # Audit owns diagnostic findings, not runtime capability or motion permission.
    # Keep model limitations visible without representing them as device faults.
    blockers=[]
    scope_notes=['Research-only geometry: exact tool, accessories, payload and swept volumes not validated']
    if plan.get('scene',{}).get('status')!='snapshot_unverified':
        scope_notes.append('No occupancy snapshot in this preview')
    else:
        scope_notes.append('Vision snapshot present; not physical collision validation')
    if taught.get('preview_compatibility') is not None:
        scope_notes.append('Historical profile: preview/simulation only; strict context required for physical use')
    rows=[]
    geometry_findings=[]
    for leg in route:
        if leg.get('motion_authorized') is not False:raise ValueError('Unexpected executable leg')
        qs=leg.get('sampled_q_rad',[])
        if not qs or any(len(q)!=6 or not all(math.isfinite(v) for v in q) for q in qs):raise ValueError('Invalid joint samples')
        old=float(leg['min_proxy_gap_mm']); g=leg['precision_geometry']; new=float(g['estimated_gap_mm'])
        if not math.isfinite(old) or not math.isfinite(new):raise ValueError('Invalid diagnostic gap')
        flagged=old<margin or new<margin or g.get('possible_overlap') is not False
        phase=leg.get('phase_clearance')
        if phase is None:
            if flagged:blockers.append(f"{leg['name']}: estimated clearance below review threshold")
        else:
            if phase['tcp_height']['height_condition_met'] is not True:
                blockers.append(f"{leg['name']}: TCP below application minimum")
            # Working reference is not a physical surface. v2 retains it in
            # the log but reviews the separate support hypothesis and all other pairs.
            support=phase.get('support_contact')
            if phase.get('schema')=='phase-geometry-v2' and (support is not None or leg['name'] not in ('lift_with_piece','transfer_with_piece','lower_place')):
                if support is not None:
                    flagged=(float(support['non_contact_minimum']['gap_mm'])<margin or support['estimated_penetration_count']>0 or support['commanded_endpoint_status']=='estimated_penetration')
                else:
                    geometries=[phase[k] for k in ('lower_plane_hypothesis','observed_release_lower_plane_hypothesis') if k in phase]
                    flagged=any(float(g0['estimated_gap_mm'])<margin or g0['possible_overlap'] is not False for g0 in geometries)
                flagged |= phase['legacy_proxy_scope']=='transit' and old<margin
            else:
                geometries=[phase[k] for k in ('working_plane_comparison','lower_plane_hypothesis',
                            'lower_plane_grasp_offset_hypothesis','observed_release_lower_plane_hypothesis') if k in phase]
                flagged=any(float(g0['estimated_gap_mm'])<margin or g0['possible_overlap'] is not False for g0 in geometries) or (flagged and phase['legacy_proxy_scope']=='transit')
            if flagged:
                finding=f"{leg['name']}: geometry review required (see phase_clearance; unverified support hypothesis)"
                geometry_findings.append(finding)
                blockers.append(finding)  # preserve conservative legacy consumers
        rows.append({'leg':leg['name'],'samples':len(qs),'legacy_gap_mm':old,'precision_gap_mm':new,
                     'closest_pair':g['closest_pair'],'review_required':flagged,
                     'phase_clearance':phase, 'legacy_reference_review_required':old<margin or new<margin or g.get('possible_overlap') is not False,
                     'held_offset_hypothesis':leg.get('held_offset_hypothesis'),
                     'observed_release_opening_hypothesis':leg.get('observed_release_opening_hypothesis')})
    return {'legs':rows,'blockers':blockers,'geometry_findings':geometry_findings,
            'scope_notes':scope_notes,'scope':'diagnostic_only',
            'readiness_blockers':[b for b in blockers if b not in geometry_findings],
            'motion_authorized':False,'real_collision_validated':False}


def begin(plan,taught,scenario):
    if scenario not in SCENARIOS:raise ValueError('Unknown simulation scenario')
    a=audit(plan,taught)
    return {'mode':'offline_simulation','status':'running','scenario':scenario,'index':0,'history':[],
            'plan_digest':digest(plan),'taught_digest':digest(taught),'source':plan['cell'],'destination':plan['destination'],
            'audit':a,'motion_authorized':False,'motion_command_attempted':False,'gripper_actuated':False,
            'real_collision_validated':False,'started_utc':datetime.now(timezone.utc).isoformat()}


def advance(state,plan,taught):
    if state.get('mode')!='offline_simulation' or state.get('status')!='running':raise ValueError('Start a new simulation')
    if digest(plan)!=state['plan_digest'] or digest(taught)!=state['taught_digest']:raise ValueError('Preview/profile changed; restart')
    out=copy.deepcopy(state); i=out['index']; step=plan['sequence'][i]; action=step['action']; event={'step':i+1,**step,'simulated':True,'result':'simulated'}
    if action=='arm_preview':
        event['diagnostic']=next(x for x in out['audit']['legs'] if x['leg']==step['leg'])
    elif action in ('operator_verify_grasp','operator_verify_release'):
        phase='pick' if action=='operator_verify_grasp' else 'place'
        feedback=simulated_feedback(taught,phase,out['scenario']); evidence=classify(taught,feedback,phase)
        event['feedback']=feedback;event['evidence']=evidence
        if evidence['classification']!=('grasp_candidate' if phase=='pick' else 'release_candidate'):
            out['status']='stopped';event['result']='blocked_simulation'
        else:event['result']='candidate_only_simulated_operator_confirmation'
    elif action=='camera_verify':
        if out['scenario']=='camera_failed':out['status']='stopped';event['result']='simulated_camera_mismatch'
        else:event['result']='synthetic_board_match_not_real_camera'
    out['history'].append(event);out['index']=i+1
    if out['index']==len(plan['sequence']) and out['status']=='running':out['status']='simulation_complete'
    return out

from pathlib import Path
import hashlib, json, os, shutil, subprocess, sys, tempfile, re
BASE='1916dd7fe161c01c9b7a7db6d9f95327836efc56'
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
BACKUP=ROOT/'.git'/'t07_09_hf05_backup'
BLOBS={'ARCHITECTURE.md': '249c1d754bac320d0ece4f53efb24b323710790c',
 'CHANGELOG.md': '07472fbcd1398928e19bd9fb4913931609f28dd4',
 'PROJECT_STATE.md': '53afb55e73f36adf605b2560b41f3bb37ad03311',
 'ROADMAP.md': '8aab20202e9bdf5ca7b6d793a5b7ffbf585ebf79',
 'SYSTEM_DESCRIPTION.md': '9aa85a31f0028b8311b9674635a934a458db4b42',
 'app.py': '000a1a606784208458e93a16c4a8bc81204c2d9a',
 'docs/tracking/acceptance.md': 'a86aed7565db68e5580893dccee04f5d18ca4e2e',
 'docs/tracking/decisions.md': '3413fc8aa46ccbdabd461c27bd4f2b333588491e',
 'docs/tracking/development_assets.md': '989be821fe29191280e41ca5f729921fbbb19c64',
 'docs/tracking/issues.md': '990c55bc93dbe32bf20dc9125c5a5a77fac96df6',
 'docs/tracking/journal.md': '8e8ab69caaba3c2861802e9ae6911c1fe183ad67',
 'robot_controller/cycle_preview.py': 'a013a11eceaf6771b613cd7e8e97cebd527b0762',
 'robot_controller/phase_geometry.py': '978f5cc0f42f5132af4ef876a70d3ba270f29ddb',
 'robot_controller/pick_place.py': '1fad055daa912d21147fe1141cb19cf6e825e6b2',
 'robot_controller/precision_model.py': '271a2e13c6a7d8b06e546c13cfb3cd392542664b'}
READ_ONLY={'AGENTS.md': 'a4d8a94e54d959dab2ba54656764d143f3f41a68',
 'robot_controller/hardware_cycle.py': '6150ddf20bb9d55854749978be0340a797a3946d',
 'robot_controller/nominal_kinematics.py': '3fb07d63f0e6312821401e6621b43731cb54b90d',
 'robot_controller/proxy_geometry.py': '947d7d412452b38323e1d71ca27498ad628b7848',
 'robot_controller/route_plan.py': '144e219dee422db3541325253462fff7352b6e57',
 'robot_controller/safety_service.py': '00b7ff00aaff31d1c6f08993de3e2a3073fda4dc',
 'robot_controller/work_height.py': '6063c5f4502cdbd9d474c44e7a60860f082bf22c'}
NEW={'docs/tracking/history/T07_09_HF05/test_result.log':'test_result.log'}
CHANGES={'app.py': [('        msg+=f"\\n\\n**Chưa đủ điều kiện chạy thật ({len(a[\'blockers\'])} mục).**"\n'
             '        msg+="\\n"+"\\n".join("- "+x for x in a[\'blockers\'])',
             "        readiness=a.get('readiness_blockers',a['blockers'])\n"
             "        findings=a.get('geometry_findings',[])\n"
             '        msg+=f"\\n\\n**Điều kiện thực thi chưa xác minh ({len(readiness)} mục).**"\n'
             '        msg+="\\n"+"\\n".join("- "+x for x in readiness)\n'
             '        if findings:\n'
             '            msg+=f"\\n\\n**Chẩn đoán hình học cần rà soát ({len(findings)} chặng; không phải lỗi '
             'robot).**"\n'
             '            msg+="\\n"+"\\n".join("- "+x for x in findings)\n'
             "        for leg in data['planned_route']:\n"
             "            c0=leg.get('phase_clearance',{}).get('support_contact')\n"
             "            if c0 and c0['contact_sample_index'] is not None:\n"
             "                gap=c0['commanded_endpoint_gap_mm']; fk=c0['nominal_fk_endpoint']['gap_mm']\n"
             '                msg+=f"\\n\\n{leg_labels[leg[\'name\']]}: đáy quân đứng thẳng tại nguồn; khe hở theo '
             'pose đích {gap:.3f} mm, theo FK danh định {fk:.3f} mm. Tiếp xúc 0 mm là bình thường; số âm vẫn cần rà '
             'soát."')],
 'robot_controller/cycle_preview.py': [('    rows=[]\n    for leg in route:',
                                        '    rows=[]\n    geometry_findings=[]\n    for leg in route:'),
                                       ('            # Report old transit-plane values separately from local '
                                        'geometry.\n'
                                        '            # No phase exemption and no promotion of hypothetical clearance.\n'
                                        '            geometries=[phase[k] for k in '
                                        "('working_plane_comparison','lower_plane_hypothesis',\n"
                                        '                        '
                                        "'lower_plane_grasp_offset_hypothesis','observed_release_lower_plane_hypothesis') "
                                        'if k in phase]\n'
                                        '            legacy_flagged=flagged\n'
                                        "            flagged=any(float(g0['estimated_gap_mm'])<margin or "
                                        "g0['possible_overlap'] is not False for g0 in geometries) or (legacy_flagged "
                                        "and phase['legacy_proxy_scope']=='transit')\n"
                                        '            if flagged:blockers.append(f"{leg[\'name\']}: geometry review '
                                        'required (see phase_clearance; proxy transit plane is not physical surface)")',
                                        '            # Working reference is not a physical surface. v2 retains it in\n'
                                        '            # the log but reviews the separate support hypothesis and all '
                                        'other pairs.\n'
                                        "            support=phase.get('support_contact')\n"
                                        "            if phase.get('schema')=='phase-geometry-v2' and (support is not "
                                        "None or leg['name'] not in "
                                        "('lift_with_piece','transfer_with_piece','lower_place')):\n"
                                        '                geometries=[phase[k] for k in '
                                        "('lower_plane_hypothesis','observed_release_lower_plane_hypothesis') if k in "
                                        'phase]\n'
                                        "                flagged=any(float(g0['estimated_gap_mm'])<margin or "
                                        "g0['possible_overlap'] is not False for g0 in geometries)\n"
                                        '                if support is not None:\n'
                                        '                    flagged |= '
                                        "(float(support['non_contact_minimum']['gap_mm'])<margin or "
                                        "support['estimated_penetration_count']>0)\n"
                                        "                flagged |= phase['legacy_proxy_scope']=='transit' and "
                                        'old<margin\n'
                                        '            else:\n'
                                        '                geometries=[phase[k] for k in '
                                        "('working_plane_comparison','lower_plane_hypothesis',\n"
                                        '                            '
                                        "'lower_plane_grasp_offset_hypothesis','observed_release_lower_plane_hypothesis') "
                                        'if k in phase]\n'
                                        "                flagged=any(float(g0['estimated_gap_mm'])<margin or "
                                        "g0['possible_overlap'] is not False for g0 in geometries) or (flagged and "
                                        "phase['legacy_proxy_scope']=='transit')\n"
                                        '            if flagged:\n'
                                        '                finding=f"{leg[\'name\']}: geometry review required (see '
                                        'phase_clearance; unverified support hypothesis)"\n'
                                        '                geometry_findings.append(finding)\n'
                                        '                blockers.append(finding)  # preserve conservative legacy '
                                        'consumers'),
                                       ('    return '
                                        "{'legs':rows,'blockers':blockers,'motion_authorized':False,'real_collision_validated':False}",
                                        '    return '
                                        "{'legs':rows,'blockers':blockers,'geometry_findings':geometry_findings,\n"
                                        "            'readiness_blockers':[b for b in blockers if b not in "
                                        'geometry_findings],\n'
                                        "            'motion_authorized':False,'real_collision_validated':False}"),
                                       ('                geometries=[phase[k] for k in '
                                        "('lower_plane_hypothesis','observed_release_lower_plane_hypothesis') if k in "
                                        'phase]\n'
                                        "                flagged=any(float(g0['estimated_gap_mm'])<margin or "
                                        "g0['possible_overlap'] is not False for g0 in geometries)\n"
                                        '                if support is not None:\n'
                                        '                    flagged |= '
                                        "(float(support['non_contact_minimum']['gap_mm'])<margin or "
                                        "support['estimated_penetration_count']>0)",
                                        '                if support is not None:\n'
                                        '                    '
                                        "flagged=(float(support['non_contact_minimum']['gap_mm'])<margin or "
                                        "support['estimated_penetration_count']>0 or "
                                        "support['commanded_endpoint_status']=='estimated_penetration')\n"
                                        '                else:\n'
                                        '                    geometries=[phase[k] for k in '
                                        "('lower_plane_hypothesis','observed_release_lower_plane_hypothesis') if k in "
                                        'phase]\n'
                                        "                    flagged=any(float(g0['estimated_gap_mm'])<margin or "
                                        "g0['possible_overlap'] is not False for g0 in geometries)")],
 'robot_controller/phase_geometry.py': [('from robot_controller.precision_model import PrecisionModel, Piece, '
                                         'supported_piece_center_hypothesis',
                                         'import math\n'
                                         'import numpy as np\n'
                                         'from scipy.spatial.transform import Rotation\n'
                                         'from robot_controller.nominal_kinematics import frames, vec\n'
                                         'from robot_controller.precision_model import PrecisionModel, Piece, '
                                         'cylinder_bounds'),
                                        ('def diagnose_phase(leg, *, work_z_mm, pieces, held, pick, place, src, dst,\n'
                                         '                   open_mm, observed_grasp_mm, observed_release_mm):',
                                         'def pose_transform(pose):\n'
                                         '    p=vec(pose); T=np.eye(4)\n'
                                         '    T[:3,:3]=Rotation.from_rotvec(p[3:]).as_matrix(); T[:3,3]=p[:3]\n'
                                         '    return T\n'
                                         '\n'
                                         '\n'
                                         'def upright_grasp_transform(tcp, support_z, held):\n'
                                         '    # Upright cylinder at its standing source location. Both center and '
                                         'axis\n'
                                         '    # are transformed into the grasp frame; no arbitrary tilt at pickup.\n'
                                         '    center=np.array([*held.xy,support_z+held.height/2])\n'
                                         '    R=tcp[:3,:3]\n'
                                         '    return R.T@(center-tcp[:3,3]), R.T\n'
                                         '\n'
                                         '\n'
                                         'def held_support_gap(tcp,center,rotation,held,support_z):\n'
                                         '    T=tcp.copy(); T[:3,3]=tcp[:3,:3]@center+tcp[:3,3]\n'
                                         '    T[:3,:3]=tcp[:3,:3]@rotation\n'
                                         '    lo,_=cylinder_bounds(T,np.zeros(3),held.radius,held.height)\n'
                                         '    return float(lo[2]-support_z)\n'
                                         '\n'
                                         '\n'
                                         'def support_contact_status(gap_m):\n'
                                         "    if not math.isfinite(gap_m): raise ValueError('Invalid support gap')\n"
                                         '    # Only floating-point roundoff, not a penetration tolerance.\n'
                                         "    if gap_m < -1e-12: return 'estimated_penetration'\n"
                                         "    if abs(gap_m)<=1e-12: return 'expected_support_contact'\n"
                                         "    return 'separated'\n"
                                         '\n'
                                         '\n'
                                         'def supported_contact_report(model,qs,held,pick,place,grasp_q,name):\n'
                                         '    support=model.floor\n'
                                         '    initial=frames(grasp_q)[-1]\n'
                                         '    center,rotation=upright_grasp_transform(initial,support,held)\n'
                                         '    # Independent commanded-pose comparison: never substitute it for FK '
                                         'samples.\n'
                                         '    start=pose_transform(pick); '
                                         'c0,r0=upright_grasp_transform(start,support,held)\n'
                                         "    target=pose_transform(pick if name=='lift_with_piece' else place)\n"
                                         '    planned=held_support_gap(target,c0,r0,held,support)\n'
                                         "    endpoint=0 if name=='lift_with_piece' else (len(qs)-1 if "
                                         "name=='lower_place' else None)\n"
                                         '    raw=[]; review=[]; contacts=[]\n'
                                         '    for i,q in enumerate(qs):\n'
                                         '        '
                                         'gaps=model.pair_gaps(q,held=held,held_center_local=center,held_rotation_local=rotation)\n'
                                         '        for gap,pair in gaps:\n'
                                         "            if not math.isfinite(gap): raise ValueError('Nonfinite geometry "
                                         "gap')\n"
                                         "            row={'sample_index':i,'pair':pair,'gap_mm':float(gap)*1000}\n"
                                         '            raw.append(row)\n'
                                         '            # Exempt only exact zero (roundoff) of this particular pair, at\n'
                                         '            # the intended contact sample. All other pairs remain checked.\n'
                                         "            if i==endpoint and pair=='held/table' and "
                                         "support_contact_status(gap)=='expected_support_contact':\n"
                                         '                contacts.append(row)\n'
                                         '            else: review.append(row)\n'
                                         "    if not raw or not review: raise ValueError('Missing support geometry "
                                         "samples')\n"
                                         "    minimum=min(raw,key=lambda r:r['gap_mm']); other=min(review,key=lambda "
                                         "r:r['gap_mm'])\n"
                                         "    endpoint_row=next((r for r in raw if r['sample_index']==endpoint and "
                                         "r['pair']=='held/table'),None)\n"
                                         "    return {'source_piece_upright':True,'orientation_model':'rigid relative "
                                         "to upright source; no imposed tilt',\n"
                                         '            '
                                         "'support_plane_mm':support*1000,'support_plane_validated':False,\n"
                                         "            'contact_sample_index':endpoint,'commanded_endpoint_gap_mm':None "
                                         'if endpoint is None else planned*1000,\n'
                                         "            'commanded_endpoint_status':None if endpoint is None else "
                                         'support_contact_status(planned),\n'
                                         "            'nominal_fk_endpoint':endpoint_row,\n"
                                         "            'nominal_fk_endpoint_status':None if endpoint_row is None else "
                                         "support_contact_status(endpoint_row['gap_mm']/1000),\n"
                                         '            '
                                         "'raw_minimum':minimum,'non_contact_minimum':other,'expected_zero_contacts':contacts,\n"
                                         "            'estimated_penetration_count':int(sum(r['gap_mm'] < -1e-9 for r "
                                         'in raw)),\n'
                                         "            'motion_authorized':False,'real_collision_validated':False}\n"
                                         '\n'
                                         '\n'
                                         'def diagnose_phase(leg, *, work_z_mm, pieces, held, pick, place, src, dst,\n'
                                         '                   open_mm, observed_grasp_mm, observed_release_mm, '
                                         'grasp_q=None):'),
                                        ('    def evaluate(support_mm, opening_mm, center=None):',
                                         '    def evaluate(support_mm, opening_mm, center=None, rotation=None):'),
                                        ('                              '
                                         'held_center_local=center,contact_endpoint=endpoint)',
                                         '                              '
                                         'held_center_local=center,held_rotation_local=rotation,contact_endpoint=endpoint)'),
                                        ("'schema':'phase-geometry-v1'", "'schema':'phase-geometry-v2'"),
                                        ('        '
                                         'offset=supported_piece_center_hypothesis(pick,MIN_TCP_Z_MM/1000,held.height,held.xy)\n'
                                         '        '
                                         "results['lower_plane_grasp_offset_hypothesis']=evaluate(MIN_TCP_Z_MM,opening,offset)\n"
                                         "        results['lower_plane_grasp_offset_tcp_mm']=(offset*1000).tolist()",
                                         '        '
                                         'center,rotation=upright_grasp_transform(pose_transform(pick),MIN_TCP_Z_MM/1000,held)\n'
                                         '        '
                                         "results['lower_plane_grasp_offset_hypothesis']=evaluate(MIN_TCP_Z_MM,opening,center,rotation)\n"
                                         "        results['lower_plane_grasp_offset_tcp_mm']=(center*1000).tolist()\n"
                                         "        results['lower_plane_grasp_rotation_tcp']=rotation.tolist()\n"
                                         '        if grasp_q is not None:\n'
                                         '            '
                                         'model=PrecisionModel(MIN_TCP_Z_MM/1000,held.height,obstacles,opening)\n'
                                         '            '
                                         "results['support_contact']=supported_contact_report(model,qs,held,pick,place,grasp_q,name)"),
                                        ('    work=evaluate(float(work_z_mm),opening)\n'
                                         '    low=evaluate(MIN_TCP_Z_MM,opening)',
                                         '    if carrying:\n'
                                         "        if grasp_q is None: raise ValueError('Source joint solution required "
                                         "for upright grasp')\n"
                                         '        anchor=frames(grasp_q)[-1]\n'
                                         '        '
                                         'work_center,work_rotation=upright_grasp_transform(anchor,float(work_z_mm)/1000,held)\n'
                                         '        '
                                         'low_center,low_rotation=upright_grasp_transform(anchor,MIN_TCP_Z_MM/1000,held)\n'
                                         '        work=evaluate(float(work_z_mm),opening,work_center,work_rotation)\n'
                                         '        low=evaluate(MIN_TCP_Z_MM,opening,low_center,low_rotation)\n'
                                         '    else:\n'
                                         '        work=evaluate(float(work_z_mm),opening)\n'
                                         '        low=evaluate(MIN_TCP_Z_MM,opening)'),
                                        ('        '
                                         'center,rotation=upright_grasp_transform(pose_transform(pick),MIN_TCP_Z_MM/1000,held)\n'
                                         '        '
                                         "results['lower_plane_grasp_offset_hypothesis']=evaluate(MIN_TCP_Z_MM,opening,center,rotation)\n"
                                         "        results['lower_plane_grasp_offset_tcp_mm']=(center*1000).tolist()\n"
                                         "        results['lower_plane_grasp_rotation_tcp']=rotation.tolist()\n"
                                         '        if grasp_q is not None:\n'
                                         '            '
                                         'model=PrecisionModel(MIN_TCP_Z_MM/1000,held.height,obstacles,opening)\n'
                                         '            '
                                         "results['support_contact']=supported_contact_report(model,qs,held,pick,place,grasp_q,name)",
                                         '        '
                                         "results['lower_plane_grasp_offset_tcp_mm']=(low_center*1000).tolist()\n"
                                         "        results['lower_plane_grasp_rotation_tcp']=low_rotation.tolist()\n"
                                         '        '
                                         'model=PrecisionModel(MIN_TCP_Z_MM/1000,held.height,obstacles,opening)\n'
                                         '        '
                                         "results['support_contact']=supported_contact_report(model,qs,held,pick,place,grasp_q,name)")],
 'robot_controller/pick_place.py': [("observed_release_mm=data['samples']['place']['position_mm'])",
                                     "observed_release_mm=data['samples']['place']['position_mm'],grasp_q=route[1]['target_q_rad'])"),
                                    ('from robot_controller.precision_model import PrecisionModel, PROFILE, '
                                     'scene_from_snapshot, Piece, supported_piece_center_hypothesis, '
                                     'nominal_held_center',
                                     'from robot_controller.precision_model import PrecisionModel, PROFILE, '
                                     'scene_from_snapshot, Piece, nominal_held_center'),
                                    ('                            '
                                     "hypothesis=supported_piece_center_hypothesis(a,board['contact_z_mm']/1000,held.height,held.xy)\n",
                                     ''),
                                    ('                            '
                                     "log['held_center_hypothesis']={'center_tcp_mm':(hypothesis*1000).tolist(),'basis':'Nominal "
                                     'support plane, assumed upright piece and source XY; not '
                                     "measured','validated':False}",
                                     "                            log['held_geometry_nominal']['basis']='Reference "
                                     'dimensions only; active grasp transform is upright at source, see '
                                     "phase_clearance'\n"
                                     '                            '
                                     "log['held_geometry_nominal']['used_for_phase_geometry']=False"),
                                    ('                                '
                                     "r['precision_geometry']=gm.diagnose(r['sampled_q_rad'],target=src if "
                                     "name=='lower_pick' else None,allow_finger_contact=name=='lower_pick',held=held "
                                     'if carrying else None,contact_endpoint=contact_endpoint)\n'
                                     '                                if carrying:\n'
                                     '                                    '
                                     "r['held_offset_hypothesis']=gm.diagnose(r['sampled_q_rad'],held=held,held_center_local=hypothesis,contact_endpoint=contact_endpoint)",
                                     ''),
                                    ("                                r['geometry_note']='Diagnostic cylinder and "
                                     'existing capsule/box envelopes; jaw sweep, intended contact, grasp transform and '
                                     "accessories not validated.'",
                                     '                                '
                                     "r['precision_geometry']=r['phase_clearance']['working_plane_comparison']\n"
                                     '                                if carrying:\n'
                                     '                                    '
                                     "r['held_offset_hypothesis']=r['phase_clearance']['lower_plane_hypothesis']\n"
                                     "                                r['geometry_note']='Upright source cylinder with "
                                     'rigid grasp transform; support plane, jaw sweep and accessories unverified. '
                                     "Working-plane comparison is reference only.'"),
                                    ('                                '
                                     "gm=PrecisionModel(board['contact_z_mm']/1000,board['piece_height_mm']/1000,obstacles,closed "
                                     'if carrying else opened)\n',
                                     ''),
                                    ("'scene':scene,'geometry_profile':PROFILE}",
                                     "'scene':scene,'geometry_profile':{**PROFILE,'held_piece_model':'upright source "
                                     "cylinder; rigid grasp transform','held_transform_basis':'unverified support "
                                     "plane and source pose, with separate nominal FK anchor'}}")],
 'robot_controller/precision_model.py': [('    def '
                                          'check(self,q,*,target=None,allow_finger_contact=False,held=None,held_center_local=None):',
                                          '    def '
                                          'pair_gaps(self,q,*,target=None,allow_finger_contact=False,held=None,held_center_local=None,held_rotation_local=None):'),
                                         ('            carried=cylinder_bounds(T,center,held.radius,held.height)',
                                          '            if held_rotation_local is None:\n'
                                          '                carried=cylinder_bounds(T,center,held.radius,held.height)\n'
                                          '            else:\n'
                                          '                # Center and orientation form ONE rigid grasp transform. A '
                                          'standing\n'
                                          '                # source piece is upright in Base, not automatically tilted '
                                          'with TCP.\n'
                                          '                C=T.copy()\n'
                                          '                C[:3,3]=T[:3,:3]@np.asarray(center,float)+T[:3,3]\n'
                                          '                C[:3,:3]=T[:3,:3]@np.asarray(held_rotation_local,float)\n'
                                          '                '
                                          'carried=cylinder_bounds(C,np.zeros(3),held.radius,held.height)'),
                                         ('        gap,pair=min(gaps,key=lambda x:x[0]);return float(gap),pair',
                                          '        return gaps\n'
                                          '\n'
                                          '    def check(self,q,**kwargs):\n'
                                          '        gap,pair=min(self.pair_gaps(q,**kwargs),key=lambda x:x[0]);return '
                                          'float(gap),pair')]}
REPORT='\n\n## HF05 — upright supported piece and zero-contact diagnostics (05/12/2026, partial candidate)\n- Base main `1916dd7fe161c01c9b7a7db6d9f95327836efc56` (HF04); last fully accepted T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`. User clarified resting piece is upright, support contact at zero is expected. HF04 log: all 7 height checks passed, 173 samples, lowest nominal TCP 5.681176 mm; no motion.\n- C05/C08: preserve upright source cylinder by transforming center AND orientation into the grasp frame. Compare commanded endpoint against nominal FK independently. Only exact zero within floating-point roundoff of held/table at lift start or placement end is expected support contact, not a positive-margin requirement. Negative values and every other pair remain visible; no blanket endpoint exemption or penetration tolerance. 4.8 mm remains a hypothetical support plane and application TCP minimum, not measured physical surface. Working-plane comparisons remain reference only; the incorrect TCP-aligned carried model is no longer evaluated in the active pick/place or phase path. Legacy API remains for other consumers. C06/C10: preview passes source joint solution, UI separates diagnostic findings from readiness, combined blockers retained for existing consumers. No runtime authority or device/route guard changed; no calibration, target, TCP, speed or Home changed. T12/R01, scene, strict profile and actual geometry/provider remain open.\n- E25: focused offline geometry tests and HF04 log replay; see history/T07_09_HF05/test_result.log. Full matching Development Assets not available; no full regression, Windows or robot validation. Excel STALE. No commit/push.\n'
def replace(text, old, new):
    if text.count(old)!=1: raise ValueError('Anchor not unique: '+old[:100])
    return text.replace(old,new,1)

def transform(path,s):
    if path in CHANGES:
        for a,b in CHANGES[path]: s=replace(s,a,b)
        return s
    if path=='PROJECT_STATE.md':
        s=re.sub(r'HEAD GitHub nền `[^`]+` \([^\n]*?\)', 'HEAD GitHub nền `'+BASE+'` (HF04 trên main)',s,count=1)
    return s.rstrip()+REPORT

def blob(raw):
    return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
def normalized(raw): return raw.replace(b'\r\n',b'\n')
def verify(p,expected):
    if not p.is_file() or p.is_symlink(): raise ValueError('Missing/non-regular file: '+str(p))
    raw=p.read_bytes()
    if len(expected)!=40 or any(c not in '0123456789abcdef' for c in expected):
        raise ValueError('Invalid updater manifest SHA-1: '+str(p))
    actual, lf = blob(raw), blob(normalized(raw))
    if expected not in (actual, lf):
        raise ValueError(f'Base blob mismatch: {p} | expected={expected} | raw={actual} | LF={lf}')
    return raw

def atomic(p,data):
    p.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix='.t789_',dir=p.parent)
    try:
        with os.fdopen(fd,'wb') as f: f.write(data)
        os.replace(name,p)
    finally:
        if os.path.exists(name): os.unlink(name)

def git(*args): return subprocess.check_output(['git','-C',str(ROOT),*args],text=True).strip()
def check_root():
    if Path(git('rev-parse','--show-toplevel')).resolve()!=ROOT: raise ValueError('Extract update.bat into exact Git repository root')
    if not (ROOT/'.git').is_dir(): raise ValueError('Normal local Git checkout required')

def make_plan():
    check_root()
    if git('rev-parse','HEAD')!=BASE: raise ValueError('HEAD differs from required base '+BASE)
    for path,sha in {**BLOBS,**READ_ONLY}.items():
        actual=git('rev-parse',BASE+':'+path)
        if actual!=sha: raise ValueError(f'Manifest does not match base Git tree: {path} expected={sha} tree={actual}')
    for path,sha in READ_ONLY.items(): verify(ROOT/path,sha)
    old={}; new={}
    for path,sha in BLOBS.items():
        raw=verify(ROOT/path,sha);old[path]=raw
        value=transform(path,normalized(raw).decode('utf-8'))
        if path.endswith('.py'): compile(value,path,'exec')
        new[path]=value.encode('utf-8')
    for path,source in NEW.items():
        if (ROOT/path).exists(): raise ValueError('New path already exists: '+path)
        raw=(HERE/source).read_bytes()
        if path.endswith('.py'): compile(raw,path,'exec')
        old[path]=None;new[path]=raw
    return old,new

def rollback():
    check_root(); manifest=json.loads((BACKUP/'manifest.json').read_text(encoding='utf-8'))
    for path,entry in manifest.items():
        p=ROOT/path
        if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=entry['after']: raise ValueError('Rollback refused: local change at '+path)
    for path,entry in manifest.items():
        p=ROOT/path
        if entry['existed']: atomic(p,(BACKUP/'files'/path).read_bytes())
        else: p.unlink()
    shutil.rmtree(BACKUP);print('ROLLBACK OK')

def main():
    if '--rollback' in sys.argv: rollback();return
    old,new=make_plan()
    print('Verified base',BASE,'; compile and anchors OK;',len(new),'changed/new files')
    if '--check' in sys.argv: return
    if BACKUP.exists(): raise ValueError('Existing backup; rollback or archive it first')
    BACKUP.mkdir(parents=True)
    manifest={}
    try:
        for path,raw in old.items():
            if raw is not None: atomic(BACKUP/'files'/path,raw)
            manifest[path]={'existed':raw is not None,'after':hashlib.sha256(new[path]).hexdigest()}
        atomic(BACKUP/'manifest.json',json.dumps(manifest,indent=2).encode())
    except BaseException:
        shutil.rmtree(BACKUP);raise
    done=[]
    try:
        for path,data in new.items():
            atomic(ROOT/path,data);done.append(path);print('Updated',path)
    except BaseException:
        for path in reversed(done):
            if old[path] is None: (ROOT/path).unlink()
            else: atomic(ROOT/path,old[path])
        shutil.rmtree(BACKUP);raise
    print('UPDATE OK; HF05 partial candidate. Independent hardware reviewer remains required. No tests or device commands executed.')
    print('Rollback: update.bat --rollback')

if __name__=='__main__':
    try: main()
    except Exception as e: print('STOP:',e);sys.exit(1)

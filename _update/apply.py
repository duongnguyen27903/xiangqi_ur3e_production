from pathlib import Path
import hashlib, json, os, shutil, subprocess, sys, tempfile, re
BASE='2ffd97b6c6e05bbc6ef696a1c2166bb053de190b'
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
BACKUP=ROOT/'.git'/'t07_09_hf06_backup'
BLOBS={'ARCHITECTURE.md': '3af55fdbfdc5e76a45dcfc56b547e6ffe3cae784',
 'CHANGELOG.md': '1df1f5b551811370c7ac1342430ded8cf3b12e0b',
 'PROJECT_STATE.md': '9cb8b21db1141e04d7ccf8e0a3167020aae0c705',
 'ROADMAP.md': 'e6ed2052da44ee2123cea51080480983acd59509',
 'SYSTEM_DESCRIPTION.md': '0c00ca5bc74c54268215db7c96d0cb9e50c683f3',
 'app.py': 'f82662ee2d6413e79002619cf14269876f665ced',
 'docs/tracking/acceptance.md': 'bd19f3a535798879c401b6db0568e75e09c1d6f3',
 'docs/tracking/decisions.md': '1be240bf21e940c606e1fae233290cc331e95d8f',
 'docs/tracking/development_assets.md': '2929c8f442fe35e6fd95a84a4e1de660eea6bdd4',
 'docs/tracking/issues.md': '494dda46639e8464ed8ffd317836ccbac9d402c2',
 'docs/tracking/journal.md': 'c0c4393eb1dede4f179aaadb5af063f7d29d2d25',
 'robot_controller/hardware_cycle.py': '6150ddf20bb9d55854749978be0340a797a3946d',
 'robot_controller/motion_cycle.py': '8d2cc0bb0a54d46596be404be9a1472f399d1895',
 'robot_controller/phase_geometry.py': 'dea427d47c9d5624af23ecf5958460ccfdf577bc',
 'robot_controller/pick_place.py': '463d6159920478cb8c17fccba2c0291133264520',
 'robot_controller/work_height.py': '6063c5f4502cdbd9d474c44e7a60860f082bf22c'}
READ_ONLY={'AGENTS.md': 'a4d8a94e54d959dab2ba54656764d143f3f41a68',
 'config/board_test.yaml': '333bdcdc4baa1515f9bf0b346051199333bed8c0',
 'config/project_datum.json': '8ddd025c73eacb3e48b396edd6b6ea35631dbe67',
 'robot_controller/cycle_preflight.py': '9af4d92ed09b28ce81e4190518d579d14c66f24b',
 'robot_controller/cycle_preview.py': '195e5e99640d17700f8e5326c72d8634511fafc2',
 'robot_controller/kinematics.py': 'bb7d1448c0e2fae7f60d066830c924705ac3c62f',
 'robot_controller/nominal_kinematics.py': '3fb07d63f0e6312821401e6621b43731cb54b90d',
 'robot_controller/pose_math.py': '5527d58b14c0b4d77cd7060c0c30fe93ad318b95',
 'robot_controller/precision_model.py': 'f51265be86a0123681bb90e02daed1bc3bdad2cd',
 'robot_controller/route_plan.py': '144e219dee422db3541325253462fff7352b6e57',
 'robot_controller/safety_service.py': '00b7ff00aaff31d1c6f08993de3e2a3073fda4dc',
 'robot_controller/supervised_game.py': 'e22e4a3f7e57148512fa4be4c6328bfb8b4b1986',
 'vision/contact_reference.py': '8e434488dc3b8e75d0ada90f23ce9b6051d42fb7'}
NEW={'docs/tracking/history/T07_09_HF06/test_result.log': 'test_result.log'}
CHANGES={'app.py': [('from vision.project_datum import reference_z_mm',
             'from vision.project_datum import reference_z_mm\n'
             'from robot_controller.work_height import display_gap_mm'),
            ('        if data.get("alternate_transfer_preview"):msg+=',
             '        if data.get("release_lift_mm") is not None:\n'
             '            msg+=f"\\n\\nZ nhả cao hơn pose đặt đã dạy {data[\'release_lift_mm\']:g} mm; chờ xác minh '
             'quân đã nằm ổn định sau nhả."\n'
             '        if data.get("alternate_transfer_preview"):msg+='),
            ('khe hở theo pose đích {gap:.3f} mm, theo FK danh định {fk:.3f} mm. Tiếp xúc 0 mm là bình thường; số âm '
             'vẫn cần rà soát.',
             'khe hở theo pose đích {display_gap_mm(gap)} mm, theo FK danh định {display_gap_mm(fk)} mm (làm tròn hiển '
             'thị; xem log chính xác). Tiếp xúc 0 mm là bình thường; số âm vẫn cần rà soát.')],
 'robot_controller/hardware_cycle.py': [('from robot_controller.work_height import MIN_TCP_Z_MM, require_tcp_height',
                                         'from robot_controller.work_height import MIN_TCP_Z_MM, require_tcp_height, '
                                         'RELEASE_LIFT_MM, POSITION_TOLERANCE_MM, cycle_arrived'),
                                        ("                log['minimum_tcp_z_mm'] = MIN_TCP_Z_MM",
                                         "                log['minimum_tcp_z_mm'] = MIN_TCP_Z_MM\n"
                                         "                log['release_lift_mm'] = RELEASE_LIFT_MM\n"
                                         "                log['position_tolerance_mm'] = POSITION_TOLERANCE_MM\n"
                                         "                log['pick_pose_m_rad'] = pick.tolist()\n"
                                         "                log['place_pose_m_rad'] = place.tolist()"),
                                        ('                                    pose_check=require_tcp_height)',
                                         '                                    '
                                         'pose_check=require_tcp_height,arrival_check=cycle_arrived)')],
 'robot_controller/motion_cycle.py': [('pre_leg=None,post_leg=None,pose_check=None):',
                                       'pre_leg=None,post_leg=None,pose_check=None,arrival_check=None):'),
                                      ('                pose_ok=leg.pose is None or pose_math.arrived(actual,leg.pose)',
                                       '                pose_ok=leg.pose is None or (arrival_check or '
                                       'pose_math.arrived)(actual,leg.pose)')],
 'robot_controller/phase_geometry.py': [('raw=[]; review=[]; contacts=[]',
                                         'raw=[]; review=[]; contacts=[]; near_contacts=[]'),
                                        ('                contacts.append(row)\n            else: review.append(row)',
                                         '                contacts.append(row)\n'
                                         "            elif i==endpoint and pair=='held/table' and 0 < gap <= .001:\n"
                                         '                near_contacts.append(row)\n'
                                         '            else: review.append(row)'),
                                        ("'raw_minimum':minimum,'non_contact_minimum':other,'expected_zero_contacts':contacts,",
                                         "'raw_minimum':minimum,'non_contact_minimum':other,'expected_zero_contacts':contacts,\n"
                                         "            'expected_near_support_contacts':near_contacts,")],
 'robot_controller/pick_place.py': [('Exact taught work poses are never silently lowered/raised to find IK.',
                                     'Exact taught work poses are never silently lowered/raised to find IK.\n'
                                     'Placement uses the explicit application release offset; stored teaching is '
                                     'unchanged.'),
                                    ('from robot_controller.work_height import reference_report, require_tcp_height',
                                     'from robot_controller.work_height import reference_report, require_tcp_height, '
                                     'release_target, RELEASE_LIFT_MM'),
                                    ("            p[3:]=pose_math.vec(s['tcp_m_rad'])[3:];targets.append(p)",
                                     "            p[3:]=pose_math.vec(s['tcp_m_rad'])[3:]\n"
                                     "            if role=='place': p=release_target(p)\n"
                                     '            targets.append(p)'),
                                    ("'pick_pose_m_rad':a.tolist(),'place_pose_m_rad':b.tolist(),'device':data['device'],'attempts':[],",
                                     "'pick_pose_m_rad':a.tolist(),'place_pose_m_rad':b.tolist(),'release_lift_mm':RELEASE_LIFT_MM,\n"
                                     '             '
                                     "'taught_place_reference_z_mm':float(b[2]*1000-RELEASE_LIFT_MM),'device':data['device'],'attempts':[],")],
 'robot_controller/work_height.py': [('import math\n',
                                      'import math\nimport numpy as np\nfrom robot_controller import pose_math\n'),
                                     ('MIN_TCP_Z_MM = 4.8\n',
                                      'MIN_TCP_Z_MM = 4.8\n'
                                      'RELEASE_LIFT_MM = 1.0\n'
                                      'POSITION_TOLERANCE_MM = 1.0\n'
                                      '\n'
                                      '\n'
                                      'def release_target(taught_place):\n'
                                      '    """Application release target, 1 mm above the taught place pose; no '
                                      'mutation."""\n'
                                      '    p=vec(taught_place).copy()\n'
                                      '    p[2]+=RELEASE_LIFT_MM/1000\n'
                                      '    return p\n'
                                      '\n'
                                      '\n'
                                      'def cycle_arrived(actual, target):\n'
                                      '    """Position tolerance only, not a collision allowance. Preserve angular '
                                      'check."""\n'
                                      '    actual=vec(actual); target=vec(target)\n'
                                      '    return '
                                      'bool(np.linalg.norm(actual[:3]-target[:3])<=POSITION_TOLERANCE_MM/1000+1e-12\n'
                                      '                and pose_math.angle(actual,target)<=math.radians(1))\n'
                                      '\n'
                                      '\n'
                                      'def display_gap_mm(gap):\n'
                                      '    """Near-zero nonnegative display only. Never hide the sign of '
                                      'penetration."""\n'
                                      '    g=float(gap)\n'
                                      "    if not math.isfinite(g): raise ValueError('Invalid geometry gap')\n"
                                      "    if g<0: return f'{g:.3f}' if g<=-.0005 else f'{g:.3g}'\n"
                                      "    if g<=1: return '≈0'\n"
                                      "    return f'{g:.0f}'\n"),
                                     ("'minimum_tcp_z_mm':MIN_TCP_Z_MM,",
                                      "'minimum_tcp_z_mm':MIN_TCP_Z_MM,\n"
                                      '            '
                                      "'release_lift_mm':RELEASE_LIFT_MM,'position_tolerance_mm':POSITION_TOLERANCE_MM,")]}
REPORT=('\n'
 '\n'
 '## HF06 — explicit release height and cycle positioning tolerance (05/12/2026, partial candidate)\n'
 '- Base main `2ffd97b6c6e05bbc6ef696a1c2166bb053de190b` (HF05); last fully accepted T02 '
 '`27206b46c60dab9e6e8c384290ec768c32951b1a`.\n'
 '- Operator requested +1 mm release height and 1 mm positioning tolerance. `work_height.py` owns explicit release '
 'offset, position tolerance and presentation-only near-zero formatting. `PickPlace.targets()` is shared by preview, '
 'native candidate and PickPlaceService; applies +1 mm once to destination Z, leaves taught poses, pick Z, '
 'orientation, XY, transit, TCP and Home unchanged. Actual drop height depends on grasp and physical surface; not '
 'claimed to be measured 1 mm. Existing provider must review the new endpoints; stale routes remain rejected.\n'
 '- `motion_cycle.execute` gains optional arrival predicate, used only by supervised PickPlaceService (1 mm Euclidean '
 'position tolerance; existing 1 degree orientation). Default consumers retain 2 mm. Keep 4.8 mm TCP minimum, '
 'controller interlocks, exact route/candidate and device/ownership guards, independent grasp/release/board '
 'verification, stop/no retry. Positive 0–1 mm displays near zero; for the intended held/table endpoint only, positive '
 'gaps up to 1 mm are treated as near support, with raw values retained. All other pair thresholds and negative '
 'diagnostics remain unchanged. No validated provider, no new authority, no bypass of historical profile or missing '
 'scene. T12/R01 still blocked. The requested complete independent physical execution is not delivered in this patch.\n'
 '- E26: focused offline tests only, no new native IK results, no Windows/robot/full runtime regression. Matching '
 'complete Development Assets unavailable (HF05 supplement available only); Excel STALE. No commit/push. See '
 'history/T07_09_HF06/test_result.log.\n')
def replace(text, old, new):
    if text.count(old)!=1: raise ValueError('Anchor not unique: '+old[:100])
    return text.replace(old,new,1)

def transform(path,s):
    if path in CHANGES:
        for a,b in CHANGES[path]: s=replace(s,a,b)
        return s
    if path=='PROJECT_STATE.md':
        s=re.sub(r'HEAD GitHub nền `[^`]+` \([^\n]*?\)', 'HEAD GitHub nền `'+BASE+'` (HF05 trên main)',s,count=1)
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
    print('UPDATE OK; HF06 partial candidate. Independent hardware reviewer remains required. No tests or device commands executed.')
    print('Rollback: update.bat --rollback')

if __name__=='__main__':
    try: main()
    except Exception as e: print('STOP:',e);sys.exit(1)

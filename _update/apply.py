from pathlib import Path
import hashlib, json, os, shutil, subprocess, sys, tempfile, re
BASE='f572dad1dd85a26a69ee50b14ea56e92c0e8e55f'
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
BACKUP=ROOT/'.git'/'t07_09_hf04_backup'
BLOBS={'ARCHITECTURE.md': 'e4d2fbb1c98939cad8d5b8e1a6d067ee7b5d735c',
 'CHANGELOG.md': '1a0dd6f2f4611af0db15213f6391a5802f146db2',
 'PROJECT_STATE.md': '649c112e3edb8276b6f0c85a73e5636b4bc4360c',
 'ROADMAP.md': 'ba905d8fe2ca26ca6371d6b298b2a3de6ae224b0',
 'SYSTEM_DESCRIPTION.md': 'b3c0c457e447a6d480986f0c316e5b0b4e092011',
 'app.py': 'c82cb1ab72a39a37888791a042a72f03ca2459c4',
 'docs/tracking/acceptance.md': '4548985e46b5e2f1072d5917554f6392ccebd6f2',
 'docs/tracking/decisions.md': '4cedd7106b3a4b4d4a40adb000b99d7648515547',
 'docs/tracking/development_assets.md': 'f2aa87c59a549e39715288bae277ad07c151b0de',
 'docs/tracking/issues.md': '48ae48f59d8e056636642a7b587a0b8d45c7207d',
 'docs/tracking/journal.md': '56d07f68ad0244756e4a8779aaf63b1b2934256d',
 'robot_controller/cycle_preview.py': '0766734a4b8fb0facd61ac570d367e05ad1b91d9',
 'robot_controller/hardware_cycle.py': '53ce3de680e17e80e462bdcdbcf2a0cec86963c7',
 'robot_controller/motion_cycle.py': '881d8e3bcbab3cbcc51db20a90e95862d69f5083',
 'robot_controller/pick_place.py': '55b6128bb002736b3141caef42faa98abf554b9f'}
READ_ONLY={'AGENTS.md': 'a4d8a94e54d959dab2ba54656764d143f3f41a68',
 'config/board_test.yaml': '333bdcdc4baa1515f9bf0b346051199333bed8c0',
 'config/project_datum.json': '8ddd025c73eacb3e48b396edd6b6ea35631dbe67',
 'robot_controller/nominal_kinematics.py': '3fb07d63f0e6312821401e6621b43731cb54b90d',
 'robot_controller/precision_model.py': '271a2e13c6a7d8b06e546c13cfb3cd392542664b',
 'robot_controller/proxy_geometry.py': '947d7d412452b38323e1d71ca27498ad628b7848',
 'robot_controller/route_plan.py': '144e219dee422db3541325253462fff7352b6e57',
 'robot_controller/safety_service.py': '00b7ff00aaff31d1c6f08993de3e2a3073fda4dc',
 'robot_controller/ur3e_driver.py': 'a8d432ca350230c95be678232e8049c3bb0ec3b0',
 'vision/contact_reference.py': '8e434488dc3b8e75d0ada90f23ce9b6051d42fb7',
 'vision/project_datum.py': '16fe8365780eb0741c0f2d79e228e16ca8853c24'}
NEW={'docs/tracking/history/T07_09_HF04/test_result.log': 'test_result.log',
 'robot_controller/phase_geometry.py': 'phase_geometry.py',
 'robot_controller/work_height.py': 'work_height.py'}
CHANGES={'app.py': [("        c=review['contact_candidate']\n"
             "        if c['measured_min_z_mm'] is not None:\n"
             '            msg+=f"\\n\\nZ thấp nhất đo được: {c[\'measured_min_z_mm\']:.3f} mm; Mốc dự án '
             "{c['candidate_z_mm']:.2f} mm thấp hơn {c['below_measured_min_mm']:.3f} mm (mốc khai báo, không phải đích "
             'chạy)."',
             "        c=review['contact_candidate']\n"
             "        policy=data.get('working_height_policy')\n"
             '        if policy:\n'
             "            heights=[r['phase_clearance']['tcp_height'] for r in data['planned_route']]\n"
             "            n=sum(h['height_condition_met'] for h in heights)\n"
             '            msg+=f"\\n\\n**Giới hạn TCP {policy[\'minimum_tcp_z_mm\']:.2f} mm: {n}/{len(heights)} chặng '
             "đạt kiểm tra mẫu/đích.** Z làm việc {policy['working_reference_mm']:.2f} mm; không đồng nghĩa xác nhận "
             'va chạm."\n'
             '            msg+="\\nMặt đỡ 4.8 mm chỉ là giả thuyết đối chiếu; xem phase_clearance. Mốc P1–P4 là điểm '
             'tiếp cận được dạy, không phải mặt bàn vật lý."\n'
             "        elif c['measured_min_z_mm'] is not None:\n"
             '            msg+=f"\\n\\nZ thấp nhất P1-P4: {c[\'measured_min_z_mm\']:.3f} mm (mốc tham chiếu, không '
             'phải giới hạn va chạm)."'),
            ('        msg+=f"\\n\\nMô hình nhiều khối: {len(warnings)}/{len(data[\'planned_route\'])} chặng có vùng '
             'chồng lấn ước lượng. Xem log từng chặng; không phải xác nhận an toàn."',
             '        msg+=f"\\n\\nSo sánh theo mặt phẳng làm việc cũ: {len(warnings)}/{len(data[\'planned_route\'])} '
             'chặng có chồng lấn ước lượng. Đây không phải kết luận va chạm mặt bàn vật lý; xem phase_clearance."')],
 'robot_controller/cycle_preview.py': [('    rows=[]\n    for leg in route:', '    rows=[]\n    for leg in route:'),
                                       ('        if flagged:blockers.append(f"{leg[\'name\']}: estimated clearance '
                                        'below review threshold")',
                                        "        phase=leg.get('phase_clearance')\n"
                                        '        if phase is None:\n'
                                        '            if flagged:blockers.append(f"{leg[\'name\']}: estimated clearance '
                                        'below review threshold")\n'
                                        '        else:\n'
                                        "            if phase['tcp_height']['height_condition_met'] is not True:\n"
                                        '                blockers.append(f"{leg[\'name\']}: TCP below application '
                                        'minimum")\n'
                                        '            # Report old transit-plane values separately from local '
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
                                        'required (see phase_clearance; proxy transit plane is not physical '
                                        'surface)")'),
                                       ('                     '
                                        "'closest_pair':g['closest_pair'],'review_required':flagged,",
                                        '                     '
                                        "'closest_pair':g['closest_pair'],'review_required':flagged,\n"
                                        "                     'phase_clearance':phase, "
                                        "'legacy_reference_review_required':old<margin or new<margin or "
                                        "g.get('possible_overlap') is not False,")],
 'robot_controller/hardware_cycle.py': [('from robot_controller.safety_service import SafetyService',
                                         'from robot_controller.safety_service import SafetyService\n'
                                         'from robot_controller.work_height import MIN_TCP_Z_MM, require_tcp_height'),
                                        ('                pick, place = self.pp.targets(reg, taught, src, dst)',
                                         '                pick, place = self.pp.targets(reg, taught, src, dst)\n'
                                         "                log['minimum_tcp_z_mm'] = MIN_TCP_Z_MM\n"
                                         '                require_tcp_height(pick); require_tcp_height(place)'),
                                        ('                if candidate is not None:\n'
                                         '                    '
                                         "log['candidate_snapshot_digest']=candidate.snapshot_digest",
                                         '                for leg in legs:\n'
                                         '                    if leg.pose is not None: require_tcp_height(leg.pose)\n'
                                         '                if candidate is not None:\n'
                                         '                    '
                                         "log['candidate_snapshot_digest']=candidate.snapshot_digest"),
                                        ('                    _, q, _ = arm.state(rr, True)',
                                         '                    pose, q, _ = arm.state(rr, True)\n'
                                         '                    require_tcp_height(pose)'),
                                        ('                                    post_leg=lambda p,q,l: '
                                         'SafetyService.checked_callback(route.check_end,p,q,l))',
                                         '                                    post_leg=lambda p,q,l: '
                                         'SafetyService.checked_callback(route.check_end,p,q,l),\n'
                                         '                                    pose_check=require_tcp_height)')],
 'robot_controller/motion_cycle.py': [('joint_accel=.2,linear_accel=.03,pre_leg=None,post_leg=None):',
                                       'joint_accel=.2,linear_accel=.03,pre_leg=None,post_leg=None,pose_check=None):'),
                                      ('    actual,q,_=motion.state(rr,True)\n    for leg in legs:',
                                       '    actual,q,_=motion.state(rr,True)\n'
                                       '    if pose_check is not None: pose_check(actual)\n'
                                       '    for leg in legs:'),
                                      ('        actual,q,_=motion.state(rr,True)\n        if pre_leg is not None:',
                                       '        actual,q,_=motion.state(rr,True)\n'
                                       '        if pose_check is not None:\n'
                                       '            pose_check(actual)\n'
                                       '            if leg.pose is not None: pose_check(leg.pose)\n'
                                       '        if pre_leg is not None:'),
                                      ('                check_identity();actual,q,qd=motion.state(rr)\n'
                                       '                pose_ok=',
                                       '                check_identity();actual,q,qd=motion.state(rr)\n'
                                       '                if pose_check is not None: pose_check(actual)\n'
                                       '                pose_ok=')],
 'robot_controller/pick_place.py': [('from vision.contact_reference import contact_z_mm',
                                     'from vision.contact_reference import contact_z_mm\n'
                                     'from robot_controller.work_height import reference_report, require_tcp_height\n'
                                     'from robot_controller.phase_geometry import diagnose_phase'),
                                    ('        datum=reference_z_mm()',
                                     '        datum=reference_z_mm()\n'
                                     '        '
                                     "height_policy=reference_report(datum,board['contact_z_mm']+board['piece_height_mm'])\n"
                                     '        if strict_candidate:\n'
                                     '            require_tcp_height(a); require_tcp_height(b)'),
                                    ("        if 'preview_compatibility' in data:",
                                     "        log['working_height_policy']=height_policy\n"
                                     '        '
                                     "log['contact_plane_comparison']['measured_reference_scope']=height_policy['p1_p4_scope']\n"
                                     "        if 'preview_compatibility' in data:"),
                                    ("                                r['geometry_note']='Diagnostic cylinder and "
                                     'existing capsule/box envelopes; jaw sweep, intended contact, grasp transform and '
                                     "accessories not validated.'",
                                     '                                '
                                     "r['phase_clearance']=diagnose_phase(r,work_z_mm=datum,pieces=pieces,held=held,pick=a,place=b,src=src,dst=dst,open_mm=opened,observed_grasp_mm=closed,observed_release_mm=data['samples']['place']['position_mm'])\n"
                                     "                                r['geometry_note']='Diagnostic cylinder and "
                                     'existing capsule/box envelopes; jaw sweep, intended contact, grasp transform and '
                                     "accessories not validated.'"),
                                    ('                            if strict_candidate:\n'
                                     '                                if self.context()[1]!=key or '
                                     'digest(self.load())!=digest(data):',
                                     '                            if strict_candidate:\n'
                                     '                                if not '
                                     "all(r['phase_clearance']['tcp_height']['height_condition_met'] for r in route):\n"
                                     "                                    raise ValueError('Candidate TCP height below "
                                     "application minimum; inspect sampled route')\n"
                                     '                                if self.context()[1]!=key or '
                                     'digest(self.load())!=digest(data):')]}
REPORT=('\n'
 '\n'
 '## HF04 — independent work-height and phase geometry (05/12/2026, partial candidate)\n'
 '- Base main `f572dad1dd85a26a69ee50b14ea56e92c0e8e55f` (HF03); last fully accepted T02 '
 '`27206b46c60dab9e6e8c384290ec768c32951b1a`.\n'
 '- Operator clarified 5.75 mm is a chosen working TCP reference; P1–P4 are approach observations with clearance, not '
 'verified physical surface. Operator reported 4.8 mm without alarm and requested it as minimum application TCP Z. No '
 'claim that absence of alarm proves clearance. Physical surface remains unknown. Existing persisted '
 'datum/calibration/config/poses and IDs unchanged to preserve compatibility; new work_height.py defines '
 'interpretation and height-only checks.\n'
 '- C05/C08: independent phase_geometry.py uses existing PrecisionModel for actual jaw state and held/placed '
 'obstacles, compares nominal work-plane and hypothetical support at 4.8 mm (not validated); checks open fingers '
 'against source without exemption, logs alternate grasp offset and release opening. Legacy transit proxy retained as '
 'reference, no reduction of execution checks. Nominal FK samples and Cartesian endpoints reported separately; not '
 'continuous clearance proof. No jaw sweep validation.\n'
 '- C06/C08/C10: strict native candidate checks TCP target/sample floor; PickPlaceService checks taught and reviewed '
 'Cartesian endpoints and initial actual pose; optional pose_check in motion_cycle.execute monitors feedback during '
 'existing supervised cycle. Default callers unchanged; existing stop-on-fault, independent reviewer, device and '
 'resource checks retained. Software sampling is not a safety-rated limit, can overshoot before stop. No automatic '
 'retry/Home or enabling motion from preview. UI audit reports height separately, does not grant permission. External '
 'commissioned provider still absent; T12/R01 and strict profile/scene validation remain blocked.\n'
 '- E24: focused offline tests and replay, see history/T07_09_HF04/test_result.log. No full matching Development '
 'Assets, full runtime/Windows or real hardware validation. Excel STALE. No commit/push.\n')

def replace(text, old, new):
    if text.count(old)!=1: raise ValueError('Anchor not unique: '+old[:100])
    return text.replace(old,new,1)

def transform(path,s):
    if path in CHANGES:
        for a,b in CHANGES[path]: s=replace(s,a,b)
        return s
    if path=='PROJECT_STATE.md':
        s=re.sub(r'HEAD GitHub nền `[^`]+` \([^\n]*?\)', 'HEAD GitHub nền `'+BASE+'` (HF03 trên main)',s,count=1)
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
    print('UPDATE OK; HF04 partial candidate. Independent hardware reviewer remains required. No tests or device commands executed.')
    print('Rollback: update.bat --rollback')

if __name__=='__main__':
    try: main()
    except Exception as e: print('STOP:',e);sys.exit(1)

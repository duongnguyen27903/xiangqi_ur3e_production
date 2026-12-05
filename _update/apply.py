from pathlib import Path
import hashlib, json, os, shutil, subprocess, sys, tempfile, re
BASE='3d6b6cf3795b22194010a0c802ec4f4997331c1e'
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
BACKUP=ROOT/'.git'/'t09_coordinator_backup'
BLOBS={'ARCHITECTURE.md': '46f6166ecaeaf76fe83344f4958a847fd1907442',
 'CHANGELOG.md': '9b90bc89249b533ba76893a5ed9fc55a1cb638ac',
 'PROJECT_STATE.md': 'bf8664dbe797cd8f4de1e62b243ef47145ca37c7',
 'ROADMAP.md': 'e2860a2607bebeef22b874d9302dbe2aa6ea848f',
 'SYSTEM_DESCRIPTION.md': 'c373a7f8d1b1d9a0704b293ae837d683d344c51c',
 'app.py': '4e934a669c2a330b2432ea356ade35264d466f7e',
 'docs/tracking/acceptance.md': 'fae2657d1d5273949c250cae21a370782c9b6cce',
 'docs/tracking/decisions.md': 'f8357412dda6f928116099028feac8c41d9aa5b3',
 'docs/tracking/development_assets.md': '216aea8ad1bb535d3a866c68c4ae51d6eb696b3d',
 'docs/tracking/issues.md': '248cfb20fd6b6a5083f2bde07c3c5303a2271922',
 'docs/tracking/journal.md': 'e3ce838aad0eba44538369a903961e0ac9662a25',
 'robot_controller/hardware_cycle.py': '54b60b994fc970d6c260e8efa0af4591da9b4c6c',
 'robot_controller/safety_service.py': '00b7ff00aaff31d1c6f08993de3e2a3073fda4dc',
 'robot_controller/supervised_game.py': 'e22e4a3f7e57148512fa4be4c6328bfb8b4b1986'}
READ_ONLY={'AGENTS.md': 'a4d8a94e54d959dab2ba54656764d143f3f41a68',
 'calibration_identity.py': '40f30c0ddac2784ea9e27c47b3e651df2bf3b4af',
 'docs/tracking/D10_motion_gate_policy.md': 'c5d689cc524dcaee34bc2e53b36b4207ffe5004a',
 'docs/tracking/README.md': '66a3a8b1a17bfb3dfa960319b71f5e285e7aaf29',
 'robot_controller/adaptive_motion.py': '0b1822bc242231244cb265d5c4979c66ba29ffb8',
 'robot_controller/gripper_session.py': '13a66429b27553e6825314c971635e9b45e19c7b',
 'robot_controller/motion_cycle.py': '85dbd2fa795cb6dc1a76da56d457da0d9e2152e1',
 'robot_controller/pick_place.py': '7884a186d7d65716293d7e0d3612b9a6d04bda6d',
 'robot_controller/precision_model.py': 'f51265be86a0123681bb90e02daed1bc3bdad2cd',
 'robot_controller/resource_manager.py': '124358783847ac49a3522a562a32eb21a4573aa2',
 'robot_controller/route_plan.py': '144e219dee422db3541325253462fff7352b6e57',
 'robot_controller/work_height.py': 'b77fe8d4bd22377337da59a7245e3cd76c5e35b9',
 'vision/base_registration.py': 'fa4f0639c7c0faaada132f7a0b53497bcd0f98af',
 'vision/fixed_camera.py': 'a59d13073d301751d158ee7698cbbe983f020686'}
NEW={'docs/tracking/history/T09_coordinator/test_result.log': 'test_result.log'}
CHANGES={'app.py': [('import importlib.util\n', ''),
            ('# A lab integrator may supply this trusted Python module after commissioning.\n'
             '# Never load a route authority from preview JSON or a dashboard flag.\n'
             'hardware_cycle=PickPlaceService(pick_place,work_lock,resources=device_resources)\n'
             "if (ROOT / 'robot_controller/commissioned_authority.py').is_file():\n"
             "    authority_path = ROOT / 'robot_controller/commissioned_authority.py'\n"
             "    authority_spec = importlib.util.spec_from_file_location('_commissioned_authority', authority_path)\n"
             '    if authority_spec is None or authority_spec.loader is None:\n'
             "        raise ImportError(f'Cannot load commissioned authority: {authority_path}')\n"
             '    authority_module = importlib.util.module_from_spec(authority_spec)\n'
             '    authority_spec.loader.exec_module(authority_module)\n'
             '    hardware_cycle.authority = authority_module.build_authority(pick_place)',
             '# Explicit in-process composition; no optional Python file loaded from disk.\n'
             '# A real reviewed-route implementation must be supplied at composition time.\n'
             '# The live observation adapter is evaluated only when the service is called.\n'
             'hardware_cycle=PickPlaceService(pick_place,work_lock,resources=device_resources,\n'
             '                               snapshot_provider=lambda src,dst: inspect_yolo(src,dst)[1])'),
            ('            _,frame,_,_=fixed.require_fresh(); fixed.locked()',
             '            captured_monotonic,frame,_,_=fixed.require_fresh(); fixed.locked()'),
            ("            result={'motion_authorized':False,'raw_detections':raw,'snapshot_only':True}",
             '            '
             "result={'motion_authorized':False,'raw_detections':raw,'snapshot_only':True,'captured_monotonic':captured_monotonic}"),
            ('def run_hardware_cycle(src,dst,confirmed,publishing):',
             'def prepare_hardware_cycle(src,dst,confirmed,publishing):\n'
             '    with work_lock:\n'
             '        try:\n'
             '            report=hardware_cycle.prepare(src,dst,confirmed=confirmed,publishing=publishing)\n'
             '            status=f"**Đã chuẩn bị tuyến {src} → {dst}** (RAM; không gửi lệnh). "\n'
             "            if not report['independent_reviewer_configured']:\n"
             "                status+='Chưa có bộ xác minh tuyến vật lý trong hệ thống; chưa được thực thi.'\n"
             '            else:\n'
             "                status+='Kết nối lại kẹp đã xác nhận rỗng; khi thực thi sẽ kiểm tra lại ảnh và tuyến.'\n"
             '            return status,report\n'
             '        except Exception as exc:\n'
             "            return '**Chưa chuẩn bị được tuyến:** "
             "'+str(exc),{'status':'blocked','motion_authorized':False,'error':str(exc)}\n"
             '\n'
             '\n'
             'def run_hardware_cycle(src,dst,confirmed,publishing):'),
            ('report=hardware_cycle.run(src,dst,confirmed=confirmed,publishing=publishing)',
             'report=hardware_cycle.run(src,dst,confirmed=confirmed,publishing=publishing,use_prepared=True)'),
            ('                        hardware_btn=gr.Button("Thực hiện gắp → đặt → '
             'Home",variant="primary",interactive=hardware_cycle.authority is not None)',
             '                        prepare_hw_btn=gr.Button("Chuẩn bị tuyến nguồn → đích (không chuyển động)")\n'
             '                        hardware_btn=gr.Button("Thực hiện gắp → đặt → '
             'Home",variant="primary",interactive=callable(getattr(hardware_cycle.authority,\'prepare_observed_candidate\',None)))'),
            ('                        hardware_btn.click(run_hardware_cycle,',
             '                        '
             'prepare_hw_btn.click(prepare_hardware_cycle,[pp_src,pp_dst,pp_ok,publish_game],[hardware_status,hardware_log],api_name=False)\n'
             '                        hardware_btn.click(run_hardware_cycle,'),
            ('interactive=hardware_cycle.authority is not None).click(game_bridge.execute',
             "interactive=callable(getattr(hardware_cycle.authority,'prepare',None))).click(game_bridge.execute"),
            ('        if hardware_cycle.authority is None or not confirmed or publishing or game_bridge.reserved():',
             "        if not callable(getattr(hardware_cycle.authority,'prepare_observed_candidate',None)) or not "
             'confirmed or publishing or game_bridge.reserved():'),
            ("if hardware_cycle.authority is None else 'Cần DISARM",
             "if not callable(getattr(hardware_cycle.authority,'prepare_observed_candidate',None)) else 'Cần DISARM"),
            ('if hardware_cycle.authority is None else "Chưa chạy chu trình."',
             'if not callable(getattr(hardware_cycle.authority,\'prepare_observed_candidate\',None)) else "Chưa chạy '
             'chu trình."')],
 'robot_controller/hardware_cycle.py': [('from datetime import datetime, timezone\n',
                                         'from datetime import datetime, timezone\n'
                                         'from copy import deepcopy\n'
                                         'import math\n'
                                         'import time\n'),
                                        ('from robot_controller.route_plan import LEG_NAMES, Leg, RoutePlan',
                                         'from robot_controller.route_plan import LEG_NAMES, Leg, RoutePlan, '
                                         'RouteCandidate'),
                                        ('def __init__(self, pick_place, work_lock, authority=None, *, '
                                         'resources=None):',
                                         'def __init__(self, pick_place, work_lock, authority=None, *, resources=None, '
                                         'snapshot_provider=None):'),
                                        ('        self.resources = resources\n',
                                         '        self.resources = resources\n'
                                         '        self.snapshot_provider = snapshot_provider\n'
                                         '        self._prepared = None\n'),
                                        ('    def run(self, src, dst, *, confirmed, publishing=False, '
                                         'cancelled=lambda: False, game_owner=None, candidate=None):',
                                         '    def _fresh_scene(self, src, dst, registration_id):\n'
                                         '        """Use a live, server-side camera adapter, never browser/preview '
                                         'JSON."""\n'
                                         '        if not callable(self.snapshot_provider):\n'
                                         "            raise RuntimeError('Live occupancy provider not configured')\n"
                                         '        snapshot = deepcopy(self.snapshot_provider(src, dst))\n'
                                         "        if not isinstance(snapshot, dict) or snapshot.get('error') or "
                                         "snapshot.get('mapping_blocked'):\n"
                                         "            raise ValueError('Live board observation failed: "
                                         "'+str(snapshot))\n"
                                         "        stamp = float(snapshot['captured_monotonic'])\n"
                                         '        if not math.isfinite(stamp) or not 0 <= time.monotonic()-stamp <= '
                                         '5.0:\n'
                                         "            raise ValueError('Live board observation is stale; acquire a new "
                                         "frame')\n"
                                         "        if snapshot.get('registration_id') != registration_id:\n"
                                         "            raise ValueError('Live board registration changed')\n"
                                         "        if snapshot.get('source_status') != 'unique' or "
                                         "snapshot.get('source', {}).get('cell') != src:\n"
                                         "            raise ValueError('Source must contain exactly one observed "
                                         "piece')\n"
                                         "        if snapshot.get('destination', {}).get('cell') != dst:\n"
                                         "            raise ValueError('Observation destination mismatch')\n"
                                         "        if snapshot.get('unassigned') or "
                                         "snapshot.get('destination_detected_pieces'):\n"
                                         "            raise ValueError('Unassigned piece or occupied destination')\n"
                                         "        if not isinstance(snapshot.get('candidates'), list):\n"
                                         "            raise ValueError('Missing live occupancy list')\n"
                                         '        occupancy = {}\n'
                                         "        for item in snapshot['candidates']:\n"
                                         "            cell = item['cell']; piece = item['piece']\n"
                                         "            xyz = np.asarray(item['reference_xyz_mm'], dtype=float)\n"
                                         '            if (not isinstance(cell, str) or len(cell)!=2 or cell[0] not in '
                                         "'ABCDEFGHIJ' or cell[1] not in '012345678'\n"
                                         "                    or cell in occupancy or item.get('ambiguous') is not "
                                         'False or not isinstance(piece, str) or not piece\n'
                                         '                    or xyz.shape!=(3,) or not np.isfinite(xyz).all()):\n'
                                         "                raise ValueError('Invalid or ambiguous occupancy')\n"
                                         '            occupancy[cell] = (piece, xyz[:2].copy())\n'
                                         '        if src not in occupancy or dst in occupancy:\n'
                                         "            raise ValueError('Source/destination occupancy mismatch')\n"
                                         '        return snapshot, occupancy\n'
                                         '\n'
                                         '    def prepare(self, src, dst, *, confirmed, publishing=False):\n'
                                         '        """Plan arbitrary source/destination once, under the device '
                                         'ownership lock.\n'
                                         '\n'
                                         '        The candidate is server-local, single-use and never an execution '
                                         'permit.\n'
                                         "        Native planner's existing gripper-disconnected guard remains in "
                                         'force.\n'
                                         '        """\n'
                                         '        with self.work_lock, self.pp.grip.lock:\n'
                                         '            self._prepared = None\n'
                                         '            if self.resources is not None: '
                                         'self.resources.require_cycle_access()\n'
                                         '            if not confirmed or publishing:\n'
                                         "                raise RuntimeError('Supervised confirmation required; game "
                                         "publishing must be off')\n"
                                         '            reg, key = self.pp.context()\n'
                                         '            taught = self.pp.load()  # no historical-profile promotion\n'
                                         '            pick, place = self.pp.targets(reg, taught, src, dst)\n'
                                         '            require_tcp_height(pick); require_tcp_height(place)\n'
                                         '            if self.pp.grip.blocks_arm():\n'
                                         "                raise RuntimeError('Existing planning guard: disconnect "
                                         "verified empty gripper before native planning')\n"
                                         '            snapshot, occupancy = self._fresh_scene(src, dst, '
                                         "reg['registration_id'])\n"
                                         '            candidate, report = self.pp.plan_candidate(src, dst, True, '
                                         'snapshot)\n'
                                         '            if (not isinstance(candidate, RouteCandidate) or '
                                         'candidate.source!=src or candidate.destination!=dst\n'
                                         "                    or candidate.registration_id!=reg['registration_id'] or "
                                         'candidate.taught_digest!=digest(taught)\n'
                                         '                    or candidate.snapshot_digest!=digest(snapshot) or '
                                         'self.pp.context()[1]!=key\n'
                                         '                    or digest(self.pp.load())!=digest(taught) or '
                                         "report.get('stage')!='preview_ready'\n"
                                         "                    or report.get('dry_run') is not True\n"
                                         '                    or any(report.get(k) is not False for k in '
                                         "('motion_authorized','motion_command_attempted','gripper_actuated','real_collision_validated'))):\n"
                                         "                raise RuntimeError('Native candidate/context mismatch')\n"
                                         '            legs=candidate.native_legs()\n'
                                         '            if (tuple(l.name for l in legs)!=LEG_NAMES or tuple(l.kind for l '
                                         "in legs)!=('J','L','L','L','L','L','J')\n"
                                         '                    or not np.allclose(legs[1].pose,pick,atol=1e-8,rtol=0)\n'
                                         '                    or not np.allclose(legs[4].pose,place,atol=1e-8,rtol=0)\n'
                                         '                    or legs[-1].pose is not None or not '
                                         'np.allclose(legs[-1].q,home_q(self.pp.reg.root),atol=1e-8,rtol=0)):\n'
                                         "                raise ValueError('Candidate endpoint or leg sequence "
                                         "mismatch')\n"
                                         '            # Keep exact input and native candidate in RAM. No JSON reload '
                                         'path.\n'
                                         '            self._prepared = (candidate, snapshot, occupancy, '
                                         'deepcopy(key))\n'
                                         '            return '
                                         "{**report,'coordinator_stage':'native_candidate_prepared',\n"
                                         '                    '
                                         "'independent_reviewer_configured':callable(getattr(self.authority,'prepare_observed_candidate',None)),\n"
                                         "                    'motion_authorized':False}\n"
                                         '\n'
                                         '    def _consume_prepared(self, src, dst, reg, key, taught):\n'
                                         '        """Take once. Refresh occupancy; independent reviewer receives both '
                                         'observations."""\n'
                                         '        prepared,self._prepared=self._prepared,None\n'
                                         "        if prepared is None: raise RuntimeError('Prepare a new native route "
                                         "first')\n"
                                         '        candidate, snapshot, occupancy, old_key=prepared\n'
                                         '        if (candidate.source!=src or candidate.destination!=dst or '
                                         'old_key!=key\n'
                                         "                or candidate.registration_id!=reg['registration_id'] or "
                                         'candidate.taught_digest!=digest(taught)\n'
                                         '                or candidate.snapshot_digest!=digest(snapshot)):\n'
                                         "            raise ValueError('Prepared route no longer matches "
                                         "source/destination or calibration')\n"
                                         "        current, live=self._fresh_scene(src,dst,reg['registration_id'])\n"
                                         "        if set(live)!=set(occupancy): raise RuntimeError('Board occupancy "
                                         "changed; replan')\n"
                                         '        for cell,(piece,xy) in occupancy.items():\n'
                                         '            new_piece,new_xy=live[cell]\n'
                                         '            if new_piece!=piece or '
                                         'np.linalg.norm(new_xy-xy)>POSITION_TOLERANCE_MM+1e-9:\n'
                                         "                raise RuntimeError('Observed piece changed at '+cell+'; "
                                         "replan')\n"
                                         '        # The 1 mm test is observation consistency ONLY. It does not grant\n'
                                         "        # collision clearance or certify the camera's accuracy.\n"
                                         '        return candidate,(snapshot,current)\n'
                                         '\n'
                                         '    def run(self, src, dst, *, confirmed, publishing=False, '
                                         'cancelled=lambda: False, game_owner=None, candidate=None, '
                                         'use_prepared=False):'),
                                        ('                # Only a trusted in-process commissioned route provider; no '
                                         'preview JSON.\n'
                                         '                route, legs = '
                                         'SafetyService.prepare_route(self.authority,src,dst,reg,taught,pick,place,home,candidate)',
                                         '                # A prepared native candidate is consumed once; independent '
                                         'review still required.\n'
                                         '                observations=None\n'
                                         '                if use_prepared:\n'
                                         '                    if candidate is not None or game_owner is not None:\n'
                                         "                        raise ValueError('Prepared manual route cannot be "
                                         "combined with another route/game')\n"
                                         '                    '
                                         'candidate,observations=self._consume_prepared(src,dst,reg,key,taught)\n'
                                         "                    log['observed_snapshot_digest']=digest(observations[1])\n"
                                         '                route, legs = '
                                         'SafetyService.prepare_route(self.authority,src,dst,reg,taught,pick,place,home,candidate,observations=observations)')],
 'robot_controller/safety_service.py': [("        if authority is None or not callable(getattr(authority, 'prepare', "
                                         'None)):',
                                         '        if authority is None or not '
                                         'any(callable(getattr(authority,name,None)) for name in '
                                         "('prepare','prepare_observed_candidate')):"),
                                        ('def '
                                         'prepare_route(authority,src,dst,reg,taught,pick,place,home,candidate=None):',
                                         'def '
                                         'prepare_route(authority,src,dst,reg,taught,pick,place,home,candidate=None,*,observations=None):'),
                                        ('        if candidate is None:\n'
                                         '            route=authority.prepare(src,dst,reg,taught)',
                                         '        if candidate is None:\n'
                                         '            if observations is not None or not '
                                         "callable(getattr(authority,'prepare',None)):\n"
                                         "                raise RuntimeError('No independent route review for this "
                                         "execution path')\n"
                                         '            route=authority.prepare(src,dst,reg,taught)'),
                                        ("        review=getattr(authority,'prepare_candidate',None)\n"
                                         "        if not callable(review): raise RuntimeError('Independent authority "
                                         "cannot review native candidates')\n"
                                         '        route=review(candidate,reg,taught)',
                                         '        if observations is None:\n'
                                         "            review=getattr(authority,'prepare_candidate',None)\n"
                                         "            if not callable(review): raise RuntimeError('Independent "
                                         "authority cannot review native candidates')\n"
                                         '            route=review(candidate,reg,taught)\n'
                                         '        else:\n'
                                         '            initial,current=observations\n'
                                         '            if digest(initial)!=candidate.snapshot_digest or '
                                         "current.get('registration_id')!=candidate.registration_id:\n"
                                         "                raise ValueError('Route observation binding mismatch')\n"
                                         "            review=getattr(authority,'prepare_observed_candidate',None)\n"
                                         "            if not callable(review): raise RuntimeError('Independent "
                                         "physical reviewer for observed native route not configured')\n"
                                         '            route=review(candidate,reg,taught,initial,current)')],
 'robot_controller/supervised_game.py': [('        if self.cycle.authority is None:',
                                          "        if not callable(getattr(self.cycle.authority,'prepare',None)):")]}
REPORT='\n\n## T09 coordinator integration — E27 (partial candidate, 05/12/2026)\n- Base main `3d6b6cf3795b22194010a0c802ec4f4997331c1e` HF06; last accepted T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`. HF06 reported E4/E5 7/7 TCP samples/targets pass, +1 mm release, no motion; support geometry remains hypothetical.\n- C10 PickPlaceService now prepares arbitrary source/destination through existing strict planner and a live snapshot adapter, checks exact candidate/registration/taught/endpoint identity, retains candidate and observation in RAM, and consumes once for the manual execution path. A new observation (<=5 s at inference return) must match occupancy, piece identity and 1 mm XY consistency before review. This tolerance is not a collision exemption. Existing B02 gripper connection guard remains: prepare with verified empty gripper disconnected, reconnect before execution. No capture moves supported. Existing game API/legacy reviewer path remains; no automatic game integration in this delta.\n- C08 SafetyService sends exact native candidate, original and refreshed observations to a trusted in-process `prepare_observed_candidate(candidate,reg,taught,initial,current)` reviewer and still checks all route callbacks/endpoint/identity. The actual reviewer implementation and physical validation are NOT supplied; absence remains a blocking condition. No preview promotion, no default approval, no new physical authority. Existing state, device, cancellation, TCP, arrival, independent grasp/release/board and no-retry checks unchanged. C09 app captures monotonic timestamp; C11 adds read-only preparation action and removes arbitrary optional commissioned_authority.py dynamic loader (existing local file causes updater to stop rather than silently discard a provider). No new module/file required for coordinator logic; a real reviewer must still be composed in process, not a placeholder. Dashboard execution remains unavailable until actual reviewer is configured. T12/R01 remains blocked. No calibration, speed, target, TCP or Home changes.\n- E27: focused offline tests of new method logic and structural binding, no full runtime/Windows/robot verification. Matching complete Development Assets unavailable; HF06 supplement only. Excel STALE. No automatic commit/push. See history/T09_coordinator/test_result.log.\n'
def replace(text, old, new):
    if text.count(old)!=1: raise ValueError('Anchor not unique: '+old[:100])
    return text.replace(old,new,1)

def transform(path,s):
    if path in CHANGES:
        for a,b in CHANGES[path]: s=replace(s,a,b)
        return s
    if path=='PROJECT_STATE.md':
        s=re.sub(r'HEAD GitHub nền `[^`]+` \([^\n]*?\)', 'HEAD GitHub nền `'+BASE+'` (HF06 trên main)',s,count=1)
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
    if (ROOT/'robot_controller/commissioned_authority.py').exists(): raise ValueError('Existing local commissioned_authority.py; migrate trusted provider explicitly before update')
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
    print('UPDATE OK; T09 coordinator partial candidate. Independent physical reviewer remains required. No tests or device commands executed.')
    print('Rollback: update.bat --rollback')

if __name__=='__main__':
    try: main()
    except Exception as e: print('STOP:',e);sys.exit(1)

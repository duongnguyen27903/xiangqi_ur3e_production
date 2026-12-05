from pathlib import Path
import hashlib, json, os, shutil, subprocess, sys, tempfile

BASE='20b9d62524c9519d4af7b9fd384467cbb9e8746b'
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
BACKUP=ROOT/'.git'/'t07_09_hf03_backup'
BLOBS={'robot_controller/precision_model.py': 'f3b8f0d7d2fc4b53553d1158d51cc1e9fb6fb83d', 'robot_controller/pick_place.py': 'db396a031055cba643161131168d7b7c7f706ccf', 'robot_controller/route_plan.py': '26dbd1e30b4e328976510893e9cf3869cb7db588', 'robot_controller/safety_service.py': '5ef9e1991046754d1197acbd31be3e28faa19818', 'robot_controller/hardware_cycle.py': '773f6cecad062e061be048a9b903490356413c0e', 'ROADMAP.md': '19f42c292f254103a4647d2f98f586a1bc26542e', 'PROJECT_STATE.md': '0747f43765212a5bd6af4e2ad58635e275513735', 'ARCHITECTURE.md': '661bfaab780d7c813c7ea7385c7fbf42cc21d5a0', 'SYSTEM_DESCRIPTION.md': '9a92f0955cbb93804fb204c924581fbfe8a15ac3', 'CHANGELOG.md': '399d00b4d8f170f8dd85da5d1c3ceca037ea988d', 'docs/tracking/decisions.md': '638bf4a9e18a68dd46810cb96a1c6c03e17fd949', 'docs/tracking/issues.md': 'c66f0f1c062093ed34ab79525d4833de273330e4', 'docs/tracking/acceptance.md': '8c1be708b6e5ce1df1f1cf95cb39c7c3892b2046', 'docs/tracking/development_assets.md': 'ad4c88dc3a9ca5c2dd2d7c724d3587b09f3a6892', 'docs/tracking/journal.md': 'ae33e734f98fe62a5988f5c0deefcbe044622e61'}
READ_ONLY={'AGENTS.md': 'a4d8a94e54d959dab2ba54656764d143f3f41a68', 'robot_controller/nominal_kinematics.py': '3fb07d63f0e6312821401e6621b43731cb54b90d', 'robot_controller/proxy_geometry.py': '947d7d412452b38323e1d71ca27498ad628b7848', 'robot_controller/pose_math.py': '5527d58b14c0b4d77cd7060c0c30fe93ad318b95', 'robot_controller/piece_spec.py': 'f704ba913b45bd214185458f18dcecf5f65047bc', 'robot_controller/cycle_preview.py': '0766734a4b8fb0facd61ac570d367e05ad1b91d9', 'robot_controller/adaptive_motion.py': '0b1822bc242231244cb265d5c4979c66ba29ffb8', 'robot_controller/alternative_preview.py': '6b70481a3fb339a08ff84600cfb725ed11bed390', 'app.py': 'c82cb1ab72a39a37888791a042a72f03ca2459c4', 'robot_controller/supervised_game.py': 'e22e4a3f7e57148512fa4be4c6328bfb8b4b1986', 'vision/contact_reference.py': '8e434488dc3b8e75d0ada90f23ce9b6051d42fb7', 'config/board_test.yaml': '333bdcdc4baa1515f9bf0b346051199333bed8c0', 'config/project_datum.json': '8ddd025c73eacb3e48b396edd6b6ea35631dbe67'}
NEW={"docs/tracking/history/T07_09_HF03/test_result.log":"test_result.log"}
CHANGES={'robot_controller/precision_model.py': [("    def diagnose(self,qs,**kwargs):\n        gap,pair=min((self.check(q,**kwargs) for q in qs),key=lambda x:x[0])\n        return {'estimated_gap_mm':round(gap*1000,3),'closest_pair':pair,\n                'possible_overlap':gap<=0,'motion_authorized':False,'real_collision_validated':False}", "    def diagnose(self,qs,*,contact_endpoint=None,**kwargs):\n        # Diagnostics only: do not exempt contact samples, clip negative gaps,\n        # or treat sampled separation as continuous/safety-rated validation.\n        samples=[self.check(q,**kwargs) for q in qs]\n        if not samples or any(not math.isfinite(g) for g,_ in samples):\n            raise ValueError('Missing or invalid geometry samples')\n        i=min(range(len(samples)),key=lambda j:samples[j][0])\n        gap,pair=samples[i]\n        def row(j):\n            g,p=samples[j]\n            return {'sample_index':j,'estimated_gap_mm':round(g*1000,3),'closest_pair':p}\n        if contact_endpoint not in (None,'source_start','source_end','destination_start','destination_end'):\n            raise ValueError('Unknown contact endpoint')\n        endpoint=None if contact_endpoint is None else (0 if contact_endpoint.endswith('_start') else len(samples)-1)\n        other=[j for j in range(len(samples)) if j!=endpoint]\n        return {'estimated_gap_mm':round(gap*1000,3),'closest_pair':pair,\n                'possible_overlap':gap<=0,'motion_authorized':False,'real_collision_validated':False,\n                'sample_count':len(samples),'minimum_sample':row(i),\n                'contact_endpoint':contact_endpoint,\n                'contact_sample':None if endpoint is None else row(endpoint),\n                'other_sample_minimum':row(min(other,key=lambda j:samples[j][0])) if other else None,\n                'nonpositive_sample_indices':[j for j,(g,_) in enumerate(samples) if g<=0],\n                'contact_exemption_applied':False}")], 'robot_controller/route_plan.py': [('        return self.legs\n', '        return self.legs\n\n\n@dataclass(frozen=True)\nclass RouteCandidate:\n    """Immutable in-memory native planner candidate; NOT reviewed or authorized.\n\n    Tuple storage prevents mutation of native Leg arrays after handoff. No\n    JSON loader, no hardware dependency. Scene digest is identity, not freshness.\n    """\n    source: str\n    destination: str\n    registration_id: str\n    taught_digest: str\n    snapshot_digest: str\n    targets: tuple\n\n    @classmethod\n    def from_native(cls, legs, source, destination, registration_id, taught_digest, snapshot_digest):\n        native=RoutePlan.of(legs).execution_legs()\n        if tuple(l.name for l in native)!=LEG_NAMES or tuple(l.kind for l in native)!=(\'J\',\'L\',\'L\',\'L\',\'L\',\'L\',\'J\'):\n            raise ValueError(\'Candidate requires seven native pick/place legs\')\n        if not all(isinstance(x,str) and x for x in (source,destination,registration_id,taught_digest,snapshot_digest)) or source==destination:\n            raise ValueError(\'Invalid candidate binding\')\n        return cls(source,destination,registration_id,taught_digest,snapshot_digest,\n                   tuple((l.name,l.kind,None if l.pose is None else tuple(map(float,l.pose)),tuple(map(float,l.q))) for l in native))\n\n    def native_legs(self):\n        legs=tuple(Leg(n,k,None if p is None else np.array(p,float),np.array(q,float)) for n,k,p,q in self.targets)\n        return RoutePlan.of(legs).execution_legs()\n')], 'robot_controller/pick_place.py': [('from robot_controller.route_plan import Leg', 'from robot_controller.route_plan import Leg, RouteCandidate'), ('    def preview(self,src,dst,confirmed,snapshot=None,diameter_mm=PIECE_DIAMETER_MM,use_yolo_xy=False):\n        if not confirmed:', '    def preview(self,src,dst,confirmed,snapshot=None,diameter_mm=PIECE_DIAMETER_MM,use_yolo_xy=False):\n        return self._plan(src,dst,confirmed,snapshot,diameter_mm,use_yolo_xy,strict_candidate=False)\n\n    def plan_candidate(self,src,dst,confirmed,snapshot,diameter_mm=PIECE_DIAMETER_MM,use_yolo_xy=False):\n        """Return (RouteCandidate, preview log) for a trusted reviewer, not execution.\n\n        Uses the same planner and current strict profile; no historical profile,\n        saved preview JSON, or absent occupancy snapshot accepted. Caller must\n        obtain fresh scene evidence and arrange resource ownership. No new writes\n        to robot/gripper. Existing preview connection guard remains in force.\n        """\n        if snapshot is None: raise ValueError(\'Candidate requires current occupancy snapshot\')\n        return self._plan(src,dst,confirmed,snapshot,diameter_mm,use_yolo_xy,strict_candidate=True)\n\n    def _plan(self,src,dst,confirmed,snapshot,diameter_mm,use_yolo_xy,*,strict_candidate):\n        if not confirmed:'), ('        reg,key=self.context(); data=self.load_preview(context=(reg,key)); a,b=self.targets(reg,data,src,dst)', '        reg,key=self.context()\n        data=self.load() if strict_candidate else self.load_preview(context=(reg,key))\n        a,b=self.targets(reg,data,src,dst)'), ("                                r['precision_geometry']=gm.diagnose(r['sampled_q_rad'],target=src if name=='lower_pick' else None,allow_finger_contact=name=='lower_pick',held=held if carrying else None)", "                                contact_endpoint={'lower_pick':'source_end','lift_with_piece':'source_start',\n                                    'lower_place':'destination_end','lift_empty':'destination_start'}.get(name)\n                                r['precision_geometry']=gm.diagnose(r['sampled_q_rad'],target=src if name=='lower_pick' else None,allow_finger_contact=name=='lower_pick',held=held if carrying else None,contact_endpoint=contact_endpoint)"), ("                                    r['held_offset_hypothesis']=gm.diagnose(r['sampled_q_rad'],held=held,held_center_local=hypothesis)", "                                    r['held_offset_hypothesis']=gm.diagnose(r['sampled_q_rad'],held=held,held_center_local=hypothesis,contact_endpoint=contact_endpoint)"), ("                                    r['observed_release_opening_hypothesis']=observed.diagnose(r['sampled_q_rad'])", "                                    r['observed_release_opening_hypothesis']=observed.diagnose(r['sampled_q_rad'],contact_endpoint=contact_endpoint)"), ("                            atomic_json(self.directory/'last_preview.json',log);return log", "                            if strict_candidate:\n                                if self.context()[1]!=key or digest(self.load())!=digest(data):\n                                    raise RuntimeError('Candidate context changed during planning')\n                                candidate=RouteCandidate.from_native(pl.legs,src,dst,identity,digest(data),digest(snapshot))\n                                atomic_json(self.directory/'last_preview.json',log)\n                                return candidate,log\n                            atomic_json(self.directory/'last_preview.json',log);return log"), ("        log.update(stage='no_candidate',error='Không tìm thấy tuyến xem trước với pose gắp/đặt đã dạy; không có lệnh chuyển động.')\n        atomic_json(self.directory/'last_preview.json',log);return log", "        log.update(stage='no_candidate',error='Không tìm thấy tuyến xem trước với pose gắp/đặt đã dạy; không có lệnh chuyển động.')\n        atomic_json(self.directory/'last_preview.json',log)\n        if strict_candidate: raise ValueError(log['error'])\n        return log")], 'robot_controller/safety_service.py': [('from robot_controller.route_plan import LEG_NAMES, Leg, RoutePlan', 'from robot_controller.route_plan import LEG_NAMES, Leg, RoutePlan, RouteCandidate\nfrom calibration_identity import digest'), ('    @staticmethod\n    def device_check(info, device):', "    @staticmethod\n    def checked_callback(callback, *args):\n        # Existing callbacks may signal success by returning None (raise-on-fault).\n        # Explicit False or an unexpected result is never a successful review.\n        result=callback(*args)\n        if result is not None and result is not True:\n            raise RuntimeError('Reviewed route callback rejected or invalid result')\n        return result\n\n    @staticmethod\n    def prepare_route(authority,src,dst,reg,taught,pick,place,home,candidate=None):\n        if candidate is None:\n            route=authority.prepare(src,dst,reg,taught)\n            return route,SafetyService.execution_legs(route,pick,place,home)\n        if not isinstance(candidate,RouteCandidate):\n            raise ValueError('Expected in-memory native RouteCandidate, not preview JSON')\n        if (candidate.source!=src or candidate.destination!=dst or\n                candidate.registration_id!=reg['registration_id'] or candidate.taught_digest!=digest(taught) or\n                not candidate.snapshot_digest or taught.get('preview_compatibility') is not None):\n            raise ValueError('Candidate binding differs from current strict context')\n        expected=[l.data() for l in candidate.native_legs()]\n        review=getattr(authority,'prepare_candidate',None)\n        if not callable(review): raise RuntimeError('Independent authority cannot review native candidates')\n        route=review(candidate,reg,taught)\n        legs=SafetyService.execution_legs(route,pick,place,home)\n        if [l.data() for l in legs]!=expected:\n            raise ValueError('Reviewed route differs from native candidate; replan/review required')\n        return route,legs\n\n    @staticmethod\n    def device_check(info, device):")], 'robot_controller/hardware_cycle.py': [('def run(self, src, dst, *, confirmed, publishing=False, cancelled=lambda: False, game_owner=None):', 'def run(self, src, dst, *, confirmed, publishing=False, cancelled=lambda: False, game_owner=None, candidate=None):'), ('                route = self.authority.prepare(src, dst, reg, taught)\n                legs = SafetyService.execution_legs(route, pick, place, home)', "                route, legs = SafetyService.prepare_route(self.authority,src,dst,reg,taught,pick,place,home,candidate)\n                if candidate is not None:\n                    log['candidate_snapshot_digest']=candidate.snapshot_digest"), ('                    route.check_environment(phase)  # must raise on invalid scene/conditions', '                    SafetyService.checked_callback(route.check_environment,phase)'), ('pre_leg=lambda p, q, l: route.recheck(ctl, p, q, l),\n                                    post_leg=route.check_end)', 'pre_leg=lambda p, q, l: SafetyService.checked_callback(route.recheck,ctl,p,q,l),\n                                    post_leg=lambda p,q,l: SafetyService.checked_callback(route.check_end,p,q,l))')]}
REPORT='\n\n## HF03 — phase diagnostics and native candidate handoff (05/12/2026, partial candidate)\n- Base GitHub main `20b9d62524c9519d4af7b9fd384467cbb9e8746b` (HF02); last fully accepted T02 (`27206b46c60dab9e6e8c384290ec768c32951b1a`). HF02 user preview: 7 J/L, lift/place gaps -0.137/-0.187 mm vs -5.149/-5.205 mm before HF02. No commands. Nominal 5.75 mm vs taught P1–P4 differences -0.741/-0.746 mm at work endpoints remain unresolved.\n- C05/C08: `PrecisionModel.diagnose` logs minimum sample, contact endpoint sample, other-sample minimum and nonpositive indices; no sample exempted, no change to existing margin or planner geometry/pose. `PickPlace` passes phase endpoint to diagnostics. Existing UI audit still blocks low-Z and missing evidence; this is localization, not physical clearance validation.\n- C06/C08/C10: `RouteCandidate` in `route_plan.py` stores immutable native targets and source/destination/registration/taught/snapshot identities. `PickPlace.plan_candidate` shares native planner with preview, requires strict current profile and supplied scene, returns candidate+diagnostic log, rejects preview-only alternate paths. Snapshot identity is not freshness. `SafetyService.prepare_route` supports independent reviewer `prepare_candidate` and exact target comparison; legacy `prepare` remains. `PickPlaceService.run(candidate=...)` is an internal optional handoff, not wired into UI/game. Callback explicit rejection now blocks/stops. No bundled physical reviewer, no bypass of confirmed/publishing/gripper guard, no auto-retry/Home; no motion or calibration config changed.\n- Remaining: actual physical contact/scene/tool review, strict teaching, provider implementation and registered vision independence. T07–T09 partial candidate; T12/R01 remain blocked. No full runtime regression/Windows/robot test, no commit/push. Separate focused tests; full matching Development Assets unavailable (only supplements/older assets). Excel STALE. See history/T07_09_HF03/test_result.log.\n'

REPORT += '\n- Installer correction: the original HF03 manifest contained a truncated supervised_game.py SHA-1 (36 characters). Corrected to the exact 40-character GitHub blob; validation remains strict. No runtime source delta from HF03. Installer regression checks are offline only.\n'

def replace(text, old, new):
    if text.count(old)!=1: raise ValueError('Anchor not unique: '+old[:100])
    return text.replace(old,new,1)

def transform(path,s):
    if path in CHANGES:
        for a,b in CHANGES[path]: s=replace(s,a,b)
        return s
    if path=='PROJECT_STATE.md':
        s=replace(s,'HEAD GitHub nền `ba291735c61245dbf085c785028a13cd2ef2a6ee` (T07–T09 partial trên main)', 'HEAD GitHub nền `20b9d62524c9519d4af7b9fd384467cbb9e8746b` (HF02 trên main)')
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
    print('UPDATE OK; HF03 partial candidate. Independent hardware reviewer remains required. No tests or device commands executed.')
    print('Rollback: update.bat --rollback')

if __name__=='__main__':
    try: main()
    except Exception as e: print('STOP:',e);sys.exit(1)

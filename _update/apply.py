"""T10.05 partial refactor; no hardware I/O. Run from stopped project checkout."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import tempfile

BASE = 'b070107c0268b286a0adc612e2142ffe61b32dbc'
PINS = {
    'robot_controller/hardware_cycle.py': '98edebb89254aba350b226f26e6042ecf50e5529',
    'robot_controller/safety_service.py': '27a84460fcb09c109636cca7c23ced3739f4dccf',
    'AGENTS.md': 'd9c1ef1c7b28dd473ffd96e35442ccb8e1e2b747',
    'ROADMAP.md': '05aef5f5be6fbf02285b9f6a142093e2a40d88da',
    'PROJECT_STATE.md': '4fdffd425c3ef5d76fab74b2bce259efa4bcbf69',
    'ARCHITECTURE.md': 'dea75ab0452a38c28c2cb661c532d28e72efd369',
    'SYSTEM_DESCRIPTION.md': '392da72e48e8138048bdafde9ce8bfb242e85e56',
    'CHANGELOG.md': '48d0695fdaacb56b91a5c681ae0cc029e4252355',
    'docs/tracking/decisions.md': '48621d2efe1c83d37fe45c2be57fe2b034fb5e70',
    'docs/tracking/D10_motion_gate_policy.md': 'a6f1f86e66a666b0c0f8962ab30f83c18e640944',
    'docs/tracking/development_assets.md': 'de3d8b85e1139246f8dd16eb30b3902cd261fa43',
}
READ_PINS = {
    'robot_controller/route_plan.py': 'c51f7ea21b68c7d0d818d9b058e2af725cc0e8d5',
    'robot_controller/pick_place.py': '719f5bdfc8f623086811308d37047e25081bd6df',
    'robot_controller/motion_cycle.py': '85dbd2fa795cb6dc1a76da56d457da0d9e2152e1',
    'robot_controller/grasp_verification.py': 'ae6d4a33341a63b398b2369d089c44151b43dc1c',
    'robot_controller/precision_model.py': 'f51265be86a0123681bb90e02daed1bc3bdad2cd',
    'robot_controller/cycle_preflight.py': 'b83b0283458fc0ef1f1b118caa69698115e6eeb9',
    'robot_controller/live_grasp_evidence.py': '5428a8393daee8d43514f769658a1611a2783f91',
    'robot_controller/supervised_game.py': 'e142cbc2cb6501b28091a9ef9d7b078c4f2c28d8',
    'robot_controller/system_status.py': '25c618f4a43d862c3357bc18d0b8caec14e7cf47',
    'app.py': 'fc1f99f65295bfca9f53f4187a956a66c87adee7',
    'calibration_identity.py': 'c1304fc2271c60d492ac3a3317eb1c8da9e55d56',
    'robot_controller/pose_math.py': '5527d58b14c0b4d77cd7060c0c30fe93ad318b95',
}
HISTORY = 'docs/tracking/history/T10_05/README.md'
NOTE = '''## T10.05 — Local native route contract (partial candidate)
- Base main `b070107c0268b286a0adc612e2142ffe61b32dbc` (T10.04); last fully accepted ticket T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`. C08/C10, R01/B04, D10: move shared native candidate, strict context, snapshot identity, seven-leg and endpoint checks into SafetyService; preparation uses them directly, without a reviewer. The executor validates the same contract before a reviewer is called; reviewed result must still exactly match the candidate. No new intermediary module.
- Candidate preparation reports structural validation separately from physical verification. `admission_report()` explicitly distinguishes native route contract availability from missing physical collision/environment/retention/placement evidence. `run()` still reports blocked without device I/O; the executor retains all physical review callbacks and existing guard, stop and feedback behavior. No preview promotion, no fake review, no new execution permission. No changes to auto-connect, hardware parameters, calibration, UI/game or startup. T07/T09 partial; R01/T12 open. Excel STALE.
- Full matching Development Assets unavailable; existing T02/T03.02 archives are older. 24/24 focused offline tests pass (19 native contract and 5 updater tests) using GitHub blob-matched SafetyService/RoutePlan and extracted pure helpers, with synthetic data only. All three hardware_cycle edit anchors occur exactly once on pinned GitHub source. Full hardware_cycle source is pinned and compiled at apply, not imported here. Terminal clone failed DNS; no full runtime/Windows/real device validation. No commit/push. See separate T10_05 development supplement and history.'''


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError('Expected exactly one source anchor: ' + old[:100])
    return text.replace(old, new, 1)


OLD_BINDING = '''        if not isinstance(candidate,RouteCandidate):
            raise ValueError('Expected in-memory native RouteCandidate, not preview JSON')
        if (candidate.source!=src or candidate.destination!=dst or
                candidate.registration_id!=reg['registration_id'] or candidate.taught_digest!=digest(taught) or
                not candidate.snapshot_digest or taught.get('preview_compatibility') is not None):
            raise ValueError('Candidate binding differs from current strict context')
        expected=[l.data() for l in candidate.native_legs()]
        if observations is not None:
            initial,current=observations
            if digest(initial)!=candidate.snapshot_digest or current.get('registration_id')!=candidate.registration_id:
                raise ValueError('Route observation binding mismatch')'''
NEW_BINDING = '''        initial = observations[0] if observations is not None else None
        if observations is not None and not isinstance(initial,dict):
            raise ValueError('Route observation binding mismatch')
        expected = [l.data() for l in SafetyService.candidate_legs(
            candidate,src,dst,reg,taught,pick,place,home,snapshot=initial)]
        if observations is not None:
            _,current=observations
            if current.get('registration_id')!=candidate.registration_id:
                raise ValueError('Route observation binding mismatch')'''
CANDIDATE_METHOD = '''    @staticmethod
    def candidate_legs(candidate,src,dst,reg,taught,pick,place,home,*,snapshot=None):
        """Validate native data locally. NOT a physical review or motion permit."""
        if not isinstance(candidate,RouteCandidate):
            raise ValueError('Expected in-memory native RouteCandidate, not preview JSON')
        if (candidate.source!=src or candidate.destination!=dst or
                candidate.registration_id!=reg['registration_id'] or candidate.taught_digest!=digest(taught) or
                not candidate.snapshot_digest or taught.get('preview_compatibility') is not None):
            raise ValueError('Candidate binding differs from current strict context')
        if snapshot is not None and (not isinstance(snapshot,dict) or digest(snapshot)!=candidate.snapshot_digest or
                snapshot.get('registration_id')!=candidate.registration_id):
            raise ValueError('Route observation binding mismatch')
        return SafetyService.native_sequence(candidate.native_legs(),pick,place,home)

'''
OLD_SEQUENCE = '''        legs = RoutePlan.of(route.legs).execution_legs()
        if (tuple(x.name for x in legs) != LEG_NAMES or'''
NEW_SEQUENCE = '''        return SafetyService.native_sequence(route.legs,pick,place,home)

    @staticmethod
    def native_sequence(legs,pick,place,home):
        """Shared structural/endpoint validation; no device or review callbacks."""
        legs = RoutePlan.of(legs).execution_legs()
        if (tuple(x.name for x in legs) != LEG_NAMES or'''
OLD_PREPARE = '''            if (not isinstance(candidate, RouteCandidate) or candidate.source!=src or candidate.destination!=dst
                    or candidate.registration_id!=reg['registration_id'] or candidate.taught_digest!=digest(taught)
                    or candidate.snapshot_digest!=digest(snapshot) or self.pp.context()[1]!=key
                    or digest(self.pp.load())!=digest(taught) or report.get('stage')!='preview_ready'
                    or report.get('dry_run') is not True
                    or any(report.get(k) is not False for k in ('motion_authorized','motion_command_attempted','gripper_actuated','real_collision_validated'))):
                raise RuntimeError('Native candidate/context mismatch')
            legs=candidate.native_legs()
            if (tuple(l.name for l in legs)!=LEG_NAMES or tuple(l.kind for l in legs)!=('J','L','L','L','L','L','J')
                    or not np.allclose(legs[1].pose,pick,atol=1e-8,rtol=0)
                    or not np.allclose(legs[4].pose,place,atol=1e-8,rtol=0)
                    or legs[-1].pose is not None or not np.allclose(legs[-1].q,home_q(self.pp.reg.root),atol=1e-8,rtol=0)):
                raise ValueError('Candidate endpoint or leg sequence mismatch')'''
NEW_PREPARE = '''            if (self.pp.context()[1]!=key or digest(self.pp.load())!=digest(taught)
                    or report.get('stage')!='preview_ready' or report.get('dry_run') is not True
                    or any(report.get(k) is not False for k in ('motion_authorized','motion_command_attempted','gripper_actuated','real_collision_validated'))):
                raise RuntimeError('Native candidate/context mismatch')
            SafetyService.candidate_legs(candidate,src,dst,reg,taught,pick,place,
                                         home_q(self.pp.reg.root),snapshot=snapshot)'''


def transform(path, text):
    if path == 'robot_controller/safety_service.py':
        text = replace_once(text, OLD_BINDING, NEW_BINDING)
        text = replace_once(text, '    @staticmethod\n    def prepare_route(', CANDIDATE_METHOD + '    @staticmethod\n    def prepare_route(')
        return replace_once(text, OLD_SEQUENCE, NEW_SEQUENCE)
    if path == 'robot_controller/hardware_cycle.py':
        text = replace_once(text, OLD_PREPARE, NEW_PREPARE)
        text = replace_once(text, "                    'motion_authorized':False}\n\n    def _consume_prepared", "                    'native_contract_validated':True,\n                    'physical_review_validated':False,\n                    'motion_authorized':False}\n\n    def _consume_prepared")
        return replace_once(text, "'safety_flags': flags, 'calibration': profile, 'camera': camera,", "'route_verification': {'native_contract_available': True,\n                                            'physical_review_integrated': False,\n                                            'missing_evidence': ['physical_collision_environment',\n                                                                 'grasp_retention_and_placement']},\n                    'safety_flags': flags, 'calibration': profile, 'camera': camera,")
    return text.rstrip('\n') + '\n\n' + NOTE + '\n'


def git_blob(raw):
    return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()


def verify(raw, expected):
    if git_blob(raw) != expected and git_blob(raw.replace(b'\r\n', b'\n')) != expected:
        raise ValueError('Git blob differs: expected '+expected+', actual '+git_blob(raw))


def atomic(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix='.t1005-')
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(raw)
        os.replace(name, path)
    finally:
        if os.path.exists(name): os.unlink(name)


def preflight(root):
    head = subprocess.check_output(['git','rev-parse','HEAD'], cwd=root, text=True).strip()
    if head != BASE: raise ValueError('Wrong HEAD: '+head+'; expected '+BASE)
    # All runtime/doc targets and audited callers must match. Unrelated local
    # calibration files are left untouched; report any dirty tracked paths.
    dirty = subprocess.check_output(['git','status','--porcelain','--untracked-files=no'],cwd=root,text=True)
    if dirty: print('Tracked local changes (not overwritten unless exact pin matches):\n'+dirty)
    for rel, expected in {**PINS, **READ_PINS}.items():
        try: verify((root/rel).read_bytes(), expected)
        except Exception as e: raise ValueError(rel+': '+str(e)) from e
    if (root/HISTORY).exists(): raise ValueError('History path already exists: '+HISTORY)
    originals = {rel:(root/rel).read_bytes() for rel in PINS}
    changes = {}
    for rel, raw in originals.items():
        s = raw.decode('utf-8').replace('\r\n','\n')
        new = transform(rel,s)
        if rel.endswith('.py'): compile(new, rel, 'exec')
        if b'\r\n' in raw: new = new.replace('\n','\r\n')
        changes[rel] = new.encode('utf-8')
    changes[HISTORY] = ('# T10.05 partial candidate\n\n'+NOTE+'\n').encode()
    return originals,changes


def apply(root, backup):
    originals, changes = preflight(root)
    if backup.exists(): raise ValueError('Backup already exists; do not overwrite: '+str(backup))
    backup.mkdir(parents=True)
    for rel, raw in originals.items(): atomic(backup/'original'/rel,raw)
    manifest = {rel:{'before':git_blob(originals[rel]) if rel in originals else None,'after':git_blob(raw)} for rel,raw in changes.items()}
    atomic(backup/'manifest.json',json.dumps(manifest,indent=2).encode())
    written=[]
    try:
        for rel, raw in changes.items():
            atomic(root/rel,raw); written.append(rel)
    except BaseException:
        for rel in reversed(written):
            if rel in originals: atomic(root/rel,originals[rel])
            else: (root/rel).unlink()
        raise
    print('Applied partial candidate. Real cycle remains blocked. Backup:',backup)


def rollback(root, backup):
    m=json.loads((backup/'manifest.json').read_text())
    if set(m)!=set(PINS)|{HISTORY}: raise ValueError('Unexpected backup manifest paths')
    current={}
    originals={}
    for rel,v in m.items():
        current[rel]=(root/rel).read_bytes()
        if git_blob(current[rel])!=v['after']: raise ValueError('Changed since update: '+rel)
        if v['before'] is not None:
            originals[rel]=(backup/'original'/rel).read_bytes()
            if git_blob(originals[rel])!=v['before']: raise ValueError('Invalid backup: '+rel)
    done=[]
    try:
        for rel in m:
            if rel in originals: atomic(root/rel,originals[rel])
            else: (root/rel).unlink()
            done.append(rel)
    except BaseException:
        for rel in reversed(done): atomic(root/rel,current[rel])
        raise
    print('Rollback complete. Backup retained:',backup)


if __name__=='__main__':
    root=Path(__file__).resolve().parents[1]
    backup=root/'_update'/'backup_T10_05'
    try:
        args=sys.argv[1:]
        if args==['--check']:
            preflight(root); print('Preflight OK; no project file changed.')
        elif args==['--rollback']: rollback(root,backup)
        elif not args: apply(root,backup)
        else: raise ValueError('Use --check, --rollback, or no argument')
    except Exception as e:
        print('STOP:',e,file=sys.stderr);sys.exit(1)

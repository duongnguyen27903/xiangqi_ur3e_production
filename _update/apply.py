from pathlib import Path
import argparse, hashlib, json, os, subprocess, tempfile
BASE='d2d4367d392153e617560f9ae9318e3c65816b29'
BLOBS={
 'path_plan/phase_geometry.py':'011861556a8b1ab8534bc53a808e6f3cb2732f30',
 'pick_place/fixed_pick_place_cycle.py':'df426bfb0e9f5bf9908c3b7a8553cd76660b5a4b',
 'PROJECT_STATE.md':'cecc0f9ebe1f5088d2088a5cae888a547b1859a0',
 'ROADMAP.md':'72d10f53d6fd6fb5e1a014c698d8fabf84af5c9c',
 'ARCHITECTURE.md':'b19b98603f334c98953d25015142aaefa8ebdf7e',
 'SYSTEM_DESCRIPTION.md':'b43fb25b01c66aaba911344b9c6a95d90d360fa0',
 'docs/tracking/decisions.md':'4edd2d1054c0af344c0034a6992deca300df0dee',
 'CHANGELOG.md':'c53e1ca29b4f61689583660da0b5eed87af812bb',
}
READ_ONLY={
 'path_plan/precision_model.py':'3649ec6e442338088926071bcc93f9aa2d9059da',
 'path_plan/route_plan.py':'ff7c2566f65f6dfe7c0a9bb9f8c6e9eb4c8b4089',
 'board/piece_spec.py':'f704ba913b45bd214185458f18dcecf5f65047bc',
}
def one(s,a,b):
    if s.count(a)!=1: raise ValueError(f'Expected unique anchor, got {s.count(a)}: {a[:130]!r}')
    return s.replace(a,b,1)

def span(s,a,b,replacement):
    if s.count(a)!=1 or s.count(b)!=1: raise ValueError('Ambiguous section: '+a)
    start=s.index(a); end=s.index(b,start)
    return s[:start]+replacement+s[end:]


ADDITION='\n\ndef jaw_sweep_report(q, *, support_mm, pieces, piece_height, start_mm, end_mm, target=None):\n    """Conservative swept AABB for the existing *nominal linear-jaw* model.\n\n    The arm is stationary. The union of endpoint finger AABBs bounds the\n    full linear translation; no new jaw dimensions or tolerances are assumed.\n    Target contact is reported separately, never deleted from the evidence.\n    Not evidence of the real linkage, deflection, grasp, or safety clearance.\n    """\n    from path_plan.precision_model import box_gap, capsule_box_lower\n    a=PrecisionModel(float(support_mm)/1000,piece_height,pieces,start_mm)\n    b=PrecisionModel(float(support_mm)/1000,piece_height,pieces,end_mm)\n    first=dict(a.tool_boxes(q)); last=dict(b.tool_boxes(q))\n    gaps=[]\n    def add(gap,pair,intended=False):\n        if not math.isfinite(gap): raise ValueError(\'Nonfinite jaw sweep gap\')\n        gaps.append({\'pair\':pair,\'gap_mm\':float(gap)*1000,\'target_contact_candidate\':intended})\n    caps=a.arm.capsules(q)[:-1]\n    for name in (\'finger_left\',\'finger_right\'):\n        lo=np.minimum(first[name][0],last[name][0]); hi=np.maximum(first[name][1],last[name][1]); swept=(lo,hi)\n        add(lo[2]-a.floor,name+\'/table\')\n        for link,p0,p1,r in caps[:5]:\n            add(capsule_box_lower(p0,p1,r,swept),link+\'/\'+name)\n        for p in pieces:\n            x,y=p.xy; r=p.radius\n            obstacle=(np.array([x-r,y-r,a.floor]),np.array([x+r,y+r,a.floor+p.height]))\n            add(box_gap(swept,obstacle),name+\'/piece_\'+p.cell,p.cell==target)\n    other=[v for v in gaps if not v[\'target_contact_candidate\']]\n    target_rows=[v for v in gaps if v[\'target_contact_candidate\']]\n    return {\'model\':\'nominal_linear_jaw_endpoint_union_aabb\',\n            \'start_mm\':float(start_mm),\'end_mm\':float(end_mm),\'support_mm\':float(support_mm),\n            \'minimum\':min(gaps,key=lambda v:v[\'gap_mm\']),\n            \'non_target_minimum\':min(other,key=lambda v:v[\'gap_mm\']),\n            \'possible_non_target_overlap\':any(v[\'gap_mm\']<=0 for v in other),\n            \'target_contacts\':target_rows,\'pair_gaps\':gaps,\n            \'jaw_sweep_validated\':False,\'motion_authorized\':False,\'real_collision_validated\':False}\n\n\ndef diagnose_route(plan, rows, params, *, initial_opening_mm=None):\n    """One route, seven motion phases and stationary jaw sweeps, no device I/O.\n\n    All results belong to the exact supplied native route. The support planes\n    and the gripper envelope retain their existing diagnostic-only semantics.\n    """\n    from board.piece_spec import PIECE_DIAMETER_MM, PIECE_HEIGHT_MM\n    from path_plan.route_plan import LEG_NAMES\n    src,dst=plan[\'source\'],plan[\'destination\']\n    pieces=[Piece(cell,tuple(float(v)/1000 for v in item[1]),PIECE_DIAMETER_MM/2000,PIECE_HEIGHT_MM/1000)\n            for cell,item in rows.items()]\n    held=next(p for p in pieces if p.cell==src)\n    legs={leg[\'name\']:leg for leg in plan[\'legs\']}\n    if tuple(leg[\'name\'] for leg in plan[\'legs\'])!=LEG_NAMES:\n        raise ValueError(\'Expected complete ordered native route\')\n    pick=legs[\'lower_pick\'][\'target_m_rad\']; place=legs[\'lower_place\'][\'target_m_rad\']\n    phases={leg[\'name\']:diagnose_phase(leg,work_z_mm=plan[\'work_z_mm\'],pieces=pieces,held=held,\n            pick=pick,place=place,src=src,dst=dst,open_mm=params[\'open_mm\'],\n            observed_grasp_mm=params[\'hold_mm\'],observed_release_mm=params[\'release_mm\'],\n            grasp_q=legs[\'lower_pick\'][\'target_q_rad\']) for leg in plan[\'legs\']}\n    # Destination placement is the existing model\'s nominal target, not a new measurement.\n    placed=[p for p in pieces if p.cell!=src]+[Piece(dst,tuple(place[:2]),held.radius,held.height)]\n    def sweep(q, obstacles, start, end, target=None):\n        return {\'working_plane_comparison\':jaw_sweep_report(q,support_mm=plan[\'work_z_mm\'],pieces=obstacles,piece_height=held.height,start_mm=start,end_mm=end,target=target),\n                \'lower_plane_hypothesis\':jaw_sweep_report(q,support_mm=MIN_TCP_Z_MM,pieces=obstacles,piece_height=held.height,start_mm=start,end_mm=end,target=target)}\n    jaws={\'open_empty\': {\'state\':\'initial_opening_not_observed\'} if initial_opening_mm is None else\n                sweep(legs[\'approach_source\'][\'start_q_rad\'],pieces,initial_opening_mm,params[\'open_mm\']),\n          # Include the entire commanded range, not just the expected contact width.\n          \'close_pick\':sweep(legs[\'lower_pick\'][\'target_q_rad\'],pieces,params[\'open_mm\'],params[\'close_mm\'],src),\n          \'open_place\':sweep(legs[\'lower_place\'][\'target_q_rad\'],placed,params[\'hold_mm\'],params[\'open_mm\'],dst)}\n    return {\'schema\':\'single-native-route-geometry-v1\',\'phases\':phases,\'jaw_sweeps\':jaws,\n            \'motion_authorized\':False,\'real_collision_validated\':False}\n'

def phase(s):
    if 'def diagnose_route(' in s or 'def jaw_sweep_report(' in s: raise ValueError('Route geometry already exists')
    return s.rstrip()+ADDITION+'\n'

def cycle(s):
    s=span(s,'    def _geometry_diagnostics(self, plan, rows, params):','    def prepare(','    def _geometry_diagnostics(self, plan, rows, params, *, initial_opening_mm=None):\n        """All estimated geometry belongs to the same native route."""\n        from path_plan.phase_geometry import diagnose_route\n        return diagnose_route(plan,rows,params,initial_opening_mm=initial_opening_mm)\n\n')
    return one(s,"context['geometry_diagnostics']=self._geometry_diagnostics(plan,rows,params)","context['geometry_diagnostics']=self._geometry_diagnostics(plan,rows,params,initial_opening_mm=info['status']['position_mm'])")

TRANS={'path_plan/phase_geometry.py':phase,'pick_place/fixed_pick_place_cycle.py':cycle}
NOTE='\n\n## Stage 4A — Single-route geometry diagnostics (candidate; hardware still unavailable)\n- Base main `d2d4367d392153e617560f9ae9318e3c65816b29`; last whole-ticket accepted T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`. R01/T12 remain open. No new runtime module, approval flag, route or device command. `path_plan/phase_geometry.py` owns whole-route diagnostics for the same seven native legs and jaw opening/closing at their endpoint joint poses. Nominal linear jaw sweep uses union of endpoint finger AABBs, evaluates table, existing arm subset and standing pieces, preserves intended target contact separately and reports all gaps. Both existing hypothetical support planes retained; no gap is fabricated or interpreted as safety certification. Initial jaw sweep is not evaluated in preview without observed opening; execute supplies existing gripper readback if reached.\n- Cycle delegates diagnostics to PathPlan; existing physical-assessment interlock and driver feedback unchanged because actual support geometry, gripper envelope/linkage and full swept clearance have not been established in the canonical source. This is a partial migration, not a replacement of the physical safety check; hardware game remains blocked. Geometry report now nests `phases` and `jaw_sweeps`. No camera, game protocol, motion, calibration or physical parameter change.\n- 11/11 focused offline tests passed on synthetic geometry fixtures and transformation syntax checks; full source clone unavailable (terminal DNS). Exact Git blobs and transformed Python syntax checked by updater before writes. No Windows/robot testing, no auto commit/push, no acceptance; Excel tracker STALE.\n'
def blob(b): return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def git(root,*args): return subprocess.check_output(['git','-C',str(root),*args])
def atomic(path,b):
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.stage4a-')
    try:
        with os.fdopen(fd,'wb') as f: f.write(b)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
def check_worktree(root):
    # Root ZIP intentionally replaces only these two tracked staging files.
    if git(root,'diff','--cached','--name-only','-z'):
        raise ValueError('Staged changes present; stop and review before updating.')
    if git(root,'ls-files','-u','-z'):
        raise ValueError('Unmerged files present; stop and review before updating.')
    entries=git(root,'diff','--no-renames','--name-status','-z').split(b'\0')
    if entries[-1] != b'':
        raise ValueError('Unexpected Git status format.')
    entries=entries[:-1]
    if len(entries)%2:
        raise ValueError('Unexpected Git status format.')
    allowed={b'update.bat', b'_update/apply.py'}
    for status,path in zip(entries[::2],entries[1::2]):
        if status!=b'M' or path not in allowed:
            raise ValueError('Tracked change outside updater: '+os.fsdecode(path))

def prepare(root):
    if git(root,'rev-parse','HEAD').decode().strip()!=BASE: raise ValueError('Wrong HEAD: expected '+BASE)
    check_worktree(root)
    before={}; after={}
    for path,sha in READ_ONLY.items():
        raw=(root/path).read_bytes()
        if blob(raw)!=sha and blob(raw.replace(b'\r\n',b'\n'))!=sha: raise ValueError('Dependency blob mismatch: '+path)
    for path,sha in BLOBS.items():
        p=root/path; raw=p.read_bytes(); norm=raw.replace(b'\r\n',b'\n')
        if blob(norm)!=sha and blob(raw)!=sha: raise ValueError('Blob mismatch: '+path)
        text=norm.decode('utf-8'); result=TRANS[path](text) if path in TRANS else text.rstrip()+NOTE
        out=result.encode(); before[path]=raw; after[path]=out.replace(b'\n',b'\r\n') if b'\r\n' in raw else out
    with tempfile.TemporaryDirectory() as d:
        for path,data in after.items():
            if path.endswith('.py'): compile(data,path,'exec')
            elif path.endswith('.js'):
                p=Path(d)/Path(path).name;p.write_bytes(data);subprocess.run(['node','--check',str(p)],check=True)
    return before,after

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path.cwd());p.add_argument('--check',action='store_true');p.add_argument('--apply',action='store_true');p.add_argument('--rollback',action='store_true');a=p.parse_args();root=a.root.resolve();backup=root.parent/(root.name+'__stage4a_backup_d2d4367')
    if sum([a.check,a.apply,a.rollback])!=1: p.error('Choose exactly one of --check --apply --rollback')
    if a.rollback:
        manifest=json.loads((backup/'manifest.json').read_text()); originals={}
        for path,rec in manifest.items():
            if hashlib.sha256((root/path).read_bytes()).hexdigest()!=rec['after']: raise ValueError('Rollback refuses changed file: '+path)
            raw=(backup/path).read_bytes()
            if hashlib.sha256(raw).hexdigest()!=rec['before']: raise ValueError('Backup mismatch: '+path)
            originals[path]=raw
        for path,raw in originals.items(): atomic(root/path,raw)
        print('Rollback complete; backup retained.');return
    before,after=prepare(root)
    print('Pinned HEAD/blob + transformations + Python/Node syntax: PASS')
    if a.check: return
    if backup.exists(): raise ValueError('Backup already exists: '+str(backup))
    backup.mkdir();manifest={}
    for path,raw in before.items():
        b=backup/path;b.parent.mkdir(parents=True,exist_ok=True);b.write_bytes(raw)
        manifest[path]={'before':hashlib.sha256(raw).hexdigest(),'after':hashlib.sha256(after[path]).hexdigest()}
    (backup/'manifest.json').write_text(json.dumps(manifest,indent=2))
    written=[]
    try:
        for path,raw in after.items(): atomic(root/path,raw);written.append(path)
    except BaseException:
        for path in reversed(written): atomic(root/path,before[path])
        raise
    print('Applied candidate; no commit or push. Backup:',backup)
if __name__=='__main__':
    try: main()
    except Exception as exc:
        print('BLOCKED:', exc)
        raise SystemExit(1)

from pathlib import Path
import argparse, hashlib, json, os, subprocess, tempfile
BASE='f0703a7772ad970351796a11c19c6af5360a6dd3'
BLOBS={
 'pick_place/fixed_pick_place_cycle.py':'e140002d692ff0cb2af2c61ef937dd5fde2fd072',
 'PROJECT_STATE.md':'6215fa7273c9615a44927e670af53644176c0919',
 'ROADMAP.md':'a65128e0687465d220866f5b162b7bd5549b5c35',
 'ARCHITECTURE.md':'b07e2d3be339ff85b65a67329ca31b3879f3cb25',
 'SYSTEM_DESCRIPTION.md':'af06099088dd71431673fcb25c6bf9377fbde527',
 'docs/tracking/decisions.md':'a6b7f953cff605c92987b67787b8eb33f64142cf',
 'CHANGELOG.md':'4dcecbe37c02e2dc3e2fe28cd75e90c5e921eaa6',
}
READ_ONLY={
 'system/runtime.py':'bd1c0c4b75839d30b1cbce4333dc121fa4b49c20',
 'path_plan/phase_geometry.py':'52ca41c735558ee6166c452e681dd0a6803e0c87',
 'ui/workbench.py':'92fb009739be6e02a9db6b995c33a53893b4491e',
}
def one(s,a,b):
    if s.count(a)!=1: raise ValueError(f'Expected unique anchor, got {s.count(a)}: {a[:130]!r}')
    return s.replace(a,b,1)

def span(s,a,b,replacement):
    if s.count(a)!=1 or s.count(b)!=1: raise ValueError('Ambiguous section: '+a)
    start=s.index(a); end=s.index(b,start)
    return s[:start]+replacement+s[end:]


def clean_cycle(s):
    s=span(s,'    def _geometry_diagnostics(', '    def prepare(', '')
    s=one(s,'            geometry=self._geometry_diagnostics(plan,rows,params)\n','')
    s=one(s,"'grip_parameters':params,'geometry':geometry,", "'grip_parameters':params,")
    s=one(s,"                context['geometry_diagnostics']=self._geometry_diagnostics(plan,rows,params,initial_opening_mm=info['status']['position_mm'])\n",'')
    s=one(s,"                log['geometry_diagnostics']=context['geometry_diagnostics']\n",'')
    s=one(s,"context={'route':plan,'scene':rows,'gripper':baseline,'grip_parameters':params}",
        "context={'route':plan,'scene':rows,'gripper':baseline,'grip_parameters':params,\n                         'initial_opening_mm':float(info['status']['position_mm'])}")
    s=s.replace('physical_assessor','route_assessment')
    s=one(s,'Chưa có bộ xác minh vật lý tuyến mang quân và quét ngón kẹp.', 'Chưa tích hợp bộ đánh giá tuyến của người dùng.')
    s=one(s,'Full data/native/estimated-geometry preparation;', 'Data and native-route preparation;')
    s=one(s,'An independent physical assessor must be integrated for real actuation; a\nnative path or a UI click is not evidence of loaded clearance or retention.',
       'The caller supplies the route assessment implementation. A native route\nor a UI click alone is not evidence of loaded clearance or retention.')
    s=one(s,'# Existing T10.19 assessor contract. Diagnostic data never substitutes for it.', '# External assessment of this exact route; no legacy phase/jaw model is invoked.')
    if any(x in s for x in ('physical_assessor','_geometry_diagnostics','geometry_diagnostics','diagnose_phase','diagnose_route','jaw_sweep_report')):
        raise ValueError('Legacy geometry reference remains in cycle')
    return s

NOTE="""

## Stage 4B — Detach legacy route geometry from active cycle (candidate)
- Base main `f0703a7772ad970351796a11c19c6af5360a6dd3`; last whole-ticket accepted T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`. R01/T12 open. Remove cycle's built-in phase/jaw diagnostic method and calls in prepare/execute. Preserve standalone research geometry files for other consumers. Replace legacy assessor name with explicit caller-provided `route_assessment` integration seam, retaining the existing route-bound result and environment/feedback contract; no default provider and no synthesized approval. Context contains exact native route, scene, gripper settings and initial opening. Preview reports route/scene, no built-in phase diagnostics. Game bridge, sequence, native planner, real dynamic checks, RTDE and SUSGRIP drivers unchanged. Until the user's replacement is integrated, both game and manual physical execution remain unavailable. No new flags, no automatic hardware commands, no additional route.
- Updater accepts exact pinned Git tree; only overwritten updater files may differ. Local backup/rollback. 8/8 focused offline fixture tests passed (transformation, missing/noncallable provider, preserved review contract, pinned Git worktree checks); all 11 source edit anchors matched GitHub. Terminal GitHub DNS unavailable; no full runtime/Windows/hardware acceptance. No commit/push; Excel tracker STALE.
"""
def blob(b): return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def git(root,*args): return subprocess.check_output(['git','-C',str(root),*args])
def atomic(path,b):
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.stage4b-')
    try:
        with os.fdopen(fd,'wb') as f: f.write(b)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def prepare(root):
    if git(root,'rev-parse','HEAD').decode().strip()!=BASE: raise ValueError('Wrong HEAD: expected '+BASE)
    if git(root,'diff','--cached','--name-only','-z') or git(root,'ls-files','-u','-z'):
        raise ValueError('Staged or unmerged changes present.')
    entries=git(root,'diff','--no-renames','--name-status','-z').split(b'\0')
    if entries[-1]!=b'' or len(entries[:-1])%2: raise ValueError('Unexpected Git status')
    allowed={b'update.bat',b'_update/apply.py'}
    for status,path in zip(entries[:-1:2],entries[1:-1:2]):
        if status!=b'M' or path not in allowed: raise ValueError('Tracked change outside updater: '+os.fsdecode(path))
    before={};after={}
    for path,sha in {**READ_ONLY,**BLOBS}.items():
        raw=(root/path).read_bytes(); norm=raw.replace(b'\r\n',b'\n')
        if blob(norm)!=sha and blob(raw)!=sha: raise ValueError('Blob mismatch: '+path)
        if path in READ_ONLY: continue
        current=norm.decode('utf-8')
        result=clean_cycle(current) if path=='pick_place/fixed_pick_place_cycle.py' else current.rstrip()+NOTE
        out=result.encode();before[path]=raw;after[path]=out.replace(b'\n',b'\r\n') if b'\r\n' in raw else out
    for path,data in after.items():
        if path.endswith('.py'): compile(data,path,'exec')
    return before,after

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path.cwd());p.add_argument('--check',action='store_true');p.add_argument('--apply',action='store_true');p.add_argument('--rollback',action='store_true');a=p.parse_args();root=a.root.resolve();backup=root.parent/(root.name+'__stage4b_backup_f0703a7')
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
    print('Pinned HEAD/blob + Python syntax: PASS')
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

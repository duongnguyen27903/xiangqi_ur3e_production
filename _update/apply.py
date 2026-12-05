from pathlib import Path
import hashlib, json, os, shutil, subprocess, sys, tempfile

BASE='ba291735c61245dbf085c785028a13cd2ef2a6ee'
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
BACKUP=ROOT/'.git'/'t07_09_hf02_backup'
BLOBS={'robot_controller/precision_model.py': '2f7ab5f06611e909f9814647559f144f26ffa1e1', 'robot_controller/pick_place.py': 'ce52e4d7076a781bded72e005e0640978925e93a', 'ROADMAP.md': '5256f4ebfea0487e5a917cbd4f247af7dbe6f14f', 'PROJECT_STATE.md': '150fb571a8dc3eee80b13824fad9f137f377acdd', 'ARCHITECTURE.md': '375ed9f8a1ba9d1bfbddb654ec00ac23a88a56c7', 'SYSTEM_DESCRIPTION.md': '063e8cf002a5352999cc9ea4f9ae8d6f20c65dde', 'CHANGELOG.md': '068957748d47e2942fb8657300ace24a8d36117a', 'docs/tracking/decisions.md': '36289ff1bafb8a88e7147488764af9a8e1f79f1d', 'docs/tracking/issues.md': '7b02a208350f08bc1e4bfa530459f1af26340aa6', 'docs/tracking/acceptance.md': 'ef8ca636cb610ae70227f7459354471db45aa20d', 'docs/tracking/development_assets.md': '616f7e3798a61f399b141f7b42210761ce4baf68', 'docs/tracking/journal.md': '048085c9838357c0a7dcac4a3a60ca9cf1c68b8b'}
READ_ONLY={'AGENTS.md': 'a4d8a94e54d959dab2ba54656764d143f3f41a68', 'robot_controller/nominal_kinematics.py': '3fb07d63f0e6312821401e6621b43731cb54b90d', 'robot_controller/proxy_geometry.py': '947d7d412452b38323e1d71ca27498ad628b7848', 'robot_controller/piece_spec.py': 'f704ba913b45bd214185458f18dcecf5f65047bc', 'robot_controller/precision_preview.py': '5e6aa3eb1657db9f991aabbc17b294485c414cf0', 'robot_controller/cycle_preview.py': '0766734a4b8fb0facd61ac570d367e05ad1b91d9', 'robot_controller/safety_service.py': '5ef9e1991046754d1197acbd31be3e28faa19818', 'robot_controller/hardware_cycle.py': '773f6cecad062e061be048a9b903490356413c0e', 'robot_controller/route_plan.py': '26dbd1e30b4e328976510893e9cf3869cb7db588', 'vision/contact_reference.py': '8e434488dc3b8e75d0ada90f23ce9b6051d42fb7', 'config/board_test.yaml': '333bdcdc4baa1515f9bf0b346051199333bed8c0', 'config/project_datum.json': '8ddd025c73eacb3e48b396edd6b6ea35631dbe67'}
NEW={"docs/tracking/history/T07_09_HF02/test_result.log":"test_result.log"}
CHANGES={'robot_controller/precision_model.py': [("           'validated':False}", "           'held_piece_model':'circular cylinder; nominal bottom at TCP; tool-local center -height/2',\n           'held_transform_basis':'operator-declared geometry; not a measured grasp transform',\n           'validated':False}"), ('def box_gap(a,b):', 'def nominal_held_center(height):\n    """Tool-local center of upright cylinder, TCP at bottom, tool +Z down.\n\n    Operator-declared geometry, not a measured grasp transform.\n    Translation in metres. No execution permission.\n    """\n    h=float(height)\n    if not math.isfinite(h) or not 0<h<=.1:\n        raise ValueError(\'Invalid held piece height\')\n    return np.array([0.,0.,-h/2])\n\n\ndef cylinder_bounds(T, center, radius, height):\n    """Exact axis-aligned envelope of a rigid circular cylinder along local Z.\n\n    Pairwise AABB gaps remain conservative diagnostics, not exact collision tests.\n    """\n    T=np.asarray(T,float); center=np.asarray(center,float)\n    r,h=float(radius),float(height)\n    if (T.shape!=(4,4) or center.shape!=(3,) or not np.isfinite(T).all()\n            or not np.isfinite(center).all() or not math.isfinite(r)\n            or not math.isfinite(h) or r<=0 or h<=0):\n        raise ValueError(\'Invalid cylinder geometry\')\n    R=T[:3,:3]\n    if not np.allclose(R.T@R,np.eye(3),atol=1e-8,rtol=0) or not np.isclose(np.linalg.det(R),1.,atol=1e-8,rtol=0):\n        raise ValueError(\'Cylinder transform must be a proper rotation\')\n    c=R@center+T[:3,3]\n    half=r*np.hypot(R[:,0],R[:,1])+h/2*np.abs(R[:,2])\n    return c-half,c+half\n\n\ndef box_gap(a,b):'), ("            T=frames(q)[-1]; size=[2*held.radius,2*held.radius,held.height]\n            # Approximate piece centre at TCP; actual held offset still unknown.\n            carried=box_bounds(T,[0,0,0] if held_center_local is None else held_center_local,size);gaps.append((float(carried[0][2]-self.floor),'held/table'))", "            T=frames(q)[-1]\n            center=nominal_held_center(held.height) if held_center_local is None else held_center_local\n            carried=cylinder_bounds(T,center,held.radius,held.height)\n            gaps.append((float(carried[0][2]-self.floor),'held/table'))")], 'robot_controller/pick_place.py': [('scene_from_snapshot, Piece, supported_piece_center_hypothesis', 'scene_from_snapshot, Piece, supported_piece_center_hypothesis, nominal_held_center'), ("        if 'preview_compatibility' in data:\n            log['preview_compatibility'] = data['preview_compatibility']", "        # Report both references; do not silently replace the measured plane,\n        # rewrite the taught poses, or grant contact permission.\n        measured=reg.get('measured_contact_reference')\n        comparison={}\n        for role,p in (('pick',a),('place',b)):\n            z_mm=float(p[2]*1000)\n            measured_z=None if measured is None else contact_z_mm(measured,p[:2]*1000)\n            comparison[role]={'target_tcp_z_mm':z_mm,'nominal_plane_z_mm':float(board['contact_z_mm']),\n                              'delta_nominal_mm':z_mm-float(board['contact_z_mm']),\n                              'measured_plane_z_mm':measured_z,\n                              'delta_measured_mm':None if measured_z is None else z_mm-measured_z}\n        log['contact_plane_comparison']={'endpoints':comparison,'physical_surface_validated':False,\n                                         'motion_authorized':False}\n        if 'preview_compatibility' in data:\n            log['preview_compatibility'] = data['preview_compatibility']"), ("                            log['held_center_hypothesis']={'center_tcp_mm':(hypothesis*1000).tolist(),'basis':'Nominal support plane, assumed upright piece and source XY; not measured','validated':False}", "                            log['held_geometry_nominal']={'shape':'cylinder','radius_mm':held.radius*1000,\n                                'height_mm':held.height*1000,'center_tcp_mm':(nominal_held_center(held.height)*1000).tolist(),\n                                'basis':'Operator-declared TCP at bottom of upright piece; not measured grasp transform',\n                                'validated':False,'motion_authorized':False}\n                            log['held_center_hypothesis']={'center_tcp_mm':(hypothesis*1000).tolist(),'basis':'Nominal support plane, assumed upright piece and source XY; not measured','validated':False}"), ("                                r['geometry_note']='Diagnostic only; jaw sweep, intentional contact, exact held offset and accessories not validated.'", "                                r['geometry_phase']={'carrying':carrying,'released':released,\n                                    'low_z_transition':name in ('lower_pick','lift_with_piece','lower_place','lift_empty'),\n                                    'contact_endpoint':{'lower_pick':'source_end','lift_with_piece':'source_start',\n                                        'lower_place':'destination_end','lift_empty':'destination_start'}.get(name),\n                                    'legacy_proxy_plane_scope':'transit screening; low-Z values diagnostic only',\n                                    'contact_exemption_applied':False}\n                                r['geometry_note']='Diagnostic cylinder and existing capsule/box envelopes; jaw sweep, intended contact, grasp transform and accessories not validated.'")]}
REPORT='\n\n## T07–T09 HF02 — held cylinder geometry (05/12/2026, candidate)\n- Base: GitHub main `ba291735c61245dbf085c785028a13cd2ef2a6ee`; last fully accepted T02. User log E22: E4→E5→Home preview_ready, 7 J/L legs, diameter 36 mm; no motion/gripper commands. This confirms preview only, not full T07–T09.\n- Operator declared 175 mm flange-to-fingertip TCP, upright cylinder diameter 36 mm, height 10 mm, nominal piece center at local [0,0,-5] mm (tool +Z down). `precision_model.py` replaces the incorrect default center at TCP with -height/2 and uses the exact enclosing AABB of a rotated cylinder. Pair distances remain conservative AABB diagnostics. Existing arm/tool capsule proxy and detailed jaw/body box estimates remain; no claim of validated geometry. `pick_place.py` records nominal geometry, alternative support-plane hypothesis, phase metadata, and the difference between taught Z and measured P1–P4 plane at source/destination. No automatic contact allowance, no margin reduction, no clipping negative gaps, no alteration of planner search or execution guards.\n- E22: legacy proxy plane at 15.75 mm explains roughly -10 mm on four low-Z legs. Old centered held model reported -5.149/-5.205 mm; alternate hypothesis -0.167/-0.223 mm. Model discrepancy is not proof of safe physical clearance. P1–P4 and declared 5.75 mm disagree; strict profile remains historical; no occupancy snapshot in E22.\n- Physical motion remains blocked by missing independent reviewed route provider, unvalidated geometry/scene and strict profile. No actual motion target, speed, Home, calibration or data file changed. G04/G05/G06/T12 and R01 remain open. No auto retry/Home.\n- Local update checks base HEAD and Git blobs; compile before changes, rollback. Offline tests in separate supplement; see history/T07_09_HF02/test_result.log after application. Terminal DNS prevents clone; no full regression/Windows/robot. Full matching Development Assets not available (only supplements and older assets); Excel STALE. No commit/push.\n'

def replace(text, old, new):
    if text.count(old)!=1: raise ValueError('Anchor not unique: '+old[:100])
    return text.replace(old,new,1)

def transform(path,s):
    if path in CHANGES:
        for a,b in CHANGES[path]: s=replace(s,a,b)
        return s
    if path=='PROJECT_STATE.md':
        s=replace(s,'HEAD GitHub nền `c0db1168cfca4cc80408ac518d00e08deea17351` (T05+T06 trên main)', 'HEAD GitHub nền `ba291735c61245dbf085c785028a13cd2ef2a6ee` (T07–T09 partial trên main)')
    return s.rstrip()+REPORT

def blob(raw):
    return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
def normalized(raw): return raw.replace(b'\r\n',b'\n')
def verify(p,expected):
    if not p.is_file() or p.is_symlink(): raise ValueError('Missing/non-regular file: '+str(p))
    raw=p.read_bytes()
    if expected not in (blob(raw),blob(normalized(raw))): raise ValueError('Base blob mismatch: '+str(p))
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
    print('UPDATE OK; diagnostic geometry only. Hardware authority remains required. No tests or device commands executed.')
    print('Rollback: update.bat --rollback')

if __name__=='__main__':
    try: main()
    except Exception as e: print('STOP:',e);sys.exit(1)

"""Read-only registration and survey seeds. No UI/test/planner/driver dependency."""
import json
from dataclasses import dataclass
import numpy as np
from geometry.nominal_kinematics import vec

CELLS = tuple(f'{c}{n}' for c in 'ABCDEFGHIJ' for n in range(9))

@dataclass
class Candidate:
    cell: str
    height: int
    q: np.ndarray
    pose: np.ndarray
    origin: str
    native: bool

def load_candidates(data,expected_registration=None):
    if not data.get('complete') or data.get('checked_count')!=540: raise ValueError('Survey must be complete (540)')
    if expected_registration and data.get('registration_id')!=expected_registration: raise ValueError('Registration mismatch')
    if not np.allclose(vec(data['expected_tcp_offset_m_rad']),[0,0,.175,0,0,0],atol=1e-6,rtol=0): raise ValueError('TCP differs from nominal model')
    expected={(c,h) for c in CELLS for h in (20,30,50,75,100,150)}
    actual={(r['cell'],r['z_add_mm']) for r in data['rows']}
    if actual!=expected or len(data['rows'])!=540: raise ValueError('Invalid survey grid')
    out={k:[] for k in expected}
    for row in data['rows']:
        if row['status']!='candidate' or row.get('native_pose_limits') is not True: continue
        k=row['cell'],row['z_add_mm']; p=vec(row['pose_m_rad'])
        for a in row['attempts']:
            if not (a.get('ik') and a.get('joint_limits')): continue
            q=vec(a['q_rad'])
            if any(np.max(np.abs(q-b.q))<1e-4 for b in out[k]): continue
            out[k].append(Candidate(k[0],k[1],q,p,a['seed'],True))
    return out

class RouteRejected(ValueError): pass

def survey_for(root, identity, expected, ip, cells):
    live=root/'calibration_v7/reachability/reachability.json'
    bundled=root/'planner_data/reachability_reference.json'
    errors=[]
    for path in (live,bundled):
        if not path.exists():continue
        try:
            data=json.loads(path.read_text(encoding='utf-8'))
            # A seed cache is matched by actual TCP, robot and every board pose below.
            nodes=load_candidates(data)
            if data.get('robot_ip')!=ip or not np.allclose(data['expected_tcp_offset_m_rad'],expected,atol=1e-6,rtol=0):
                raise ValueError('Robot IP or TCP mismatch')
            for row in data['rows']:
                p=np.array(cells[row['cell']],float);p[2]+=row['z_add_mm']/1000
                if not np.allclose(p,row['pose_m_rad'],atol=1e-6,rtol=0):raise ValueError('Board pose mismatch')
            # Use a stable, platform-independent relative path in logs and tests.
            return data,nodes,path.relative_to(root).as_posix()
        except (ValueError,KeyError,TypeError,OSError) as e:errors.append(str(e))
    raise RouteRejected('No matching complete survey. Reuse matching JSON or survey again: '+ '; '.join(errors))

def planning_context(registration, cell, expected, ip):
    reg=registration.load();identity=reg['registration_id']
    cells={r['cell']:r['reference_tcp_pose_m_rad'] for r in reg['cells']}
    board=registration.board_settings()
    survey,nodes,source_path=survey_for(registration.root,identity,expected,ip,cells)
    return identity,cells,board,survey,nodes,source_path,None

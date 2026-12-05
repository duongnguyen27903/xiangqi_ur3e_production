"""T05+T06 source transformation, pinned to verified GitHub blobs. No hardware imports."""
from pathlib import Path
import argparse
import ast
import hashlib
import json
import os
import subprocess
import sys
import tempfile

BASE = 'f34c764704753cbfd4ce2757c507b34136f74756'
ROOT = Path(__file__).resolve().parent.parent
R = 'robot_controller/'
HASHES = {
    R+'offline_planner.py':'4d438ba5eb4021c7e8ffb5e33e272eb28d2c2087',
    R+'motion_cycle.py':'73645499578cc8a627167af61fa2ad25bc4e7a0b',
    R+'adaptive_motion.py':'f82bb6785360070ee012e6556de2a928497a41ab',
    R+'alternative_preview.py':'333e5d9769da6c1e1a3c53e724779b6db6d15e3b',
    R+'precision_model.py':'6b36136748d6f1912629e97bccc2b86de886e899',
    R+'pick_place.py':'9af765fb429f6b51c1a5196a18e4cae5c47b2308',
    R+'adaptive_board_test.py':'420b40f7dfc4972f69d3c86879bebf5549ef247e',
    R+'cycle_preview.py':'cd53626d0f738c7c114eabd7409831099e39710f',
    R+'hardware_cycle.py':'10796a309fb2227accaaa927fefe11b7cc35cfd7',
    R+'precision_preview.py':'6bf771f42629145fcd69a2f37ebfb7a7763a0385',
    'app.py':'e18909d4c7c34b93217d9ca9f4795bae2f397d3a',
    R+'reachability.py':'4f3233436dd0f4e1bb3a153c0a42eb733d5efc10',
    'PROJECT_STATE.md':'0eaa04f303c8481dfccdb52ed1cb6eae75a57734',
    'ROADMAP.md':'679c2ff31aa80988335a795cb6fd627f004a2272',
    'ARCHITECTURE.md':'e55ba91c2bb20129e2d4f604d9d2fb1858db3326',
    'SYSTEM_DESCRIPTION.md':'ca9554bcf580c76c9284ddc66cfcfc672c069a7e',
    'CHANGELOG.md':'efe5573b4dce324cd32475de12863af3788abead',
    'docs/tracking/issues.md':'8cce97982f7d1f4aa127ab3983ad8a7613d4d5f1',
    'docs/tracking/decisions.md':'91121cbe735e934ebd2ca502cb294dea4285a7b0',
    'docs/tracking/development_assets.md':'12fb20354ae9ced3bd9117c5ac3bd87f77dc7dca',
}
DEPENDENCIES = {
    'project_config.py':'428be53885ecb9e5b7903bfe8d6a643c351ae89a',
    'AGENTS.md':'a4d8a94e54d959dab2ba54656764d143f3f41a68',
    R+'pose_math.py':'5527d58b14c0b4d77cd7060c0c30fe93ad318b95',
    R+'board_geometry.py':'0ad1113e51b51df8bdb1311848e804dfe20c2322',
    R+'board_test.py':'ef5b403984bae2a1b29ed4d3adc4b8783046b79e',
    R+'cycle_preflight.py':'9af4d92ed09b28ce81e4190518d579d14c66f24b',
}
NEW = [R+x+'.py' for x in ('nominal_kinematics','proxy_geometry','kinematics','route_plan','planning_context','transit_planner')]
BACKUP = ROOT.parent/(ROOT.name+'__backup_T05_T06_'+BASE[:7])

def blob(data):
    return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()

def normalized(data):
    return data.replace(b'\r\n',b'\n')

def verify_bytes(path, sha):
    raw=(ROOT/path).read_bytes()
    if sha not in (blob(raw),blob(normalized(raw))):
        raise ValueError('Base blob mismatch: '+path+' (expected '+sha+')')
    return raw

def replace(s, old, new):
    count=s.count(old)
    if count!=1: raise ValueError(f'Expected one anchor, found {count}: {old[:120]!r}')
    return s.replace(old,new,1)

def block(s,name,cls=None):
    tree=ast.parse(s)
    body=tree.body
    if cls is not None:
        body=next(x.body for x in body if isinstance(x,ast.ClassDef) and x.name==cls)
    nodes=[x for x in body if isinstance(x,(ast.FunctionDef,ast.ClassDef)) and x.name==name]
    if len(nodes)!=1: raise ValueError('AST anchor '+str((cls,name)))
    node=nodes[0]; start=min([node.lineno]+[x.lineno for x in node.decorator_list])
    return ''.join(s.splitlines(keepends=True)[start-1:node.end_lineno])

def assignment(s,name):
    nodes=[x for x in ast.parse(s).body if isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id==name for t in x.targets)]
    if len(nodes)!=1: raise ValueError('Assignment '+name)
    n=nodes[0]
    return ''.join(s.splitlines(keepends=True)[n.lineno-1:n.end_lineno])

def extract(s,names):
    chunks=[block(s,n) for n in names]
    for c in chunks: s=replace(s,c,'')
    return s,'\n\n'.join(c.rstrip() for c in chunks)+'\n'

ROUTE_EXTRA = '''
# Structural contract only. Authority, environment and device checks remain separate.
LEG_NAMES=('approach_source','lower_pick','lift_with_piece','transfer_with_piece','lower_place','lift_empty','home_J')

@dataclass(frozen=True)
class RoutePlan:
    """Ordered legs; carries no permission and never executes hardware."""
    legs: tuple

    @classmethod
    def of(cls, legs):
        return cls(tuple(legs))

    def native_report(self):
        return [{**l.data(),'start_q_rad':l.start_q.tolist(),'start_m_rad':l.start_pose.tolist(),
                 'min_proxy_gap_mm':round(l.gap_mm,3),'closest_proxy_pair':l.closest_pair,
                 'sampled_q_rad':[q.tolist() for q in l.samples]} for l in self.legs]

    @staticmethod
    def offline_leg(name, kind, path):
        # Keep the legacy report shape: these paths are NOT MoveJ/MoveL legs.
        samples=list(path)
        if not samples: raise ValueError('Empty offline preview leg')
        leg=Leg(name,kind,None,samples[-1]); leg.samples=samples
        return leg

    def offline_report(self):
        return [{'name':l.name,'type':l.kind,'preview_q_rad':[q.tolist() for q in l.samples]}
                for l in self.legs]

    def execution_legs(self):
        """Reject non-executable kinds before any move. This is NOT an authority check."""
        for leg in self.legs:
            if not isinstance(leg,Leg) or leg.kind not in ('J','L'):
                raise ValueError('Unsupported execution leg; preview path cannot execute')
            if not isinstance(leg.name,str) or not leg.name:
                raise ValueError('Missing leg name')
            pose_math.vec(leg.q)
            if leg.pose is not None: pose_math.vec(leg.pose)
            if leg.kind=='L' and leg.pose is None: raise ValueError('Missing Cartesian pose')
        return self.legs
'''

DELTA = f'''## T05+T06 — candidate (05/12/2026)
Nền GitHub main `{BASE}` (T04.04–05). Mốc nghiệm thu toàn ticket gần nhất: T02, không suy diễn nghiệm thu vật lý mới. C05/C06/C07: tách DH/FK/IK danh định, hình học đoạn và lấy mẫu vào `nominal_kinematics.py`, mô hình capsule chẩn đoán vào `proxy_geometry.py`, truy vấn IK/giới hạn controller và sàng lọc Cartesian vào `kinematics.py`. Giữ thuật toán và đơn vị gốc (m/rad; cấu hình chiều cao mm). `planning_context.py` quản lý đọc survey và ngữ cảnh registration/board; PickPlace và AdaptiveBoardTest gọi trực tiếp, không gọi PickPlace → BoardTest. Tương thích các tên import và tham số constructor cũ; app không còn truyền BoardTest cho PickPlace/PrecisionPreview/ReachabilitySurvey. `transit_planner.py` lập tuyến transit, probe khảo sát chuyển vào kinematics. `route_plan.py` sở hữu Leg/RoutePlan và thứ tự chu trình; adapter native/offline giữ cấu trúc JSON cũ. Executor chặn loại chặng preview không thực thi trước khi đọc thiết bị/phát lệnh; vẫn giữ điều kiện authority, review và các guard hiện tại. Không cấp authority mới; không thay calibration/config/tốc độ/driver; không chạy test khi startup. R03/R06 giảm, chưa đóng toàn bộ; B02/R05 và R01/T12 còn chặn.
E21: đối chiếu 60 anchor mã nguồn/tài liệu trên GitHub đều khớp; 12/12 test hợp đồng tuyến cô lập (Leg trích nguồn, pose_math khớp blob); kiểm thử updater trên thư mục giả lập đạt kiểm blob CRLF, từ chối blob sai, apply và rollback, từ chối rollback nếu file đã sửa. Chưa clone toàn tree do DNS terminal; preflight tại máy người dùng mới thực hiện compile toàn bộ file được biến đổi. Chưa full suite, Windows, app/robot thật. Bộ test bổ sung T05/T06 riêng, không thay ZIP dev hiện hành. Excel STALE. Không tự commit/push. Xem `docs/tracking/history/T05_06/README.md`.
'''

def transform(src):
    out={}
    # T05: move original definitions rather than reimplementing numerical algorithms.
    p=R+'offline_planner.py'; s=src[p]
    dh=assignment(s,'DH'); cells=assignment(s,'CELLS')
    s=replace(s,dh,''); s=replace(s,cells,'')
    names=('vec','frames','fk','pose_error','segment_distance','nominal_ik','sample_edge')
    s,nominal=extract(s,names)
    s,proxy=extract(s,('ProxyModel',))
    s,survey=extract(s,('Candidate','load_candidates'))
    out[NEW[0]]='"""Nominal research geometry/IK. Translation in m, angles in rad. No hardware or planner."""\nimport math\nimport numpy as np\nfrom scipy.spatial.transform import Rotation\nfrom scipy.optimize import least_squares\n\n'+dh+'\n'+nominal
    out[NEW[1]]='"""Estimated capsule geometry; diagnostic only, never an authority."""\nfrom functools import lru_cache\nimport math\nimport numpy as np\nfrom robot_controller.nominal_kinematics import frames, vec, segment_distance\n\n'+proxy
    s=replace(s,'from dataclasses import dataclass\n',''); s=replace(s,'from functools import lru_cache\n',''); s=replace(s,'from scipy.optimize import least_squares\n','')
    s=replace(s,'from project_config import DEFAULT_HOME_DEG\n','from project_config import DEFAULT_HOME_DEG\nfrom robot_controller.nominal_kinematics import DH, vec, frames, fk, pose_error, segment_distance, nominal_ik, sample_edge\nfrom robot_controller.proxy_geometry import ProxyModel\nfrom robot_controller.planning_context import CELLS, Candidate, load_candidates\nfrom robot_controller.route_plan import RoutePlan\n')
    s=replace(s,"        def leg(name,kind,path):return {'name':name,'type':kind,'preview_q_rad':[q.tolist() for q in path]}","        def leg(name,kind,path):return RoutePlan.of([RoutePlan.offline_leg(name,kind,path)]).offline_report()[0]")
    out[p]=s
    p=R+'motion_cycle.py'; s=src[p]; leg=block(s,'Leg'); s=replace(s,leg,'')
    s,native=extract(s,('at_home','joint_limits','ik','linear_screen'))
    s,transit=extract(s,('Planner',))
    probe=block(src[R+'reachability.py'],'probe')
    native += '\n'+probe
    out[NEW[5]]='"""Supervised transit route construction; injected controller queries only."""\nimport numpy as np\nfrom robot_controller import pose_math\nfrom robot_controller.kinematics import at_home, joint_limits, ik, linear_screen\nfrom robot_controller.route_plan import Leg\n\n'+transit
    out[NEW[2]]='"""Controller IK/limit queries only; injected controller, never connects or moves. m/rad."""\nimport math\nimport numpy as np\nimport cv2\nfrom robot_controller import pose_math\n\n'+native
    out[NEW[3]]='"""Shared motion/preview data; never grants route authority or imports a driver."""\nfrom dataclasses import dataclass\nimport numpy as np\nfrom robot_controller import pose_math\n\n'+leg+'\n'+ROUTE_EXTRA
    s=replace(s,'from dataclasses import dataclass\n',''); s=replace(s,'import cv2\n','')
    s=replace(s,'from project_config import DEFAULT_HOME_DEG\n','from project_config import DEFAULT_HOME_DEG\nfrom robot_controller.kinematics import at_home, joint_limits, ik, linear_screen\nfrom robot_controller.route_plan import Leg, RoutePlan\nfrom robot_controller.transit_planner import Planner\n')
    s=replace(s,"    log['legs']=[]\n    actual,q,_=motion.state(rr,True)","    legs=RoutePlan.of(legs).execution_legs()\n    log['legs']=[]\n    actual,q,_=motion.state(rr,True)")
    out[p]=s
    p=R+'adaptive_motion.py'; s=src[p]; s,context=extract(s,('RouteRejected','survey_for'))
    old=block(src[R+'adaptive_board_test.py'],'planning_context','AdaptiveBoardTest')
    context_method='def planning_context(registration, cell, expected, ip):\n'+''.join(line[4:] for line in old.splitlines(keepends=True)[1:]); context_method=context_method.replace('self.reg','registration')
    out[NEW[4]]='"""Read-only registration and survey seeds. No UI/test/planner/driver dependency."""\nimport json\nfrom dataclasses import dataclass\nimport numpy as np\nfrom robot_controller.nominal_kinematics import vec\n\n'+cells+'\n'+survey+'\n'+context+'\n'+context_method
    s=replace(s,'import json\n','')
    s=replace(s,'from robot_controller import motion_cycle as cycle\n','from robot_controller import kinematics as cycle\nfrom robot_controller.route_plan import Leg, RoutePlan\n')
    s=replace(s,'from robot_controller.offline_planner import ProxyModel, sample_edge, load_candidates\n','from robot_controller.proxy_geometry import ProxyModel\nfrom robot_controller.nominal_kinematics import sample_edge\nfrom robot_controller.planning_context import RouteRejected, survey_for, load_candidates\n')
    s=replace(s,'leg=cycle.Leg(','leg=Leg(')
    old_report=block(s,'report','NativePlanner')
    s=replace(s,old_report,'    def report(self):\n        return RoutePlan.of(self.legs).native_report()\n')
    out[p]=s
    p=R+'alternative_preview.py'; s=src[p]
    s=replace(s,'from robot_controller import motion_cycle as cycle','from robot_controller import kinematics as cycle')
    s=replace(s,'from robot_controller.offline_planner import ProxyModel, sample_edge, rrt_connect','from robot_controller.proxy_geometry import ProxyModel\nfrom robot_controller.nominal_kinematics import sample_edge\nfrom robot_controller.offline_planner import rrt_connect')
    out[p]=s
    p=R+'precision_model.py'; s=src[p]
    s=replace(s,'from robot_controller.offline_planner import ProxyModel, frames, vec, segment_distance','from robot_controller.proxy_geometry import ProxyModel\nfrom robot_controller.nominal_kinematics import frames, vec, segment_distance'); out[p]=s
    p=R+'pick_place.py'; s=src[p]
    s=replace(s,'from robot_controller import motion_cycle as cycle','from robot_controller import kinematics as cycle\nfrom robot_controller.route_plan import Leg\nfrom robot_controller.planning_context import planning_context')
    s=replace(s,'from robot_controller.offline_planner import ProxyModel','from robot_controller.proxy_geometry import ProxyModel')
    s=replace(s,'self.board.planning_context(src,key[','planning_context(self.reg,src,key[')
    s=replace(s,'leg=cycle.Leg(','leg=Leg(')
    s=replace(s,'def __init__(self, registration, driver, board_test, gripper):','def __init__(self, registration, driver, board_test=None, gripper=None):')
    s=replace(s,'        self.reg, self.driver, self.board, self.grip = registration, driver, board_test, gripper','        if gripper is None: raise ValueError("A gripper session is required")\n        self.reg, self.driver, self.board, self.grip = registration, driver, board_test, gripper')
    out[p]=s
    p=R+'adaptive_board_test.py'; s=src[p]
    s=replace(s,'from robot_controller.adaptive_motion import survey_for, choose_route, NOTICE, RouteRejected','from robot_controller.adaptive_motion import survey_for, choose_route, NOTICE, RouteRejected\nfrom robot_controller.planning_context import planning_context')
    s=replace(s,old,'    def planning_context(self,cell,expected,ip):\n        return planning_context(self.reg,cell,expected,ip)\n'); out[p]=s
    p=R+'cycle_preview.py'; s=src[p]
    s=replace(s,assignment(s,'LEG_NAMES'),'from robot_controller.route_plan import LEG_NAMES\n'); out[p]=s
    p=R+'hardware_cycle.py'; s=src[p]
    s=replace(s,'from robot_controller.cycle_preview import LEG_NAMES, digest','from robot_controller.route_plan import LEG_NAMES, Leg, RoutePlan\nfrom calibration_identity import digest')
    s=replace(s,'legs = tuple(route.legs)','legs = RoutePlan.of(route.legs).execution_legs()')
    s=replace(s,'isinstance(x, motion.Leg)','isinstance(x, Leg)'); out[p]=s
    p=R+'precision_preview.py'; s=src[p]
    s=replace(s,'from robot_controller.adaptive_motion import NativePlanner','from robot_controller.adaptive_motion import NativePlanner\nfrom robot_controller.route_plan import Leg')
    # This report is intentionally kept distinct: no gap fields or authority.
    old="""planned_route=[{'name':'precision_vertical_L','type':'L','target_m_rad':target.tolist(),
                       'target_q_rad':end.tolist(),'start_q_rad':q.tolist(),'start_m_rad':pos.tolist(),"""
    new="""planned_route=[{**Leg('precision_vertical_L','L',target,end).data(),
                       'start_q_rad':q.tolist(),'start_m_rad':pos.tolist(),"""
    s=replace(s,old,new)
    s=replace(s,'def __init__(self,reg,driver,board):','def __init__(self,reg,driver,board=None):'); out[p]=s
    p=R+'reachability.py'; s=src[p]
    s=replace(s,probe,'')
    s=replace(s,'from project_config import home_q','from project_config import home_q\nfrom robot_controller.kinematics import probe')
    s=replace(s,'def __init__(self, registration, driver, board_test):','def __init__(self, registration, driver, board_test=None):');out[p]=s
    p='app.py'; s=src[p]
    s=replace(s,'PickPlace(registration,robot_driver,board_test,gripper)','PickPlace(registration,robot_driver,gripper=gripper)')
    s=replace(s,'PrecisionPreview(registration,robot_driver,board_test)','PrecisionPreview(registration,robot_driver)')
    s=replace(s,'ReachabilitySurvey(registration,robot_driver,board_test)','ReachabilitySurvey(registration,robot_driver)');out[p]=s
    for p in ('PROJECT_STATE.md','ROADMAP.md','ARCHITECTURE.md','SYSTEM_DESCRIPTION.md','CHANGELOG.md','docs/tracking/issues.md','docs/tracking/decisions.md','docs/tracking/development_assets.md'):
        s=src[p]
        if p=='PROJECT_STATE.md':
            s=replace(s,'HEAD GitHub quan sát `230e251d6705fb0305354ec055d88cebc21a55b8` (T03.04 trên main)',f'HEAD GitHub quan sát `{BASE}` (T04.04–05 trên main)')
            s=replace(s,'T05–T11, T13–T14: chưa làm.','T05–T06: candidate; T07–T11, T13–T14: chưa làm.')
        if p=='ROADMAP.md':
            s=replace(s,'| T05 | M2 | P0 | Chưa làm |','| T05 | M2 | P0 | Candidate (chờ nghiệm thu) |')
            s=replace(s,'| T06 | M2 | P0 | Chưa làm |','| T06 | M2 | P0 | Candidate (chờ nghiệm thu) |')
        out[p]=s.rstrip()+'\n\n'+DELTA
    out['docs/tracking/history/T05_06/README.md']=DELTA+'\nPreflight kiểm tra blob nền và compile Python không import runtime. Bộ kiểm thử bổ sung nằm trong Development Assets riêng. Kết quả offline không thay thế nghiệm thu vật lý.\n'
    for p,s in out.items():
        if p.endswith('.py'): compile(s,p,'exec')
    # Enforce dependency directions on the extracted modules.
    forbidden={'app','motion_cycle','adaptive_motion','offline_planner','adaptive_board_test','board_test','ur3e_driver','gripper_session','hardware_cycle','cycle_preview'}
    for p in NEW:
        for node in ast.walk(ast.parse(out[p])):
            if isinstance(node,ast.Import): names=[a.name for a in node.names]
            elif isinstance(node,ast.ImportFrom): names=[node.module or '']+[a.name for a in node.names]
            else: continue
            if any(set(n.split('.')) & forbidden for n in names):raise ValueError('Forbidden dependency in '+p+': '+str(names))
    return out

def preflight():
    if (ROOT/'.git').exists():
        head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
        if head!=BASE: raise ValueError('Wrong Git HEAD: '+head+'; expected '+BASE)
    raw={p:verify_bytes(p,sha) for p,sha in {**HASHES,**DEPENDENCIES}.items()}
    src={p:normalized(raw[p]).decode('utf-8') for p in HASHES}
    for p in NEW+['docs/tracking/history/T05_06/README.md']:
        if (ROOT/p).exists():raise ValueError('New file already exists: '+p)
    out=transform(src)
    print('Pinned source verified; AST/compile and dependency checks passed:',len(out),'files')
    return raw,out

def atomic(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix='.t56_',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f:f.write(data)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def sha256(b):return hashlib.sha256(b).hexdigest()

def apply(raw,out):
    if BACKUP.exists():raise ValueError('Backup exists; roll back or preserve it separately: '+str(BACKUP))
    BACKUP.mkdir()
    manifest={}
    for p,s in out.items():
        before=raw.get(p); after=s.encode('utf-8')
        if before is not None:
            target=BACKUP/'original'/p;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(before)
        manifest[p]={'before':None if before is None else sha256(before),'after':sha256(after)}
    atomic(BACKUP/'manifest.json',json.dumps(manifest,indent=2).encode())
    written=[]
    try:
        for p,s in out.items():
            target=ROOT/p
            if p in raw:
                if target.read_bytes()!=raw[p]:raise ValueError('Concurrent modification: '+p)
            elif target.exists():raise ValueError('Concurrent creation: '+p)
            atomic(target,s.encode('utf-8'));written.append(p)
    except BaseException:
        for p in reversed(written):
            if p in raw:atomic(ROOT/p,raw[p])
            else:(ROOT/p).unlink()
        raise
    print('Applied T05+T06 candidate. Backup:',BACKUP)
    print('No config/calibration changes. No hardware tests performed.')

def rollback():
    manifest=json.loads((BACKUP/'manifest.json').read_text())
    for p,h in manifest.items():
        path=ROOT/p
        if not path.is_file() or sha256(path.read_bytes())!=h['after']:raise ValueError('Changed since update; refusing rollback: '+p)
        if h['before'] is not None and sha256((BACKUP/'original'/p).read_bytes())!=h['before']:raise ValueError('Backup integrity failed: '+p)
    for p,h in manifest.items():
        if h['before'] is None:(ROOT/p).unlink()
        else:atomic(ROOT/p,(BACKUP/'original'/p).read_bytes())
    print('Rollback complete. Backup retained:',BACKUP)

def main():
    parser=argparse.ArgumentParser(); group=parser.add_mutually_exclusive_group();group.add_argument('--check',action='store_true');group.add_argument('--rollback',action='store_true');a=parser.parse_args()
    if a.rollback:rollback();return
    raw,out=preflight()
    if not a.check:apply(raw,out)
if __name__=='__main__':
    try:main()
    except Exception as exc:print('UPDATE STOPPED:',exc,file=sys.stderr);sys.exit(1)

"""T10.07: supervised manual execution of independently reviewed physical routes."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import tempfile

BASE = '66774354d053d9f0c2de5effbe11f717217f2db9'
PINS = {'robot_controller/hardware_cycle.py': 'a9a40db369e971c4cccf2e0d7d1f3c324a17d250', 'robot_controller/cycle_preflight.py': 'b83b0283458fc0ef1f1b118caa69698115e6eeb9', 'AGENTS.md': '5a19adba9935ba14d6130544ae0564e398891d2a', 'ROADMAP.md': 'b95cbca763eda47526ee59d1afcaaf320cf7d297', 'PROJECT_STATE.md': '84d1bfdfe2612a3fb9f9e7cc45327dac8127d1cf', 'ARCHITECTURE.md': 'b5caece5b9796c3de18218e1c97b6d3e02ae57dc', 'SYSTEM_DESCRIPTION.md': '43641126480982abcb1f3f0850069efcaae9a05c', 'CHANGELOG.md': '503271aa31bcb8f2a1fc7517ff6a540381aee260', 'docs/tracking/decisions.md': '32248bed0f98acef63b206aca45e9a62c1d4c47b', 'docs/tracking/D10_motion_gate_policy.md': '74b14583e194e459944100ba508dcc2cd4544143', 'docs/tracking/development_assets.md': '652622b893a21b48bd0a80468ac11505adc208e2', 'app.py': 'fc1f99f65295bfca9f53f4187a956a66c87adee7'}
READ_PINS = {'robot_controller/safety_service.py': 'cf51c1af23e74cc830e5db4f11f38948f904b121', 'robot_controller/route_plan.py': 'c51f7ea21b68c7d0d818d9b058e2af725cc0e8d5', 'robot_controller/cycle_preview.py': 'a01c4eff26710a9f4f61f5bc5709e456cad19690', 'robot_controller/pick_place.py': '719f5bdfc8f623086811308d37047e25081bd6df', 'robot_controller/motion_cycle.py': '85dbd2fa795cb6dc1a76da56d457da0d9e2152e1', 'robot_controller/grasp_verification.py': 'ae6d4a33341a63b398b2369d089c44151b43dc1c', 'calibration_identity.py': 'c1304fc2271c60d492ac3a3317eb1c8da9e55d56', 'robot_controller/supervised_game.py': 'e142cbc2cb6501b28091a9ef9d7b078c4f2c28d8', 'robot_controller/work_height.py': 'b77fe8d4bd22377337da59a7245e3cd76c5e35b9', 'robot_controller/kinematics.py': 'bb7d1448c0e2fae7f60d066830c924705ac3c62f', 'robot_controller/resource_manager.py': '124358783847ac49a3522a562a32eb21a4573aa2', 'vision/service.py': '7fedafb2148b2fffab1ba9066a594619fce86e15', 'vision/base_registration.py': 'ce7c16259637569a9023872c9d7630339d8e1304', 'robot_controller/pose_math.py': '5527d58b14c0b4d77cd7060c0c30fe93ad318b95', 'project_config.py': '0b352f6698570c595c24e57bd3325af721495e6d'}
HISTORY = "docs/tracking/history/T10_07/README.md"
NOTE = '## T10.07 — Manual commissioned pick/place integration (candidate; 05/12/2026)\n- Base main `66774354d053d9f0c2de5effbe11f717217f2db9` (T10.05); last accepted whole ticket T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`. C08/C10/C11, D10, B04/R01. Replace duplicate preview controls and dependent simulation UI in grasp tab with source/destination, existing local supervision confirmation, one execution action and actual cycle log. Independent survey/demo tools remain. No new config flags or startup test.\n- `execute_manual` directly invokes existing `_execute_reviewed` with a real local reviewed-route reader. It only accepts a separately physically commissioned route and evidence report bound to exact route, calibration, scene, robot config and speed, not any existing preview/diagnostic JSON or generic flags. Reviewed route checks actual starting/ending branch and uses existing controller screening/stop, SUSGRIP feedback for retention/release, and fresh post-Home board image. Runtime checks preserve approval binding; dynamic environmental safety remains the responsibility of independently commissioned safeguards and local supervision. No automatic physical safety certification, no default approval, no changes to driver, motion parameters, gripper ownership or game execution. Missing evidence blocks before any device writes; no physical route record generated or supplied by this update.\n- Manual execution uses VisionService raw frames under the existing lock to revalidate corners and YOLO after Home, rather than reusing pre-motion registered frames. If no new valid frame, report incomplete, do not retry or move again. R01/T12 remain open for actual physical acceptance and arbitrary uncommissioned routes. The game remains unavailable; manual capability is conditional on reviewed route evidence. Existing repository P3 empty-tool result and E4/E5 diagnostic log explicitly do not validate loaded collision geometry. Excel STALE.\n- Offline focused tests: 26/26 (21 reviewed-route contract and 5 integration/updater tests using synthetic data, exact blob-matched pure route/safety/preview modules and isolated adapters). Matching complete Development Assets unavailable, Windows/runtime/physical operation untested. Terminal GitHub DNS failed; connector verified HEAD and edit anchors, local updater pins blobs, compiles full changed Python at apply and backs up with guarded rollback. No auto commit/push.'
REVIEW = '# Manual operation of an independently commissioned route. The evidence is\n# provided by the responsible integrator, never synthesized from a preview.\ndef review_route(service, src, dst, reg, taught, *, candidate=None, observations=None):\n    """Load and bind a physically commissioned native route; do not plan or move.\n\n    The record is an external, trusted local commissioning input. Its digest\n    binds the actual route, scene and settings to the independent report. The\n    report must cover the real robot, tool/payload, swept path and safeguarded\n    workcell. A file hash is not proof of physical safety; no approval is\n    generated here. Live controller safety and supervision remain necessary.\n    """\n    from pathlib import Path\n    import hashlib\n    import json\n    import time\n    import numpy as np\n    from calibration_identity import digest\n    from project_config import robot_config, home_q\n    from robot_controller import motion_settings, pose_math\n    from robot_controller.kinematics import at_home\n    from robot_controller.route_plan import Leg\n    from robot_controller.safety_service import SafetyService\n    from robot_controller.work_height import (require_tcp_height, cycle_arrived,\n                                               POSITION_TOLERANCE_MM)\n\n    cells = {f\'{r}{c}\' for r in \'ABCDEFGHIJ\' for c in range(9)}\n    if src not in cells or dst not in cells or src == dst:\n        raise ValueError(\'Chọn hai ô khác nhau trên bàn cờ.\')\n    if candidate is not None or observations is not None:\n        raise ValueError(\'Manual commissioned execution does not accept preview candidates.\')\n    folder = (Path(service.pp.directory) / \'reviewed_routes\').resolve()\n    path = folder / f\'{src}_{dst}.json\'\n    if not path.is_file():\n        raise RuntimeError(f\'Chưa có hồ sơ tuyến vật lý đã xác minh {src} → {dst}; không gửi lệnh.\')\n    if path.resolve().parent != folder:\n        raise ValueError(\'Reviewed route must be a local commissioning record.\')\n    raw = path.read_bytes()\n    record = json.loads(raw)\n    if record.get(\'schema\') != \'commissioned-pick-place-v1\':\n        raise ValueError(\'Require an independent commissioning record, not preview JSON.\')\n    payload = record[\'route\']\n    approval = record[\'review\']\n    if not isinstance(approval.get(\'reviewer\'), str) or not approval[\'reviewer\'].strip():\n        raise ValueError(\'Missing responsible integrator in physical review.\')\n    if approval.get(\'review_scope\') != \'physical_loaded_cycle_and_safeguarded_workcell\':\n        raise ValueError(\'Independent review must cover the full loaded physical cycle and safeguarded workcell.\')\n    if approval.get(\'route_sha256\') != digest(payload):\n        raise ValueError(\'Physical review is not bound to this exact route and workcell.\')\n    evidence_name = approval.get(\'evidence_file\')\n    if not isinstance(evidence_name, str) or Path(evidence_name).name != evidence_name:\n        raise ValueError(\'Missing independent physical review report.\')\n    evidence = (folder / evidence_name).resolve()\n    if evidence.parent != folder or evidence == path.resolve() or not evidence.is_file():\n        raise ValueError(\'Independent physical review report missing.\')\n    if hashlib.sha256(evidence.read_bytes()).hexdigest() != approval.get(\'evidence_sha256\'):\n        raise ValueError(\'Physical review report differs from the commissioned evidence.\')\n\n    root = service.pp.reg.root\n    def config_check():\n        current = robot_config(root)\n        if digest(current) != payload[\'robot_config_sha256\']:\n            raise RuntimeError(\'Robot configuration differs from physical route review.\')\n        flags = current[\'safety\']\n        if any(flags.get(k) is not True for k in (\'enable_motion\', \'tcp_payload_verified\', \'collision_review_verified\')):\n            raise RuntimeError(\'Existing robot motion/TCP/payload/collision settings not verified.\')\n    config_check()\n    reg_now, key = service.pp.context()\n    home = home_q(root)\n    pick, place = service.pp.targets(reg, taught, src, dst)\n    if (payload.get(\'source\') != src or payload.get(\'destination\') != dst or\n            payload.get(\'registration_id\') != reg[\'registration_id\'] or\n            reg_now[\'registration_id\'] != reg[\'registration_id\'] or\n            payload.get(\'taught_sha256\') != digest(taught) or\n            payload.get(\'context\') != key or\n            not np.array_equal(pose_math.vec(payload[\'home_q_rad\']), home)):\n        raise ValueError(\'Commissioned route does not match current calibration, source/destination or Home.\')\n    expected_motion = {\'linear_speed_m_s\': motion_settings.SPEED,\n                       \'joint_speed_rad_s\': .15,\n                       \'linear_accel_m_s2\': .03,\n                       \'joint_accel_rad_s2\': .2}\n    if payload.get(\'motion_settings\') != expected_motion:\n        raise ValueError(\'Execution speed/acceleration differs from physical review.\')\n\n    rows = payload[\'legs\']\n    legs = SafetyService.native_sequence(tuple(\n        Leg(row[\'name\'], row[\'type\'], None if row[\'target_m_rad\'] is None else pose_math.vec(row[\'target_m_rad\']).copy(),\n            pose_math.vec(row[\'target_q_rad\']).copy()) for row in rows), pick, place, home)\n    starts = [(pose_math.vec(row[\'start_m_rad\']).copy(), pose_math.vec(row[\'start_q_rad\']).copy()) for row in rows]\n    if not at_home(starts[0][1], home):\n        raise ValueError(\'Reviewed route must start at configured Home.\')\n    for i, (leg, start) in enumerate(zip(legs, starts)):\n        require_tcp_height(start[0])\n        if leg.pose is not None:\n            require_tcp_height(leg.pose)\n        if i and (not cycle_arrived(start[0], legs[i-1].pose) or not at_home(start[1], legs[i-1].q)):\n            raise ValueError(\'Commissioned route has inconsistent successive starts.\')\n\n    def occupancy(rows):\n        result = {}\n        for item in rows:\n            cell, piece = item[\'cell\'], item[\'piece\']\n            xyz = np.asarray(item[\'reference_xyz_mm\'], dtype=float)\n            if cell not in cells or cell in result or not isinstance(piece, str) or not piece or xyz.shape != (3,) or not np.isfinite(xyz).all():\n                raise ValueError(\'Invalid commissioned board occupancy.\')\n            result[cell] = (piece, xyz[:2].copy())\n        return result\n    approved = occupancy(payload[\'scene\'])\n    if src not in approved or dst in approved:\n        raise ValueError(\'Commissioned scene must have exactly one source piece and empty destination.\')\n    def same_board(expected, actual):\n        if set(expected) != set(actual):\n            raise RuntimeError(\'Board occupancy differs from commissioned scene.\')\n        for cell, (piece, xy) in expected.items():\n            other, other_xy = actual[cell]\n            if piece != other or np.linalg.norm(xy - other_xy) > POSITION_TOLERANCE_MM + 1e-9:\n                raise RuntimeError(\'Board changed at \'+cell)\n    snapshot, live = service._fresh_scene(src, dst, reg[\'registration_id\'])\n    camera = service.pp.reg.camera_status()\n    if camera[\'reasons\']:\n        raise RuntimeError(\'; \'.join(camera[\'reasons\']))\n    same_board(approved, live)\n\n    class ReviewedRoute:\n        def __init__(self):\n            self.legs = legs\n            self.index = 0\n            self.home_arrived_at = None\n            self.initial_snapshot = snapshot\n            self.review_evidence = {\'record\': path.name, \'reviewer\': approval[\'reviewer\'],\n                                    \'route_sha256\': approval[\'route_sha256\'],\n                                    \'evidence_sha256\': approval[\'evidence_sha256\']}\n\n        def check_environment(self, phase):\n            # Check that independent workcell approval remains bound and not\n            # revoked/changed. Dynamic intrusion protection is provided by the\n            # commissioned safeguards and local supervision, not by YOLO.\n            # The executor also checks live native controller state on each leg.\n            if not evidence.is_file() or path.read_bytes() != raw:\n                raise RuntimeError(\'Commissioned review changed; stop.\')\n            config_check()\n            if phase in (\'initial\', \'open_empty\'):\n                service._scene_stamp(self.initial_snapshot)\n\n        def recheck(self, ctl, pose, q, leg):\n            # Exact reviewed command and actual starting branch. Native limit\n            # screening is already performed by motion.execute immediately after.\n            if self.index >= len(legs) or leg.data() != legs[self.index].data():\n                raise RuntimeError(\'Unexpected reviewed leg.\')\n            p0, q0 = starts[self.index]\n            if not cycle_arrived(pose, p0) or not at_home(q, q0):\n                raise RuntimeError(\'Actual start differs from reviewed route: \'+leg.name)\n\n        def check_end(self, pose, q, leg):\n            if self.index >= len(legs) or leg.data() != legs[self.index].data():\n                raise RuntimeError(\'Unexpected reviewed endpoint.\')\n            if not at_home(q, leg.q) or (leg.pose is not None and not cycle_arrived(pose, leg.pose)):\n                raise RuntimeError(\'Actual endpoint/IK branch differs: \'+leg.name)\n            self.index += 1\n            if leg.name == \'home_J\':\n                self.home_arrived_at = time.monotonic()\n\n        def verify(self, phase, info):\n            # SUSGRIP is the grasp/release feedback source. No camera-held-piece\n            # check and no extra physical gripper command.\n            held = phase in (\'close_pick\', \'lift_with_piece\', \'transfer_with_piece\', \'lower_place\')\n            expected = \'grasp_candidate\' if held else \'release_candidate\'\n            if classify(taught, info, \'pick\' if held else \'place\')[\'classification\'] != expected:\n                return False\n            if phase == \'final_board\':\n                if self.index != len(legs) or self.home_arrived_at is None:\n                    return False\n                # A newly acquired image after Home; never reuse the start frame.\n                _, after = service._fresh_scene(dst, src, reg[\'registration_id\'], after=self.home_arrived_at)\n                if set(after) != (set(live) - {src}) | {dst} or after[dst][0] != live[src][0]:\n                    return False\n                same_board({c:v for c,v in live.items() if c != src},\n                           {c:v for c,v in after.items() if c != dst})\n            return True\n\n    return ReviewedRoute()\n\n\n'
CAMERA = 'def manual_cycle_snapshot(src, dst, *, after=None):\n    """Revalidate latest raw acquisition under cycle lock; no game publish."""\n    with work_lock:\n        deadline = time.monotonic() + 5.0\n        while True:\n            item = vision_service.fresh()\n            if after is None or item.received_monotonic > after:\n                break\n            if time.monotonic() >= deadline:\n                raise RuntimeError(\'Không có ảnh camera mới sau khi robot về Home.\')\n            time.sleep(.05)\n        frame = item.frame\n        if intrinsics is not None:\n            h, w = frame.shape[:2]\n            if intrinsics[\'image_wh\'] != [w, h]:\n                raise ValueError(\'Intrinsics resolution mismatch\')\n            frame = cv2.undistort(frame, np.asarray(intrinsics[\'camera_matrix\'], float),\n                                  np.asarray(intrinsics[\'dist_coeffs\'], float))\n        corners, scores = detector.pred_keypoints(cv2.cvtColor(frame, cv2.COLOR_RGB2BGR))\n        fixed.observe(frame, corners, scores, received_monotonic=item.received_monotonic)\n        fixed.locked()\n        return inspect_yolo(src, dst)[1]\n\n\n'
UI = '                    with gr.Accordion("2. Gắp–đặt giữa hai ô",open=True):\n                        gr.Markdown("Chọn nguồn và đích. Thực thi trực tiếp tuyến vật lý đã được nghiệm thu, không dùng tuyến xem trước. Vận hành có giám sát; nguồn có quân, đích trống, tay gắp rỗng và robot ở Home.")\n                        with gr.Row():\n                            pp_src=gr.Dropdown(choices=list(CELLS),value="E4",label="Nguồn")\n                            pp_dst=gr.Dropdown(choices=list(CELLS),value="E5",label="Đích")\n                        pp_ok=gr.Checkbox(label="Xác nhận vận hành có giám sát, khu vực thông thoáng và tay gắp rỗng",value=False)\n                        pp_btn=gr.Button("Gắp–đặt nguồn → đích",variant="primary")\n                        pp_status=gr.Markdown("Chưa thực hiện chu trình.")\n                        with gr.Accordion("Nhật ký chu trình",open=False):\n                            pp_json=gr.JSON()\n                        pp_outputs=[pp_status,pp_json]\n                        pp_event=pp_btn.click(execute_manual_cycle,[pp_src,pp_dst,pp_ok,publish_game],pp_outputs,api_name=False)\n                        for comp in (pp_src,pp_dst,publish_game):\n                            comp.change(clear_manual_cycle,None,pp_outputs)\n'
CALLBACKS = "def clear_manual_cycle():\n    return 'Chưa thực hiện chu trình.', {}\n\n\ndef execute_manual_cycle(src,dst,confirmed,publishing):\n    with work_lock:\n        try:\n            invalidate_manual_plans()\n            result=hardware_cycle.execute_manual(src,dst,confirmed=confirmed,publishing=publishing)\n            if result.get('completed') is True:\n                return f'**Hoàn thành {src} → {dst}. Robot đã về Home.**', result\n            msg='**Chu trình chưa hoàn thành:** '+str(result.get('error',result.get('status')))\n            if result.get('motion_command_attempted') or result.get('gripper_command_attempted'):\n                msg+=' Đã thử phát lệnh thiết bị; kiểm tra trạng thái thực tế, không tự chạy lại.'\n            return msg, result\n        except Exception as exc:\n            return '**Lỗi chu trình:** '+str(exc), {'status':'error','error':str(exc),'completed':False}\n\n\n"
METHOD = '    def execute_manual(self, src, dst, *, confirmed, publishing=False):\n        """Explicit local execution of an independently commissioned route."""\n        from functools import partial\n        from robot_controller.cycle_preflight import review_route\n        return self._execute_reviewed(src, dst, review_route=partial(review_route, self),\n                                      confirmed=confirmed, publishing=publishing)\n\n'

def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError('Expected exactly one source anchor: '+old[:100])
    return text.replace(old,new,1)


def replace_range(text, start, end, new):
    if text.count(start) != 1 or text.count(end) != 1:
        raise ValueError('Expected unique source range: '+start[:100])
    a=text.index(start); b=text.index(end)
    if b<=a: raise ValueError('Invalid source range')
    return text[:a]+new+text[b:]


def transform(path,text):
    if path == 'robot_controller/cycle_preflight.py':
        return replace_once(text,'def review(pick_place, plan):', REVIEW+'def review(pick_place, plan):')
    if path == 'robot_controller/hardware_cycle.py':
        text=replace_once(text,'    def _fresh_scene(self, src, dst, registration_id):','    def _fresh_scene(self, src, dst, registration_id, *, after=None):')
        text=replace_once(text,'        snapshot = deepcopy(self.snapshot_provider(src, dst))','        snapshot = deepcopy(self.snapshot_provider(src, dst) if after is None else self.snapshot_provider(src, dst, after=after))')
        text=replace_once(text,"        self._scene_stamp(snapshot)\n        if snapshot.get('registration_id') != registration_id:", "        stamp = self._scene_stamp(snapshot)\n        if after is not None and stamp <= after:\n            raise ValueError('Require a new camera observation after motion')\n        if snapshot.get('registration_id') != registration_id:")
        text=replace_once(text,'    def run(self, src, dst, *, confirmed, publishing=False, cancelled=lambda: False, game_owner=None, candidate=None, use_prepared=False):',METHOD+'    def run(self, src, dst, *, confirmed, publishing=False, cancelled=lambda: False, game_owner=None, candidate=None, use_prepared=False):')
        text=replace_once(text,"                log['route_digest'] = route_identity\n", "                log['route_digest'] = route_identity\n                if hasattr(route, 'review_evidence'):\n                    log['review_evidence'] = route.review_evidence\n")
        text=replace_once(text,"'physical_review_integrated': False,", "'physical_review_integrated': False,\n                                            'manual_reviewed_route_entry': True,")
        return text
    if path=='app.py':
        text=replace_once(text,'snapshot_provider=lambda src,dst: inspect_yolo(src,dst)[1])','snapshot_provider=lambda src,dst,**kw: manual_cycle_snapshot(src,dst,**kw))')
        text=replace_once(text,'def inspect_yolo(src,dst):',CAMERA+'def inspect_yolo(src,dst):')
        text=replace_range(text,'def cycle_reset():','def preview_precision(cell,z,opening,diameter,use_snapshot,publishing):',CALLBACKS)
        text=replace_range(text,'                    with gr.Accordion("2. Kiểm tra chu trình hai ô",open=True):','                    with gr.Accordion("4. Đọc phản hồi giữ/thả (không điều khiển)",open=False):',UI)
        text=replace_once(text,'                    with gr.Accordion("4. Đọc phản hồi giữ/thả (không điều khiển)",open=False):','                    with gr.Accordion("3. Đọc phản hồi giữ/thả (không điều khiển)",open=False):')
        text=replace_once(text,'                    teach_event.then(clear_grasp_preview,None,pp_outputs)','                    teach_event.then(clear_manual_cycle,None,pp_outputs)')
        text=replace_once(text,'                    lock_event.then(clear_grasp_preview,None,pp_outputs)','                    lock_event.then(clear_manual_cycle,None,pp_outputs)')
        text=replace_once(text,'                    bind_event.then(clear_grasp_preview,None,pp_outputs)','                    bind_event.then(clear_manual_cycle,None,pp_outputs)')
        text=replace_once(text,'from robot_controller.work_height import display_gap_mm\n','')
        text=replace_once(text,'from robot_controller.cycle_preflight import review as review_cycle, feedback_after_move','from robot_controller.cycle_preflight import feedback_after_move')
        text=replace_once(text,'from robot_controller.cycle_preview import begin as cycle_begin, advance as cycle_advance\n','')
        return text
    return text.rstrip('\n')+'\n\n'+NOTE+'\n'


def git_blob(raw):
    return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()


def verify(raw, expected):
    if git_blob(raw) != expected and git_blob(raw.replace(b'\r\n', b'\n')) != expected:
        raise ValueError('Git blob differs: expected '+expected+', actual '+git_blob(raw))


def atomic(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix='.t1007-')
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
    changes[HISTORY] = ('# T10.07 candidate\n\n'+NOTE+'\n').encode()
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
    print('Applied manual commissioned route integration. Real operation requires independent physical evidence. Backup:',backup)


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
    backup=root/'_update'/'backup_T10_07'
    try:
        args=sys.argv[1:]
        if args==['--check']:
            preflight(root); print('Preflight OK; no project file changed.')
        elif args==['--rollback']: rollback(root,backup)
        elif not args: apply(root,backup)
        else: raise ValueError('Use --check, --rollback, or no argument')
    except Exception as e:
        print('STOP:',e,file=sys.stderr);sys.exit(1)

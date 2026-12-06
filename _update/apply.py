"""T10.11: remove connection-based arm ownership; keep actual task checks."""
from pathlib import Path
import hashlib,json,os,subprocess,sys,tempfile
BASE='aacd8361ed150d21ceb1e6a497f7419594d32d40'
PINS={
 'robot_controller/resource_manager.py':'f489750eb109ac3e10e41968396bdabd4fe57d86',
 'robot_controller/gripper_session.py':'a443dfa8247d9101be65e034407911a38e3a610d',
 'robot_controller/pick_place.py':'719f5bdfc8f623086811308d37047e25081bd6df',
 'robot_controller/hardware_cycle.py':'4050be61477711c57fc5f10d5629c04d513a7542',
 'app.py':'cff0cf3fc5ca75e8a69f647db828f2619635e00a',
 'AGENTS.md':'fac793483f3233e76e4e5b3cbfd9a79e37ae786b',
 'ROADMAP.md':'c667b1d029a97769cf503da7514d003cee027638',
 'PROJECT_STATE.md':'703c03a46cba836a8b8c52fdf710a4ea5e1e7934',
 'ARCHITECTURE.md':'67a086de38fe9f87592bf6d19d8e3f17e84f4bc5',
 'SYSTEM_DESCRIPTION.md':'f9830ae400ebcedea73217d34aa878f9545655cd',
 'CHANGELOG.md':'ef936ab73819680dace335c6aa15015119a50cec',
 'docs/tracking/decisions.md':'80e0de52fa2e4a125b529a78676510ade29a5c9a',
 'docs/tracking/D10_motion_gate_policy.md':'21424fe79882acea27940449fa42d7f489b2f88e',
 'docs/tracking/development_assets.md':'56f118afbabf9b901a4ce3358a986e75150e714a',
}
READ_PINS={
 'robot_controller/ur3e_driver.py':'ea2fe2feb648d0f0647b86a3022f6993a4f7d58f',
 'robot_controller/adaptive_board_test.py':'8b5d8a923232d11b7ea58f4c76d29df94b7eb2e2',
 'robot_controller/adaptive_corner_test.py':'edebf8bdc0a16fe83bc795e4e29b3a3688d4caa6',
 'robot_controller/precision_preview.py':'5e6aa3eb1657db9f991aabbc17b294485c414cf0',
 'robot_controller/cycle_preflight.py':'0953ae6b1b135ec475fbe1c7ea496324477cb181',
 'robot_controller/live_grasp_evidence.py':'5428a8393daee8d43514f769658a1611a2783f91',
 'robot_controller/grasp_verification.py':'ae6d4a33341a63b398b2369d089c44151b43dc1c',
 'susgrip_control/controller.py':'e217b8e6a8f08374978ca657f2402d1cd7e06f27',
 'robot_controller/system_status.py':'25c618f4a43d862c3357bc18d0b8caec14e7cf47',
 'public/js/dashboard.js':'e3b4444757095c928e92ee96cac6e4d252e11a54',
 'server/game_manager.js':'bae7cff227c379094504d4ffc1d5e310048272f5',
}
HISTORY='docs/tracking/history/T10_11/README.md'
NOTE='## T10.11 — Connection-neutral empty-tool task checks (candidate; 06/12/2026)\n- Base GitHub main `aacd8361ed150d21ceb1e6a497f7419594d32d40` (T10.10); last accepted whole ticket T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`. C02/C03/C08/C10/C11; D10/B02/B05, D13. Remove `blocks_arm`/`arm_blocked` connection-as-ownership policy and redundant release-arm UI. Empty-tool tasks retain the existing explicit route/empty-tool supervision confirmation. For connected hardware, check live verified normal-mode ready, not moving/emergency/fault, object code NONE, finite position and no unresolved command. NONE is an indication, not proof of empty geometry. No additional checkbox. For unconnected/simulation mode preserve existing empty-tool supervision and reject uncertain/pending state; no new authority. Native planning remains diagnostic only, not motion permission. Remove duplicate connection check from prepare; the native planner performs the state check. Gripper disconnect retains existing confirmation and stationary check; no longer described as granting arm rights.\n- Gripper cached-state updates use their own short state lock, not the coordinated-work lock. Device-local operation locks, the physical coordination work_lock, stationary checks, cancellation, exact route checks, existing commissioned-route evidence, and stop/fault behavior remain. Do not remove task exclusion while there are independently callable hardware paths; sequential application calls alone do not prevent concurrent entry. No simultaneous physical execution enabled. B02 revised only at the above checked task boundaries; physical acceptance remains open. No changes to motion, TCP, Home, calibration, device settings, game protocol or game run stub; R01/T12 remain open. Excel STALE.\n- 26/26 focused offline tests pass (22 state/feedback and preserved coordination cases; 4 source/anchor/rollback-manifest checks). Full resource_manager.py, gripper_session.py and unchanged ur3e_driver.py reconstructed and verified against exact current GitHub blobs. App edit anchors and residual references checked against current GitHub; no full app execution. No full matching Development Assets, Windows/Gradio/runtime or real hardware validation. GitHub connector verified current HEAD and blobs; direct terminal clone unavailable. Full-file compile and exact anchor validation at local apply; no auto commit/push or stable claim.'

def rep(s,old,new,n=1):
    if s.count(old)!=n: raise ValueError('Unexpected anchor count '+str(s.count(old))+': '+repr(old[:120]))
    return s.replace(old,new)


def transform(rel,s):
    if rel=='robot_controller/resource_manager.py':
        s=rep(s,"\n    @property\n    def blocks_arm(self):\n        return self.uncertain or (self.config is not None and self.config[0] == 'hardware')\n",'')
        s=rep(s,'with self.work_lock, self._state_lock:', 'with self._state_lock:',6)
        return s
    if rel=='robot_controller/gripper_session.py':
        s=rep(s,'from threading import Event, Lock, Thread','import math\nfrom threading import Event, Lock, Thread')
        s=rep(s,'''    def blocks_arm(self):
        with self.lock:
            return self.resources.gripper_state().blocks_arm''','''    def require_empty_idle_feedback(self):
        """Task preflight only; NONE is an indication, not physical proof of an empty tool.

        A caller executing an empty-tool route must retain the coordinated-work
        exclusion and existing supervised physical empty-tool/route confirmation.
        This read-only check never grants motion authority or clears uncertainty.
        """
        with try_work(self.lock):
            state = self.resources.gripper_state()
            if state.uncertain or state.command_pending:
                raise RuntimeError('SUSGRIP: kết quả lệnh trước chưa xác định.')
            if self.busy:
                raise RuntimeError('BUSY: SUSGRIP đang thực hiện tác vụ.')
            if state.config is None:
                if self.driver is not None:
                    raise RuntimeError('SUSGRIP: dữ liệu kết nối không nhất quán.')
                return  # Existing supervised empty-tool route when no app connection.
            if state.config[0] == 'simulation':
                return  # Simulation is not evidence about the real tool.
            if state.config[0] != 'hardware':
                raise RuntimeError('SUSGRIP: chế độ không hợp lệ.')
            info = self.inspect()
            status = info['status']
            if not (info['verified'] is True and info['normal_mode'] is True
                    and status['ready'] is True and status['moving'] is False
                    and status['emcy'] is False and status['error'] == 0):
                raise RuntimeError('SUSGRIP: chưa đứng yên hoặc có lỗi.')
            if (status['object_code'] != 0 or status['object_state'] != 'NONE'
                    or not math.isfinite(status['position_mm'])):
                raise RuntimeError('SUSGRIP: phản hồi chưa phù hợp với tuyến tay gắp rỗng.')''')
        s=rep(s,", 'arm_blocked':self.blocks_arm()",'')
        s=rep(s,"                report['arm_blocked'] = self.blocks_arm()\n",'')
        s=rep(s,'self.driver is None and self.config is None and not self.blocks_arm()', 'self.driver is None and self.config is None and not self.uncertain and not self.resources.gripper_state().command_pending')
        s=rep(s,", 'arm_blocked':False",'',2)
        s=rep(s,'Chỉ trả quyền điều khiển cánh tay khi đã kiểm tra tay gắp rỗng, đứng yên và không lỗi.', 'Chỉ ngắt kết nối khi đã kiểm tra tay gắp rỗng, đứng yên và không lỗi.')
        return s
    if rel=='robot_controller/pick_place.py':
        s=rep(s,'to robot/gripper. Existing preview connection guard remains in force.', 'to robot/gripper. Check device feedback; the preview grants no motion authority.')
        s=rep(s,"        if self.grip.blocks_arm(): raise ValueError('Ngắt phiên tay gắp thật sau khi đã xác nhận rỗng trước khi lập tuyến.')", '        self.grip.require_empty_idle_feedback()')
        return s
    if rel=='robot_controller/hardware_cycle.py':
        s=rep(s,"        Native planner's existing gripper-disconnected guard remains in force.", '        Native planning checks empty-tool feedback without requiring COM disconnect.')
        s=rep(s,"            if self.pp.grip.blocks_arm():\n                raise RuntimeError('Existing planning guard: disconnect verified empty gripper before native planning')\n",'')
        return s
    if rel=='app.py':
        s=rep(s,'''        elif gripper.blocks_arm():
            result=arm_blocked_result(token)
        else:
            board_test.clear();result=corner_test.execute_reviewed(token,ok)''','''        else:
            try:
                gripper.require_empty_idle_feedback()
            except Exception as exc:
                result=empty_tool_result(token,exc)
            else:
                board_test.clear();result=corner_test.execute_reviewed(token,ok)''')
        s=rep(s,'''        elif gripper.blocks_arm():
            result=arm_blocked_result(token)
        else:
            corner_test.clear();result=board_test.execute_reviewed(token,ok)''','''        else:
            try:
                gripper.require_empty_idle_feedback()
            except Exception as exc:
                result=empty_tool_result(token,exc)
            else:
                corner_test.clear();result=board_test.execute_reviewed(token,ok)''')
        start=s.index('def arm_access_status():');end=s.index('@reject_busy_command\ndef grid_execute',start)
        if 'def arm_blocked_result(token):' not in s[start:end]: raise ValueError('Unexpected arm status section')
        s=s[:start]+'''def empty_tool_result(token,exc):
    return {'stage':'empty_tool_feedback','error':str(exc),'plan_id':token,'reached':False,'motion_command_attempted':False,'motion_accepted':False}


'''+s[end:]
        s=rep(s,",'arm_blocked':gripper.blocks_arm()",'')
        start=s.index('@reject_busy_command\ndef release_arm_access(');end=s.index('def grasp_summary(data):',start)
        s=s[:start]+s[end:]
        s=rep(s,'        if gripper.blocks_arm():return "Ngắt phiên tay gắp độc lập sau khi xác nhận rỗng.",{}','''        try:
            gripper.require_empty_idle_feedback()
        except Exception as exc:
            return str(exc),{'error':str(exc),'motion_command_attempted':False}''')
        s=rep(s,'            arm_access=gr.Markdown(arm_access_status(),elem_id="arm-access-status")\n            demo.load(arm_access_status,None,arm_access)\n','')
        s=rep(s,'''                        with gr.Accordion("Trả quyền cánh tay sau khi thử tay gắp",open=False):
                            release_empty=gr.Checkbox(value=False,label="Tay gắp thật rỗng, đứng yên, đã kiểm tra trực tiếp")
                            release_arm=gr.Button("Ngắt phiên COM / trả quyền cánh tay")
                            release_note=gr.Markdown("Chỉ cần dùng nếu phiên tay gắp thật đang khóa cánh tay.")
''','')
        s=rep(s,'Trong phiên tay gắp thật, nút chạy cánh tay bị chặn ở backend; ngắt phiên khi tay gắp rỗng, đứng yên.', 'Không cần ngắt COM để chạy tuyến tay gắp rỗng; kiểm tra phản hồi tay gắp và xác nhận tuyến trước khi thực hiện.')
        s=rep(s,'.then(arm_access_status,None,arm_access)','')
        s=rep(s,"grip_outputs,queue=False).success(arm_access_status,None,arm_access)\n", "grip_outputs,queue=False)\n",2)
        s=rep(s,"grip_outputs,queue=False).success(arm_access_status,None,arm_access).then(lambda:False,None,grip_empty)", "grip_outputs,queue=False).success(lambda:False,None,grip_empty)")
        s=rep(s,'                        release_arm.click(release_arm_access,release_empty,[release_note,*grip_outputs,release_empty,grip_empty,grip_ok,arm_access],queue=False)\n','')
        s=rep(s,'.success(arm_access_status,None,arm_access).then(reset_grid', '.success(reset_grid')
        for token in ('blocks_arm','arm_blocked','arm_access_status','release_arm_access','release_empty','release_note','arm_access'):
            if token in s: raise ValueError('Stale UI policy: '+token)
        return s
    if rel not in PINS or not rel.endswith('.md'): raise ValueError('Unexpected target '+rel)
    return s.rstrip('\n')+'\n\n'+NOTE+'\n'

def git_blob(raw):
    return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()


def verify(raw,expected):
    if expected is None or (git_blob(raw)!=expected and git_blob(raw.replace(b'\r\n',b'\n'))!=expected):
        raise ValueError('Git blob differs: expected '+str(expected)+', actual '+git_blob(raw))


def atomic(path,raw):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(dir=path.parent,prefix='.t1011-')
    try:
        with os.fdopen(fd,'wb') as f: f.write(raw)
        os.replace(name,path)
    finally:
        if os.path.exists(name): os.unlink(name)


def preflight(root):
    head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()
    if head!=BASE: raise ValueError('Wrong HEAD: '+head+'; expected '+BASE)
    dirty=subprocess.check_output(['git','status','--porcelain','--untracked-files=no'],cwd=root,text=True)
    if dirty: print('Tracked local changes (pinned targets must match; unrelated files retained):\n'+dirty)
    for rel,expected in {**PINS,**READ_PINS}.items():
        try: verify((root/rel).read_bytes(),expected)
        except Exception as e: raise ValueError(rel+': '+str(e)) from e
    if (root/HISTORY).exists(): raise ValueError('History path already exists: '+HISTORY)
    originals={rel:(root/rel).read_bytes() for rel in PINS}
    changes={}
    for rel,raw in originals.items():
        new=transform(rel,raw.decode('utf-8').replace('\r\n','\n'))
        if rel.endswith('.py'): compile(new,rel,'exec')
        if b'\r\n' in raw: new=new.replace('\n','\r\n')
        changes[rel]=new.encode('utf-8')
    changes[HISTORY]=('# T10.11 candidate\n\n'+NOTE+'\n').encode('utf-8')
    return originals,changes


def apply(root,backup):
    originals,changes=preflight(root)
    if backup.exists(): raise ValueError('Backup already exists: '+str(backup))
    backup.mkdir(parents=True)
    for rel,raw in originals.items(): atomic(backup/'original'/rel,raw)
    manifest={rel:{'before':git_blob(originals[rel]) if rel in originals else None,'after':git_blob(raw)} for rel,raw in changes.items()}
    atomic(backup/'manifest.json',json.dumps(manifest,indent=2).encode())
    written=[]
    try:
        for rel,raw in changes.items(): atomic(root/rel,raw); written.append(rel)
    except BaseException:
        for rel in reversed(written):
            if rel in originals: atomic(root/rel,originals[rel])
            else: (root/rel).unlink()
        raise
    print('Applied connection-neutral task checks. Existing physical coordination and route guards retained. Backup:',backup)


def rollback(root,backup):
    m=json.loads((backup/'manifest.json').read_text())
    if set(m)!=set(PINS)|{HISTORY}: raise ValueError('Unexpected backup manifest paths')
    current={}; originals={}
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
    print('Rollback complete; backup retained:',backup)


if __name__=='__main__':
    root=Path(__file__).resolve().parents[1]
    backup=root/'_update'/'backup_T10_11'
    try:
        args=sys.argv[1:]
        if args==['--check']: preflight(root); print('Preflight OK; no project file changed.')
        elif args==['--rollback']: rollback(root,backup)
        elif not args: apply(root,backup)
        else: raise ValueError('Use --check, --rollback, or no argument')
    except Exception as e:
        print('STOP:',e,file=sys.stderr);sys.exit(1)

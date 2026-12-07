from pathlib import Path
import argparse, hashlib, json, os, subprocess, tempfile
BASE='9ed3f749a095d948eb136f88a9efcde363f8c281'
BLOBS={
 'pick_place/fixed_pick_place_cycle.py':'b1dc8b0161b654fe7d3a3cfaa92e271c7b9339f4',
 'vision/runtime.py':'6c5de45c3ddd3991b26a5850a6e2937c103a023a',
 'game_bridge/supervised_game.py':'a711ce815075b80f20f45449997c935d15ae8657',
 'system/runtime.py':'6b7bd6acee0d0b5d313a2d6a1db0ea3957abf485',
 'PROJECT_STATE.md':'ca914042f9c4f65ba48d183860a322117e1dfd20',
}
BLOBS.update({'ROADMAP.md':'82885def57d9c348d76c43d6067e503813aaa0cf',
 'ARCHITECTURE.md':'2ade037b22d49d2a8dd18329cf3ee608e4884dd7',
 'SYSTEM_DESCRIPTION.md':'94a1ebe33f343d434b26a43980d00e19217a7f57',
 'docs/tracking/decisions.md':'7984461ddf404a90955e686e3f9d488fd57229ae',
 'CHANGELOG.md':'727bde602f6efa862ec9b7c50f6ce40a31443363',
 'ui/workbench.py':'9330bb47a63845dae0b10260dec7d0e92853dd6b',
 'server/game_manager.js':'f01515932e7909ba907cd21cc3cb839cc7b2bb03',
 'motion/motion_cycle.py':'8c13fc96eeb476acff74a696fce137931a969212',
 'config/grasp_profile_defaults.json':'485b73e97c3f2c0c7dce651a26b022780e0abb0e'})
READ_ONLY={
 'board/base_registration.py':'54cd23bd3afae5e1c66ee9d7baf64f0456dce5ba',
 'board/piece_spec.py':'f704ba913b45bd214185458f18dcecf5f65047bc',
 'path_plan/phase_geometry.py':'011861556a8b1ab8534bc53a808e6f3cb2732f30',
 'path_plan/precision_model.py':'3649ec6e442338088926071bcc93f9aa2d9059da',
 'path_plan/route_plan.py':'ff7c2566f65f6dfe7c0a9bb9f8c6e9eb4c8b4089',
 'game_bridge/game_cycle.py':'7ebdd2b1c3cfe736fed1178bb4afa81df9a43d3d',
 'system/task_coordination.py':'0d9b71d82996c7c69acb33375dbcc7e7eb516571',
}

def one(s,a,b):
    if s.count(a)!=1: raise ValueError(f'Expected unique anchor, got {s.count(a)}: {a[:130]!r}')
    return s.replace(a,b,1)

def span(s,a,b,replacement):
    if s.count(a)!=1 or s.count(b)!=1: raise ValueError('Ambiguous section: '+a)
    start=s.index(a); end=s.index(b,start)
    return s[:start]+replacement+s[end:]

SCENE='''    def _scene(self, src, dst, after=None, *, expected_board=None):
        """One physical observation: ONNX identities, YOLO positions, same RGB frame.

        No motion authority. Never use the logical board as measured occupancy.
        """
        if src not in CELLS or dst not in CELLS or src == dst:
            raise ValueError('Nguồn và đích phải là hai ô khác nhau.')
        result = self.snapshot_provider(src, dst, after=after)
        if not isinstance(result, dict):
            raise ValueError('Thiếu kết quả quan sát bàn thật.')
        if result.get('error') or result.get('mapping_blocked'):
            raise ValueError(str(result.get('error') or result.get('mapping_blocked')))
        stamp = float(result['captured_monotonic'])
        if not math.isfinite(stamp) or not 0 <= time.monotonic()-stamp <= 5.0 or (after is not None and stamp <= after):
            raise ValueError('Ảnh bàn cờ đã cũ hoặc không thuộc thời điểm yêu cầu.')
        board = result['board']
        valid_codes = {f'{side}_{piece}' for side in 'rb' for piece in 'kanbrcp'}
        if not isinstance(board,list) or len(board)!=10 or any(not isinstance(row,list) or len(row)!=9 for row in board):
            raise ValueError('ONNX chưa trả đủ 90 ô.')
        logical = {}
        for r,row in enumerate(board):
            for c,piece in enumerate(row):
                if piece is not None:
                    if not isinstance(piece,str) or piece not in valid_codes:
                        raise ValueError('ONNX còn ô chưa xác định.')
                    logical[f'{chr(65+r)}{c}']=piece
        if expected_board is not None and board != expected_board:
            raise ValueError('Bàn quan sát không khớp trạng thái nhiệm vụ game.')
        if result.get('unassigned'):
            raise ValueError('Có quân YOLO chưa ánh xạ được vào bàn.')
        rows = {}
        for item in result['candidates']:
            cell = item['cell']
            if cell not in CELLS or cell in rows or item.get('ambiguous'):
                raise ValueError('Tâm quân YOLO chưa xác định duy nhất: '+str(cell))
            xyz = np.asarray(item['reference_xyz_mm'],dtype=float)
            if xyz.shape != (3,) or not np.isfinite(xyz).all():
                raise ValueError('Tọa độ tâm quân không hợp lệ.')
            if cell not in logical:
                raise ValueError('YOLO phát hiện quân ở ô ONNX báo rỗng: '+cell)
            # ONNX owns identity; YOLO owns position. The mapped XY is an estimate,
            # not a measured grasp point or a validated 3-D pose.
            rows[cell]=(logical[cell],xyz[:2].tolist())
        if set(rows)!=set(logical):
            raise ValueError('ONNX và YOLO chưa thống nhất vị trí quân.')
        if src not in rows or dst in rows:
            raise ValueError('Nguồn chưa có quân hoặc đích không rỗng.')
        return rows,stamp

    def execution_status(self):
        # Availability means an actual independent assessment callable is bound;
        # it is NOT permission for any particular route. None is the shipped base.
        available = callable(self.physical_assessor)
        return {'available': available, 'reason': None if available else
                'Chưa có bộ xác minh vật lý tuyến mang quân và quét ngón kẹp.'}

    def execute_game(self, src, dst, *, command, confirmed, cancelled, progress):
        """Game caller passes only the task; measured grip settings belong here."""
        data=json.loads((self.registration.root/'config/grasp_profile_defaults.json').read_text(encoding='utf-8'))['game_cycle']
        return self.execute(src,dst,confirmed=confirmed,params=data['parameters'],cancelled=cancelled,
                            expected_board=command['beforeBoard'],expected_after=command['expectedBoard'],
                            device_sample=data['device_sample'],progress=progress)

    def _geometry_diagnostics(self, plan, rows, params):
        """Reuse the existing phase model and operator-measured piece dimensions."""
        from board.piece_spec import PIECE_DIAMETER_MM, PIECE_HEIGHT_MM
        from path_plan.precision_model import Piece
        from path_plan.phase_geometry import diagnose_phase
        src,dst=plan['source'],plan['destination']
        pieces=[Piece(cell,tuple(float(v)/1000 for v in item[1]),PIECE_DIAMETER_MM/2000,PIECE_HEIGHT_MM/1000)
                for cell,item in rows.items()]
        held=next(p for p in pieces if p.cell==src)
        legs={leg['name']:leg for leg in plan['legs']}
        pick=legs['lower_pick']['target_m_rad']; place=legs['lower_place']['target_m_rad']
        return {leg['name']:diagnose_phase(leg,work_z_mm=plan['work_z_mm'],pieces=pieces,held=held,
                pick=pick,place=place,src=src,dst=dst,open_mm=params['open_mm'],
                observed_grasp_mm=params['hold_mm'],observed_release_mm=params['release_mm'],
                grasp_q=legs['lower_pick']['target_q_rad']) for leg in plan['legs']}

    def prepare(self, src, dst, *, params, expected_board=None):
        """Full data/native/estimated-geometry preparation; no moveJ/L or gripper write.

        Uses the existing RTDE native planner (opens its normal control session).
        Never returns an execution permit. No preview is required for a real task.
        """
        with self._admit():
            params=grip_parameters(**params)
            reference=self.registration.reference_geometry()
            rows,stamp=self._scene(src,dst,expected_board=expected_board)
            _,plan=self._plan(src,dst)
            if plan['board_reference']!=reference:
                raise RuntimeError('Ánh xạ bàn thay đổi trong lúc chuẩn bị.')
            geometry=self._geometry_diagnostics(plan,rows,params)
            # Preserve the original scene and route for diagnostics; no synthetic approval.
            return {'stage':'prepared_diagnostic','route':plan,'scene':rows,
                    'captured_monotonic':stamp,'grip_parameters':params,'geometry':geometry,
                    'motion_authorized':False,'real_collision_validated':False,
                    'motion_command_attempted':False,'gripper_command_attempted':False,
                    'execution':self.execution_status()}

'''

def cycle(s):
    s=span(s,'    def _scene(self, src, dst, after=None):\n','    def _plan(self, src, dst):\n',SCENE)
    s=one(s,'        self.snapshot_provider = snapshot_provider\n', '        self.snapshot_provider = snapshot_provider\n        self.physical_assessor = physical_assessor\n')
    s=one(s,'                # Fail before opening RTDE or reading/writing SUSGRIP on this base.\n                # _scene is unavailable until real observation and physical assessment are integrated.', '                # Acquire the real scene first; without the existing physical assessment provider,\n                # stop before opening RTDE or writing to either device.')
    s=one(s,'def execute(self, src, dst, *,confirmed, params, cancelled=lambda:False):',
            'def execute(self, src, dst, *,confirmed, params, cancelled=lambda:False, expected_board=None, expected_after=None, device_sample=None, progress=lambda phase:None):')
    s=one(s,'                rows,stamp=self._scene(src,dst)\n', """                rows,stamp=self._scene(src,dst,expected_board=expected_board)
                log['observed_scene']=rows
                log['captured_monotonic']=stamp
                if not self.execution_status()['available']:
                    raise RuntimeError(self.execution_status()['reason'])
                if confirmed is not True:
                    raise RuntimeError('Phiên làm việc chưa xác nhận quyền sử dụng thiết bị.')
""")
    s=one(s,"                info,baseline=self._grip_read(config)\n", """                info,baseline=self._grip_read(config)
                if device_sample is not None and any(baseline[k]!=v for k,v in device_sample.items()):
                    raise RuntimeError('Phiên SUSGRIP không khớp thông số mẫu đã đo.')
""")
    s=one(s,"                bound=route_checksum(context);", """                context['geometry_diagnostics']=self._geometry_diagnostics(plan,rows,params)
                bound=route_checksum(context)
                # Existing T10.19 assessor contract. Diagnostic data never substitutes for it.
                review=self.physical_assessor(deepcopy(context))
                if (getattr(review,'route_digest',None)!=bound or
                        not callable(getattr(review,'check_environment',None)) or
                        not callable(getattr(review,'verify_feedback',None))):
                    raise RuntimeError('Không có kết quả xác minh vật lý gắn với tuyến hiện tại.')
                log['geometry_diagnostics']=context['geometry_diagnostics']""")
    s=one(s,"                def verify(phase,held,feedback):\n                    self._feedback(feedback,params,held)","""                def environment(phase):
                    guard(phase)
                    if review.check_environment(phase) is not True:
                        raise RuntimeError('Điều kiện vật lý không còn phù hợp: '+phase)
                def verify(phase,held,feedback):
                    self._feedback(feedback,params,held)
                    if review.verify_feedback(phase,deepcopy(feedback)) is not True:
                        raise RuntimeError('Phản hồi vật lý không đạt: '+phase)""")
    s=one(s,'                    guard(name);self._grip_read(config,baseline)','                    environment(name);self._grip_read(config,baseline)')
    s=one(s,'                    guard(leg.name);feedback,_=self._grip_read(config,baseline);verify(leg.name,held,feedback)','                    environment(leg.name);feedback,_=self._grip_read(config,baseline);verify(leg.name,held,feedback)')
    s=one(s,'lambda:guard(leg.name),joint_speed=', 'lambda:environment(leg.name),joint_speed=')
    s=one(s,'arrival_check=cycle_arrived)',"arrival_check=cycle_arrived,on_accepted=lambda name:progress('MOTION_STARTED' if name==NAMES[0] else name))")
    s=one(s,'                current,new_stamp=self._scene(src,dst)','                current,new_stamp=self._scene(src,dst,expected_board=expected_board)')
    s=one(s,"                camera=self.registration.camera_status()\n                if camera['reasons']: raise RuntimeError('; '.join(camera['reasons']))", """                if self.registration.reference_geometry()!=scene_reference or robot_config(self.registration.root)!=plan['robot_config'] or list(planning_settings(self.registration.root))!=plan['planning_settings'] or not np.array_equal(home_q(self.registration.root),home):
                    raise RuntimeError('Cấu hình/tọa độ thay đổi trong lúc chuẩn bị.')
                environment('initial')""")
    s=one(s,'final,_=self._scene(dst,src,after=after)','final,_=self._scene(dst,src,after=after,expected_board=expected_after)')
    return s

def vision(s):
    return one(s,'            result = self._read_piece_occupancy(src, dst)\n            if not self.vision_service.valid(item):', '''            # Classify the same frame using the saved board order (including 180° alignment).
            # YOLO provides positions; ONNX provides identities. No device command.
            _,_,board = self.onnx.classify(frame,np.asarray(self.fixed.data['corners'],dtype=float))
            result = self._read_piece_occupancy(src, dst)
            result['board'] = board
            if not self.vision_service.valid(item):''')

def bridge(s):
    s=one(s,"PROTOCOL = 'game-server-cycle-v3'", "PROTOCOL = 'game-server-cycle-v4'")
    s=one(s,'def __init__(self, url, task_lock, *, status_provider):','def __init__(self, url, task_lock, *, status_provider, cycle=None):')
    s=one(s,'        self.status_provider = status_provider\n','        self.status_provider = status_provider\n        self.cycle = cycle\n        self._disarm_requested = None\n')
    s=span(s,'    def execution_status(self):\n','    def readiness(self):\n','''    def execution_status(self):
        if self.cycle is None:
            return {'available':False,'reason':EXECUTOR_UNAVAILABLE}
        return self.cycle.execution_status()

    def _task_worker(self, ws, serial, command, source, destination):
        task_id,revision=command['taskId'],command['revision']
        result=None; error=None; owned=False
        def progress(phase):
            with self.lock:
                if self.ws is ws and self.serial==serial and not self.cancel.is_set():
                    self.send({'type':'ROBOT_STATUS','taskId':task_id,'revision':revision,'phase':phase})
        try:
            owned=self.task_lock.acquire(blocking=False)
            if not owned: raise RuntimeError('Tài nguyên vật lý đang bận; không xếp hàng.')
            with self.lock:
                if self.ws is not ws or self.serial!=serial or not self.armed or self.cancel.is_set():
                    raise RuntimeError('Phiên game đã bị hủy.')
                confirmed=self.armed
            progress('COMMAND_ACCEPTED');progress('PLANNING')
            result=self.cycle.execute_game(source,destination,command=command,confirmed=confirmed,
                                           cancelled=self.cancel.is_set,progress=progress)
            if not isinstance(result,dict) or result.get('completed') is not True or result.get('home_reached') is not True:
                raise RuntimeError(result.get('error','Chu trình chưa hoàn thành.') if isinstance(result,dict) else 'Không nhận được kết quả chu trình.')
            if self.cancel.is_set(): raise RuntimeError('Nhiệm vụ đã hủy; cần xác minh trạng thái thật.')
        except BaseException as exc:
            error=str(exc) or type(exc).__name__
        finally:
            if owned: self.task_lock.release()
            with self.lock:
                self._active=False
                if error or self.cancel.is_set():
                    self._revoke_locked()
                    error=error or 'Nhiệm vụ đã hủy.'
                if self.ws is ws and self.serial==serial:
                    if error:
                        self.send({'type':'ROBOT_EXECUTION_FAILED','taskId':task_id,'revision':revision,
                                   'status':'FAILED','reason':error,'message':error})
                    else:
                        self.send({'type':'ROBOT_EXECUTION_DONE','taskId':task_id,'revision':revision,
                                   'status':'SUCCESS','cycleCompleted':result['completed'],'homeReached':result['home_reached']})
                if self._disarm_requested and not self.armed:
                    requested_ws,requested_serial=self._disarm_requested
                    self._disarm_requested=None
                    if self.ws is requested_ws and self.serial==requested_serial:
                        self.send({'type':'ROBOT_DISARMED','armed':False,'message':'Quyền game đã hủy; kiểm tra kết quả tác vụ nếu có lỗi.'})

''')
    s=one(s,"'backend':'game server / execution unavailable'", "'backend':'fixed_pick_place_cycle'")
    s=one(s,"[*(report.get('reasons') or []), execution['reason']]", "[*(report.get('reasons') or []), *([execution['reason']] if execution['reason'] else [])]")
    s=span(s,"            elif kind == 'ARM_ROBOT_CONTROLLER':\n", "            elif kind == 'STOP_ROBOT_MOTION':",'''            elif kind == 'ARM_ROBOT_CONTROLLER':
                report=self.status_provider()
                with self.lock:
                    if self.ws is not ws: return
                    status=self.execution_status()
                    if not status['available'] or self.active or self.task_lock.active or not report or report.get('ready') is not True:
                        reason=status['reason'] or '; '.join((report or {}).get('reasons') or []) or 'Thiết bị chưa sẵn sàng.'
                        self.send({'type':'ROBOT_ARM_FAILED','message':reason})
                        return
                    self.cancel.clear();self._armed=True
                    self.send({'type':'ROBOT_ARMED','armed':self.armed,'robot_ip':report.get('robot_ip')})
''')
    s=one(s,"                    # No live executor on this base; no physical stop is claimed.","                    # Cancellation reaches the executing cycle; do not claim physical stop here.")
    s=one(s,"                    if not self.active:\n                        self.send({'type':'ROBOT_DISARMED','armed':False,'message':'Không có chu trình đang chạy; quyền game đã hủy.'})", """                    if self.active:
                        self._disarm_requested=(ws,self.serial)
                    else:
                        self.send({'type':'ROBOT_DISARMED','armed':False,'message':'Không có chu trình đang chạy; quyền game đã hủy.'})""")
    s=span(s,"            elif kind == 'ROBOT_EXECUTE_MOVE':\n", "        except Exception as exc:\n            with self.lock:",'''            elif kind == 'ROBOT_EXECUTE_MOVE':
                with self.lock:
                    if self.ws is not ws: return
                    try:
                        state=self.state if isinstance(self.state,dict) else {}
                        src,dst=decode_move(data,state.get('board'),state.get('revision'))
                        if data.get('beforeBoard')!=state.get('board'):
                            raise ValueError('Before-board mismatch')
                        status=self.execution_status()
                        if not status['available']: raise RuntimeError(status['reason'])
                        if not self.armed or self.active or self.cancel.is_set():
                            raise RuntimeError('Phiên chưa ARM hoặc còn tác vụ chưa kết thúc.')
                    except (TypeError,ValueError,RuntimeError) as exc:
                        self.send({'type':'ROBOT_EXECUTION_FAILED','taskId':data.get('taskId'),
                                   'revision':data.get('revision'),'status':'FAILED','reason':str(exc) or type(exc).__name__,'message':str(exc) or type(exc).__name__})
                        return
                    self._active=True
                    try:
                        threading.Thread(target=self._task_worker,args=(ws,self.serial,deepcopy(data),src,dst),
                                         name='game-pick-place',daemon=True).start()
                    except BaseException:
                        self._active=False;self._revoke_locked();raise
''')
    return s

def runtime(s):
    return one(s,'SupervisedGameBridge(url, self.task_lock, status_provider=self.system_status.collect)', 'SupervisedGameBridge(url, self.task_lock, status_provider=self.system_status.collect, cycle=self.fixed_cycle)')

def workbench(s):
    s=one(s,'    def preview_fixed_cycle(src, dst):','    def preview_fixed_cycle(src, dst, op, cl, hold, release):')
    s=one(s,"                report = fixed_cycle.preview(src, dst)\n            return '**Đã lập tuyến native; không gửi lệnh chuyển động.**', report","""                if all(value is None for value in (op,cl,hold,release)):
                    report = fixed_cycle.preview(src, dst)
                else:
                    report = fixed_cycle.prepare(src,dst,params=dict(open_mm=op,close_mm=cl,hold_mm=hold,release_mm=release))
            return '**Đã chuẩn bị chẩn đoán; không gửi lệnh chuyển động.**', report""")
    s=one(s,'fixed_preview.click(preview_fixed_cycle,[fixed_src,fixed_dst],','fixed_preview.click(preview_fixed_cycle,[fixed_src,fixed_dst,fixed_open,fixed_close,fixed_hold,fixed_release],')
    return s

def manager(s):
    s=one(s,"const HARDWARE_PROTOCOL = 'game-server-cycle-v3';", "const HARDWARE_PROTOCOL = 'game-server-cycle-v4';")
    s=one(s,"    // Retain the existing independent position-evidence requirement until Vision supplies an equivalent contract.\n    return this.hardwareBoardMatches(board) && this.latestVisionYolo === true;", "    // v4: the physical cycle owns same-frame ONNX/YOLO checks before and after motion.\n    // Server owns independent fresh stable logical-board verification after DONE.\n    return this.hardwareBoardMatches(board);")
    s=one(s,'snapshot camera / YOLO chưa khớp bàn cờ trên dashboard.', 'snapshot camera chưa khớp bàn cờ trên dashboard.')
    s=one(s,'Cần snapshot đủ 90 ô và YOLO khớp bàn trước khi gửi task.', 'Cần snapshot ổn định đủ 90 ô khớp bàn trước khi gửi task.')
    s=one(s,"    if (!this.robotClientReady && this.executionMode === 'hardware') {", """    // The completed physical task is waiting for post-task camera evidence, not a new motion permit.
    if (this.executionMode === 'hardware' && this.pendingRobotMove?.robotDone && this.state.gameStatus === 'VERIFYING') {
      this.broadcast({ type: 'ROBOT_READY', ...this.robotHealth });
      this.emitState(); return;
    }
    if (!this.robotClientReady && this.executionMode === 'hardware') {""")
    return s

def motion(s):
    s=one(s,'pose_check=None,arrival_check=None):','pose_check=None,arrival_check=None,on_accepted=None):')
    s=one(s,"            record['accepted']=True;log['motion_accepted']=True", "            record['accepted']=True;log['motion_accepted']=True\n            if on_accepted is not None: on_accepted(leg.name)")
    return s

def config(s):
    data=json.loads(s)
    # Recorded E4 sample on GitHub. Do not modify legacy experimental defaults or grant motion.
    data['game_cycle']={'parameters':{'open_mm':40,'close_mm':33,'hold_mm':36,'release_mm':39},
                        'device_sample':{'connection':['hardware','COM3',2,115200],'firmware':[2,4,6,2026,5],
                                         'offset_mm':0,'speed_mm_s':120,'force_percent':30},
                        'source':'calibration_v7/pick_place/taught.json, 2026-12-04 E4 measured sample; not route approval'}
    return json.dumps(data,ensure_ascii=False,indent=2)+'\n'

TRANS={'pick_place/fixed_pick_place_cycle.py':cycle,'vision/runtime.py':vision,'game_bridge/supervised_game.py':bridge,'system/runtime.py':runtime,'ui/workbench.py':workbench,'server/game_manager.js':manager,'motion/motion_cycle.py':motion,'config/grasp_profile_defaults.json':config}
NOTE='''\n\n## Stage 3 — Physical cycle software handoff (candidate; hardware unavailable)\n- Base main `9ed3f749a095d948eb136f88a9efcde363f8c281`; last whole-ticket accepted T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`. C08/C09/C10/C11, D10/D11, R01/T12 remain open. Operator confirms existing geometry model; reuse it and measured 36 x 10 mm piece spec without claiming physical clearance, jaw sweep, grasp transform or safety-rated validation.\n- Vision same-frame saved-order ONNX identity and YOLO mapped occupancy. Cycle validates complete observed board, unique mapped pieces, timestamp, source/empty destination, expected logical board for game. Existing phase geometry diagnostic uses real observations; existing Workbench preview uses it when all four grip inputs supplied, all blank retains native-only preview. Native planning uses RTDE control session as before, no moveJ/L or gripper writes in preview. No preview prerequisite. Existing config stores game grip sample 40/33/36/39 mm from GitHub taught.json, with recorded device settings compared to actual session; legacy experimental defaults preserved. No new approval flag.\n- Game Bridge binds actual cycle, dispatches noncapture tasks on dedicated worker with exclusive physical task lock, cancellation, session/revision checks and actual completed/Home result; unavailable assessor is reported by cycle and blocks ARM. Protocol v4 moves independent ONNX/YOLO position checks to cycle before/after; server still independently verifies fresh stable board after DONE, no synthetic yoloVerified or READY. Physical assessor callable restores existing T10.19 route_digest/check_environment/verify_feedback interface (not a new approval layer). Runtime ships with no actual assessor, so **real game remains unavailable**, including manual execute. No fabricated assessment. No device commands until actual assessment bound to route and checked before actuation. Preserve 7 UR3e legs/3 gripper operations, real dynamic fault checks and stop behavior; no camera per leg, no reapproval UI. No automatic recovery. Physical parameters unchanged.\n- Local updater exact HEAD/blob, syntax checks, backup/rollback. 18/18 focused offline fixture tests (scene, worker, measured-parameter config); full repo clone unavailable (terminal DNS), full integrated Windows/SDK/robot tests not performed. Candidate, no automatic commit/push, no acceptance.\n'''

def blob(b): return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def git(root,*args): return subprocess.check_output(['git','-C',str(root),*args])
def atomic(path,b):
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.stage3-')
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
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path.cwd());p.add_argument('--check',action='store_true');p.add_argument('--apply',action='store_true');p.add_argument('--rollback',action='store_true');a=p.parse_args();root=a.root.resolve();backup=root.parent/(root.name+'__stage3_backup_9ed3f74')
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

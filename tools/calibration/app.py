"""Standalone calibration launcher; importing this module does not start devices."""

def main():
    """Explicit local calibration workbench. Never starts the game or a pick/place cycle.
    Launch with start_calibration.bat; close runtime and other device clients first.
    """
    import atexit
    import inspect
    import json
    import math
    import os
    import threading
    import time
    from pathlib import Path
    from contextlib import contextmanager, nullcontext

    ROOT = Path(__file__).resolve().parents[2]

    import gradio as gr
    import cv2
    import numpy as np
    from dotenv import load_dotenv
    from system.project_config import camera_config, camera_intrinsics, robot_config, home_q, susgrip_connection, DEFAULT_SUSGRIP_CONNECTION
    from camera.fixed_camera import CELLS, FIT, CHECK, CORNERS, grid_pixels, matrix, atomic_json
    from camera.service import VisionService
    from camera.realsense_camera import RealSenseCamera
    from vision.worker import LatestWorker
    from tools.calibration.camera import CalibrationCamera as FixedCamera
    from vision.runtime import OnnxRecognizer
    from tools.calibration.registration import CalibrationRegistration as BaseRegistration
    from tools.calibration.pendant_preview import MAPPINGS
    from board.project_datum import reference_z_mm
    from vision.a0_focus import highlight_a0
    from camera.dashboard_camera import locked_camera_view
    from ur3e.ur3e_driver import UR3eDriver
    from tools.calibration.registration_hover import RegistrationHover
    from tools.calibration.adaptive_corner_test import AdaptiveCornerTest
    from motion.adaptive_board_test import LINEAR_CHOICES, JOINT_CHOICES
    from tools.calibration.board_verification import CalibrationBoardTest as AdaptiveBoardTest
    from gripper.gripper_session import GripperSession
    from tools.calibration.grasp_teaching import GraspTeaching as PickPlace
    from gripper.grasp_verification import classify
    from tools.calibration.live_grasp_evidence import capture as capture_live_grasp
    from tools.calibration.reachability import ReachabilitySurvey, HEIGHTS
    from path_plan.offline_planner import Planner as OfflinePlanner
    from ui.planner_view import draw_route

    load_dotenv(ROOT / '.env')
    FIXED_CONFIG = camera_config(ROOT)
    # Standalone performance settings: do not mutate the registered profile.
    from system.project_config import read_yaml_mapping
    from vision.recognition.runonnx.base_onnx import BaseONNX
    perf = read_yaml_mapping(ROOT / 'config/calibration_vision.yaml')
    if set(perf) != {'publish_fps', 'onnx_interval_s', 'ui_refresh_s', 'onnx_intra_op_threads'}:
        raise ValueError('Invalid calibration_vision.yaml fields')
    native_settings = dict(FIXED_CONFIG['realsense'])
    native_fps = native_settings['fps']
    publish = perf['publish_fps']
    if publish == 'native':
        publish = native_fps
    if type(publish) not in (int, float) or not math.isfinite(publish) or not 0.5 <= publish <= native_fps:
        raise ValueError('Calibration publish_fps must be native or between 0.5 and native FPS')
    native_settings['publish_fps'] = float(publish)
    interval = perf['onnx_interval_s']
    refresh_seconds = perf['ui_refresh_s']
    threads = perf['onnx_intra_op_threads']
    if type(interval) not in (int, float) or not math.isfinite(interval) or not 0 <= interval <= 60:
        raise ValueError('Calibration onnx_interval_s must be between 0 and 60')
    if type(refresh_seconds) not in (int, float) or not math.isfinite(refresh_seconds) or not 0.1 <= refresh_seconds <= 10:
        raise ValueError('Calibration ui_refresh_s must be between 0.1 and 10')
    if type(threads) is not int or not 0 <= threads <= 64:
        raise ValueError('Calibration onnx_intra_op_threads must be an integer 0..64')
    # This launcher is a separate process. Set before lazy ONNX session creation.
    BaseONNX.intra_op_num_threads = threads
    print(f'Calibration performance: RGB <= {publish:g} fps; ONNX wait {interval:g}s; UI {refresh_seconds:g}s; ORT threads {threads} (0=auto)', flush=True)
    intrinsics = camera_intrinsics(ROOT, FIXED_CONFIG)
    fixed = FixedCamera(ROOT / 'calibration_v7/board_session.json', FIXED_CONFIG['min_corner_score'], FIXED_CONFIG['max_corner_drift_px'], FIXED_CONFIG['stable_frames'])
    registration = BaseRegistration(ROOT, fixed, intrinsics)
    robot_driver = UR3eDriver(ROOT)
    hover = RegistrationHover(registration, robot_driver)
    board_test = AdaptiveBoardTest(registration, robot_driver)
    corner_test = AdaptiveCornerTest(registration, hover)
    gripper = GripperSession()
    pick_place = PickPlace(registration, robot_driver, gripper=gripper)
    reachability = ReachabilitySurvey(registration, robot_driver)
    task_lock = threading.RLock()
    vision_lock = threading.RLock()
    ROUTE_CONFLICT = 'Calibration workbench busy; no command queued.'
    gripper_settings = dict(DEFAULT_SUSGRIP_CONNECTION)
    gripper_config_error = None
    try:
        gripper_settings = susgrip_connection(ROOT)
    except Exception as exc:
        gripper_config_error = str(exc)

    @atexit.register
    def close_gripper_at_exit():
        with task_lock:
            gripper.close()

    @contextmanager
    def _try_work(lock, message):
        if not lock.acquire(blocking=False):
            raise RuntimeError(message)
        try:
            yield
        finally:
            lock.release()

    # Same independent recognizer API as runtime; model loads in worker.
    detector = OnnxRecognizer(ROOT,intrinsics)

    # Independent acquisition and inference. Only publishing a calibration
    # sample (not raw recognition) requires the existing task/data exclusion.
    raw_camera = VisionService()
    fixed.attach_source(raw_camera, stable_count=FIXED_CONFIG.get('lock_stable_frames',3),
                        jitter_px=FIXED_CONFIG.get('lock_jitter_px',25), camera_profile=FIXED_CONFIG['realsense'])
    native_camera = RealSenseCamera(native_settings,raw_camera.observe)

    def render_sample(frame, corners):
        overlay = frame.copy()
        for cell,uv in zip(CELLS,grid_pixels(matrix(corners,frame.shape))):
            u,v=map(int,np.round(uv))
            cv2.circle(overlay,(u,v),3,(40,230,90),-1)
            cv2.putText(overlay,cell,(u+4,v-4),cv2.FONT_HERSHEY_SIMPLEX,.35,(40,230,90),1,cv2.LINE_AA)
        return highlight_a0(overlay,corners)

    def calibration_frame(item):
        if not raw_camera.valid(item):
            return {'state':'waiting','note':'Ảnh đã cũ'},None
        try:
            # Shared ONNX image preprocessing/keypoint API; no task/data lock.
            started = time.perf_counter()
            frame = detector.preprocess(item.frame)
            corners,scores = detector.keypoints(frame)
            corners=np.asarray(corners,float)
            matrix(corners,frame.shape)
            overlay=render_sample(frame,corners)
        except Exception as exc:
            missing_calibration()
            return {'state':'error','note':str(exc)},None
        if not raw_camera.valid(item):
            missing_calibration()
            return {'state':'waiting','note':'Mất phiên camera hoặc ảnh đã cũ'},None
        if not task_lock.acquire(blocking=False):
            return {'state':'recognized','note':'ONNX trực tiếp; tác vụ vật lý đang chạy, không nhận mẫu khóa.'},overlay
        try:
            if not vision_lock.acquire(blocking=False):
                return {'state':'recognized','note':'ONNX trực tiếp; dữ liệu hiệu chuẩn đang bận.'},overlay
            try:
                with raw_camera.current(item) as current:
                    if not current:
                        raise ValueError('Mất phiên camera hoặc ảnh đã cũ')
                    fixed.record_native_sample(item,frame,corners,scores)
                note=f'ONNX: ảnh #{item.sequence}; xử lý {(time.perf_counter()-started)*1000:.0f} ms; dùng Chụp mẫu để xác nhận đúng 4 góc vật lý.'
                return {'state':'recognized','note':note},overlay
            except Exception as exc:
                fixed.invalidate()
                return {'state':'error','note':str(exc)},overlay
            finally:
                vision_lock.release()
        finally:
            task_lock.release()

    def missing_calibration():
        if not task_lock.acquire(blocking=False):
            return
        try:
            if not vision_lock.acquire(blocking=False):
                return
            try:
                fixed.raw=None
                fixed.invalidate()
            finally:
                vision_lock.release()
        finally:
            task_lock.release()

    calibration_worker = LatestWorker('calibration-onnx',raw_camera,calibration_frame,interval=interval,on_missing=missing_calibration)

    def calibration_display():
        try:
            raw = raw_camera.fresh().frame
        except ValueError:
            raw = None
        return raw,calibration_worker.latest(),native_camera.status()+' | '+calibration_worker.status().get('note','')

    @atexit.register
    def close_camera():
        native_camera.close()
        calibration_worker.close()

    def feedback_after_move(pick_place, info, target):
        """Interpret the already-returned real response; no extra device request/write."""
        if not info.get('connection') or info['connection'][0] != 'hardware':
            return None
        try:
            taught = pick_place.load()
            d = taught['device']
            phase = 'pick' if target == d['close_mm'] else 'place' if target == d['open_mm'] else None
            if phase is None:
                return None
            return classify(taught, info, phase)
        except Exception as exc:
            # A diagnostic failure must not rewrite the outcome of an already sent command.
            return {'classification': 'unknown', 'reason': str(exc), 'motion_authorized': False,
                    'grasp_verified': False, 'release_verified': False}


    def after_lock():
        # Intrinsics and image evidence were committed atomically with the reviewed lock.
        registration.invalidate()
        corner_test.clear();board_test.clear()
        for folder,names in (("export",("board_coordinates.json","board_coordinates.csv")),("pendant_preview",("pendant_preview_90.json","pendant_preview_90.csv"))):
            for name in names:
                path=ROOT / "calibration_v7" / folder / name
                if path.exists(): path.replace(path.with_name(path.name+".backup"))
        return "Đã khóa ảnh. 90 pixel cố định. Bộ 4 pose Pendant gốc vẫn giữ nguyên; xác nhận lại gốc Base.",fixed.report()



    def stage_board(orientation):
        try:
            with _try_work(task_lock, ROUTE_CONFLICT), vision_lock:
                token,frame,points,details=fixed.prepare_lock(orientation,intrinsics)
                return render_sample(frame,points),token,False,details
        except Exception as exc:
            return None,None,False,{'error':str(exc)}

    def lock_board(confirmed,token):
        # Let errors fail this event, so success-only UI chains do not run.
        try:
            with _try_work(task_lock, ROUTE_CONFLICT), vision_lock:
                fixed.freeze(confirmed,token)
                # Read back persisted geometry before invalidating/rebinding Base.
                persisted=json.loads(fixed.path.read_text(encoding='utf-8'))
                if persisted != fixed.data:
                    raise ValueError('Dữ liệu khóa đọc lại không khớp; dừng và kiểm tra JSON')
                message,report=after_lock()
                return message,report,None,False
        except Exception as exc:
            raise gr.Error(str(exc)) from exc


    def capture_pose(cell, confirmed):
        with task_lock, vision_lock:
            try:
                registration.saved_image()  # RTDE sampling does not require live image visibility.
                if not confirmed: raise ValueError("Confirm tool datum and active TCP first")
                from rtde_receive import RTDEReceiveInterface
                cfg=robot_config(ROOT)
                client=RTDEReceiveInterface(str(cfg["robot"]["ip"]))
                try:
                    if not client.isConnected(): raise RuntimeError("Robot is not connected")
                    # Read only; reject readings while robot is moving.
                    readings=[]
                    for _ in range(5):
                        speed=np.asarray(client.getActualTCPSpeed(),float)
                        if speed.shape!=(6,) or not np.isfinite(speed).all() or np.linalg.norm(speed[:3])>0.001 or np.linalg.norm(speed[3:])>0.01:
                            raise ValueError("Robot must be stationary")
                        readings.append(client.getActualTCPPose()); time.sleep(.05)
                    arr=np.asarray(readings,float)
                    if arr.shape!=(5,6) or not np.isfinite(arr).all() or np.max(np.ptp(arr,axis=0)[:3])>0.0005 or np.max(np.ptp(arr,axis=0)[3:])>0.005: raise ValueError("Unstable RTDE pose")
                    pose=np.median(arr,axis=0).tolist()
                finally: client.disconnect()
                fixed.record_pose(cell,pose,confirmed)
                return f"Đã ghi {cell}: {pose} (m/rad). Không cần camera nhìn rõ khi đo. Kiểm chứng ảnh sau khi robot rời bàn.", fixed.report()
            except Exception as e: return str(e), fixed.report()



    def record_board_pixel(cell,u,v,confirmed):
        with task_lock, vision_lock:
            try:
                registration.saved_image()
                fixed.record_board_pixel(cell,(u,v),confirmed)
                return f"Đã ghi pixel giao điểm {cell}: ({u}, {v})",fixed.report()
            except Exception as e: return str(e),fixed.report()



    def export_board():
        with vision_lock:
            try:
                if registration.binding.exists():
                    result, paths=registration.export()
                    return paths,{k:v for k,v in result.items() if k!='cells'},"Đã xuất tham chiếu ghép 90 điểm / chỉ đọc."
                paths=fixed.export(ROOT/"calibration_v7/export")
                return list(paths),fixed.report(),"Đã xuất 90 giao điểm. Chỉ dùng để kiểm chứng."
            except Exception as e: return [],fixed.report(),str(e)



    def inspect_cell(cell):
        with vision_lock:
            try:
                if registration.binding.exists(): return registration.cell(cell)
                return next(x for x in fixed.cell_table() if x['cell']==cell)
            except Exception as e: return {"error":str(e)}



    def show_locked_a0():
        with vision_lock:
            try:
                registration.saved_image()
                return locked_camera_view(fixed)
            except Exception as exc:
                return None, str(exc)



    def registration_status():
        with vision_lock:
            try:
                d=registration.load()
                summary={k:v for k,v in d.items() if k not in ('cells','measured_poses_mm_rad')}
                return d['mapping']['A0'], f"Đã ghép 90 điểm, Mốc Z dự án {reference_z_mm():.2f} mm (tham chiếu); mô hình cũ {d['contact_z_mm']:.2f} mm. " + ("Ảnh đang hợp lệ." if d['live_camera_check'] else "Chờ ảnh rõ để kiểm tra lại."),summary
            except Exception as e: return None,str(e),{"motion_authorized":False}



    def bind_reference(a0, confirmed):
        with task_lock, vision_lock:
            try:
                d,files=registration.bind(a0,confirmed)
                return "Đã ghép và lưu 90 giao điểm. Không cần đo lại pose.", {k:v for k,v in d.items() if k not in ('cells','measured_poses_mm_rad')},files
            except Exception as e: return str(e),{"motion_authorized":False},[]



    def export_reference():
        with vision_lock:
            try:
                d,files=registration.export()
                return "Đã xuất bảng 90 điểm.",{k:v for k,v in d.items() if k not in ('cells','measured_poses_mm_rad')},files
            except Exception as e: return str(e),{"motion_authorized":False},[]



    def corner_frame(result,percent):
        if not result or 'planned_route' not in result:return '<p>Chưa có tuyến P để xem.</p>'
        if not result['planned_route']:return '<p>Robot đã ở pose yêu cầu; không cần chuyển động.</p>'
        try:
            route={'source':result['cell'],'destination':None,'legs':[{'name':l['name'],'preview_q_rad':l['sampled_q_rad']} for l in result['planned_route']]}
            # Draw the four raw corners without assuming a board registration.
            rows=[{'cell':name,'z_add_mm':20,'pose_m_rad':p.tolist()} for name,p in corner_test.physical_poses().items()]
            return draw_route(route,{'rows':rows},percent)
        except Exception:return '<p>Không hiển thị được tuyến P.</p>'



    def corner_summary(result):
        if not result:return 'Chọn P và lập tuyến.'
        if result.get('error'):return grid_summary(result)
        if result.get('reached'):return '**Đã đến '+result['cell']+'.** Nếu đúng A0, nhấn xác nhận ánh xạ.'
        if 'planned_route' in result:
            msg=f"**{result['cell']} | Đã lập tuyến.** Z yêu cầu +{result['requested_z_add_mm']:g} mm; Z được chọn +{result['selected_z_add_mm']:g} mm (Base {result['target_m_rad'][2]*1000:.2f} mm); trung chuyển Base {result['transit_z_m']*1000:.2f} mm."
            if result.get('alternate_preview_only'):return msg+' Tuyến thay thế chỉ mô phỏng, chưa được chạy thật.'
            if result.get('speed_preview_only'):return msg+' Tốc độ này chỉ xem trước.'
            return msg+' Kiểm tra tuyến và xác nhận ngay bên dưới.'
        return 'Chưa có tuyến.'



    def corner_output(result):
        route=result if 'planned_route' in result else {}
        return corner_summary(result),result,route,corner_frame(route,0),0,False,result.get('plan_id'),gr.update(interactive=bool(result.get('plan_id'))),gr.update(visible=False)



    def corner_plan(p,z,speed,joint_speed):
        with _try_work(task_lock, ROUTE_CONFLICT):
            board_test.clear();corner_test.clear();hover.last_reached=None
            result=corner_test.plan(p,z,speed,joint_speed=joint_speed)
            return corner_output(result)



    def corner_execute(token,ok):
        with _try_work(task_lock, ROUTE_CONFLICT):
            if not corner_test.can_review(token) or not ok:
                result=corner_test.execute_reviewed(token,False)
            else:
                try:
                    gripper.require_empty_idle_feedback()
                except Exception as exc:
                    result=empty_tool_result(token,exc)
                else:
                    board_test.clear();result=corner_test.execute_reviewed(token,ok)
            retained=token if corner_test.can_review(token) else None
            return corner_summary(result),result,False,retained,gr.update(interactive=bool(retained)),gr.update(visible=bool(result.get('reached')))



    def reset_corner():
        with task_lock:corner_test.clear();hover.last_reached=None
        return corner_output({})



    def confirm_hover(p,z):
        with task_lock, vision_lock:
            try:
                d,files=corner_test.confirm_corner(p,z)
                return 'Đã xác nhận '+p+' là A0; đã lưu 90 giao điểm.', {k:v for k,v in d.items() if k not in ('cells','measured_poses_mm_rad')},files,gr.update(visible=False)
            except Exception as e:
                return str(e),{'motion_authorized':False},[],gr.update(visible=True)



    def grid_preview(cell,z):
        with vision_lock:
            try: return board_test.preview(cell,z)
            except Exception as e: return {'error':str(e)}



    def grid_progress():
        with vision_lock:
            try: return board_test.progress()
            except Exception as e: return {'error':str(e)}



    def grid_summary(result):
        if not result: return "Chọn giao điểm, rồi lập tuyến."
        if result.get('error'):
            prefix = "**Chưa chạy:** " if not result.get('motion_command_attempted') else "**Đã dừng lượt chạy:** "
            details=list(dict.fromkeys(str(a['reason']) for a in result.get('height_attempts',[]) if a.get('reason')))
            note="\n\n**Nguyên nhân:** " + " · ".join(details[:3]) if details else ""
            if any('tool/plane' in x for x in details):note+="\n\nMô hình trung chuyển đang coi toàn bàn có quân; kết quả không xác minh khoảng hở vật lý."
            if result.get('alternate_error'):
                note+="\n\nTìm đường vòng: "+str(result['alternate_error'])
                extra=list(dict.fromkeys(str(a["reason"]) for a in result.get("alternate_attempts",[]) if a.get("reason")))
                if extra:note+=" · "+extra[-1]
            return prefix + str(result['error']) + note
        if result.get('reached'):
            return "**Đã đến đích.**" + (" Đã về Home." if result.get('home_reached') else "")
        if result.get('planned_route'):
            z=result.get('transit_z_add_mm'); work=result.get('selected_z_add_mm')
            msg=f"**{result.get('cell','')}" + (f" → {result['destination']} → Home" if result.get('destination') else "") + " | Đã lập tuyến.**"
            msg+=f"  Z thao tác: +{work:g} mm · Z trung chuyển: +{z:g} mm (Base {result['transit_z_m']*1000:.2f} mm)."
            if result.get('height_adjusted'):
                msg+=f"\n\nĐã đổi độ cao hover yêu cầu +{result['requested_z_add_mm']:g} → +{work:g} mm; không phải pose gắp/đặt."
            if result.get('alternate_preview_only'):
                gs=[l["precision_geometry"] for l in result["planned_route"] if l.get("precision_geometry")]
                if gs:
                    g=min(gs,key=lambda x:x["estimated_gap_mm"])
                    msg+=f"\n\nMô hình SUSGRIP tham chiếu: {g['estimated_gap_mm']:.2f} mm ({g['closest_pair']}); chưa đo độ mở thật, chưa xác minh vật cản."
                return msg+"\n\n**Tuyến thay thế chỉ mô phỏng.** Kiểm tra chi tiết hình học SUSGRIP và waypoint; không cấp quyền chạy thật."
            if result.get('speed_preview_only'):return msg+"\n\nTốc độ này chỉ xem trước; chọn mức chạy thử rồi lập lại tuyến."
            return msg+"\n\nKiểm tra hình và khoảng hở thực tế, rồi đánh dấu xác nhận để chạy."
        return "Chưa có tuyến."



    def grid_plan_output(result):
        # The preview has a separate state; execution results never overwrite it.
        route=result if result.get('planned_route') else {}
        token=result.get('plan_id')
        return grid_summary(result),result,route,grid_route_frame(route,0),0,False,gr.update(visible=False),token,gr.update(interactive=bool(token))



    def grid_run(cell,z,speed,joint_speed,home=False):
        with _try_work(task_lock, ROUTE_CONFLICT):
            hover.last_reached=None
            corner_test.clear()
            board_test.clear()
            result=board_test.plan(cell,z,speed,home=home,joint_speed=joint_speed)
            return grid_plan_output(result)



    def grid_home(cell,z,speed,joint_speed): return grid_run(cell,z,speed,joint_speed,True)



    def grid_cycle(cell,dest,z,speed,joint_speed):
        with _try_work(task_lock, ROUTE_CONFLICT):
            hover.last_reached=None
            corner_test.clear()
            board_test.clear()
            result=board_test.plan(cell,z,speed,destination=dest,joint_speed=joint_speed)
            return grid_plan_output(result)



    def empty_tool_result(token,exc):
        return {'stage':'empty_tool_feedback','error':str(exc),'plan_id':token,'reached':False,'motion_command_attempted':False,'motion_accepted':False}



    def grid_execute(token,ok):
        with _try_work(task_lock, ROUTE_CONFLICT):
            if not board_test.can_review(token) or not ok:
                result=board_test.execute_reviewed(token,False)
            else:
                try:
                    gripper.require_empty_idle_feedback()
                except Exception as exc:
                    result=empty_tool_result(token,exc)
                else:
                    corner_test.clear();result=board_test.execute_reviewed(token,ok)
            retained=token if board_test.can_review(token) else None
            return grid_summary(result),result,False,gr.update(visible=bool(result.get('reached')) and result.get('cell')!='HOME' and not result.get('destination')),retained,gr.update(interactive=bool(retained))



    def grid_route_frame(result,percent):
        if not result or not result.get('planned_route'):return '<p>Chưa có tuyến để xem.</p>'
        try:
            # Display only: the server-side plan object, not this JSON, authorizes reviewed execution.
            r={'source':result['cell'],'destination':result.get('destination'),'legs':[]}
            for leg in result['planned_route']:
                r['legs'].append({'name':leg['name'],'preview_q_rad':leg['sampled_q_rad']})
            rows=[{'cell':c['cell'],'z_add_mm':20,'pose_m_rad':c['reference_tcp_pose_m_rad']} for c in registration.load()['cells']]
            return draw_route(r,{'rows':rows},percent)
        except Exception as e:return '<p>Không hiển thị được tuyến.</p>'



    def grid_verify(cell):
        with task_lock:
            try: return board_test.verify(cell),gr.update(visible=False)
            except Exception as e: return {'error':str(e)},gr.update(visible=False)



    def reset_grid():
        with task_lock: board_test.clear()
        return grid_plan_output({})



    def reach_view(height,cell):
        with vision_lock:
            try:
                data=reachability.load(); table,detail=reachability.render(data,height,cell)
                return table,detail,reachability.summary(data),[str(reachability.report_path),str(reachability.csv_path)]
            except Exception as e: return "",{}, {'error':str(e)},[]



    def reach_scan(height,cell,progress=gr.Progress()):
        with _try_work(task_lock, ROUTE_CONFLICT):
            try:
                data=reachability.run(lambda n,total:progress(n/total,desc=f"Đang truy vấn {n}/{total} pose (không chuyển động)"))
                table,detail=reachability.render(data,height,cell)
                return table,detail,reachability.summary(data),[str(reachability.report_path),str(reachability.csv_path)]
            except Exception as e: return "",{}, {'error':str(e)},[]



    def reach_mark(height,cell,note):
        with vision_lock:
            try:
                reachability.mark(cell,note)
                return reach_view(height,cell)
            except Exception as e: return "",{}, {'error':str(e)},[]



    def offline_data():
        # Offline only: use the live survey if present and bound to current registration.
        if reachability.report_path.exists():
            return reachability.load(), "current_registration_survey"
        raise ValueError("Chưa có khảo sát hiện tại. Sau khi cập nhật P, xác nhận A0 và khảo sát 540 pose tự động; không dùng dữ liệu mẫu cũ.")



    def preview_plan(source, dest, work_h, extra):
        try:
            data, origin = offline_data()
            p = OfflinePlanner(data, home=home_q(ROOT))
            report = p.plan(source, None if dest == "Chỉ thử một điểm" else dest, int(work_h), bool(extra))
            report['data_source'] = origin
            report['survey_rows'] = data['rows']
            return report, draw_route(report,data,0), report, 0
        except Exception as e:
            report={'error':str(e),'motion_authorized':False,'motion_command_attempted':False}
            return report,"<p>Không tạo được bản xem trước.</p>",report,0



    def preview_frame(report,percent):
        try:
            data,origin=offline_data()
            if report.get('survey_rows')!=data['rows'] or report.get('data_source')!=origin:
                return '<p>Dữ liệu đã đổi. Lập lại tuyến.</p>'
            return draw_route(report,data,percent)
        except Exception:
            return '<p>Không có bản xem trước hợp lệ.</p>'



    def preview_coverage(work_h,progress=gr.Progress()):
        try:
            data,origin=offline_data()
            p=OfflinePlanner(data,home=home_q(ROOT))
            result=p.route_coverage(int(work_h),lambda n,total:progress(n/total,desc=f"Mô phỏng {n}/{total} giao điểm"))
            result['data_source']=origin
            path=ROOT/'calibration_v7/planner/preview_coverage.json'
            atomic_json(path,result)
            rows=[[r['source'],r['status'],r['transit_z_add_mm'],r['min_proxy_gap_mm'],r['closest_proxy_pair']] for r in result['rows']]
            return rows,{k:v for k,v in result.items() if k!='rows'},str(path)
        except Exception as e:
            return [],{'error':str(e),'motion_authorized':False},None



    def grip_action(action,*args):
        # A snapshot selects the physical path; GripperSession rechecks it under
        # its own local operation lock before any device write or disconnect.
        session_config = gripper.config
        physical_action = (action in ('move', 'disconnect') and
                           ((session_config is not None and session_config[0] != 'simulation')
                            or gripper.uncertain))
        plan_invalidated = False
        try:
            # Real physical tasks retain the reviewed route/environment contract.
            # Simulation, read-only connection and absent-session shutdown do not.
            with (_try_work(task_lock, ROUTE_CONFLICT) if physical_action else nullcontext()):
                if action=='connect':
                    info=gripper.connect(*args)
                elif action=='read':
                    if gripper.driver is None:
                        session = gripper.session_status()
                        return session['blocker'] or 'Chưa kết nối', None, '--', {'session':session}
                    info=gripper.inspect()
                elif action=='disconnect':
                    info=gripper.disconnect(*args,task_preflight=robot_driver.require_stationary,
                                            expected_config=session_config)
                elif action=='move':
                    target,confirmed,override_speed,speed,override_force,force,mode,port,slave,baud=args
                    if session_config != (mode,str(port).strip(),slave,baud):
                        raise RuntimeError('Cấu hình trên giao diện khác phiên đã kết nối. Đọc trạng thái hoặc ngắt phiên rồi kết nối lại.')
                    if physical_action:
                        board_test.clear();corner_test.clear();hover.last_reached=None
                        plan_invalidated = True
                    info=gripper.move(target,task_preflight=robot_driver.require_stationary,confirmed=confirmed,speed=speed if override_speed else None,force=force if override_force else None,expected_config=session_config)
                    evidence=feedback_after_move(pick_place,info,target)
                    if evidence is not None:info['grasp_evidence']=evidence
                else: raise ValueError('Unknown gripper action')
                info['plan_invalidated'] = plan_invalidated
                status=info.get('status',{}); connection=info.get('connection')
                if not connection:
                    note = 'Đã dừng tự kết nối.' if info.get('outcome') == 'auto_connect_paused' else 'Đã ngắt kết nối (không phải lệnh dừng).'
                    return note,None,'--',info
                label='THẬT' if connection[0]=='hardware' else 'MÔ PHỎNG'
                firmware='.'.join(map(str,info['firmware'][:3]))
                note=f"{label} | {connection[1]} / ID {connection[2]} | FW {firmware} | {info.get('outcome') or 'Đã đọc'}"
                note+=' | Sẵn sàng' if status.get('ready') else ' | Chưa sẵn sàng'
                note+=f" | Phạm vi danh định: {info['limits_mm'][0]}–{info['limits_mm'][1]} mm"
                if info.get('outcome') in ('contact','full_force'):note+=' | Tiếp xúc/lực đạt, chưa xác nhận giữ đúng quân.'
                if 'grasp_evidence' in info:note+=' | '+info['grasp_evidence']['classification']
                return note,status.get('position_mm'),status.get('object_state','--'),info
        except Exception as e:
            return 'Lỗi: '+str(e)+' | Không tự thử lại lệnh chuyển động. Nếu lệnh đã gửi, không suy ra đã dừng.',None,'--',{'error':str(e),'grasp_verified':False,'plan_invalidated':plan_invalidated}



    def grip_plan_ui(info):
        # Server plans were already invalidated inside the physical command scope.
        # Update only display outputs; do not reset state or re-enter task admission.
        if isinstance(info,dict) and info.get('plan_invalidated') is True:
            return (*grid_plan_output({}), *corner_output({}))
        return tuple(gr.skip() for _ in range(18))



    def grip_move_ui(*args):
        result = grip_action('move', *args)
        return (*result, *grip_plan_ui(result[3]))



    def initial_gripper_status():
        session = gripper.session_status()
        if session['driver_initialized']:
            return grip_action('read')
        note = session['blocker'] or 'Chưa kết nối'
        return note, None, '--', {'session': session}



    def grasp_summary(data):
        if data.get('error'):return '**Chưa hoàn tất:** '+str(data['error'])
        samples=data.get('samples',{})
        lines=[]
        for role,label in [('pick','Gắp'),('place','Đặt')]:
            sample=samples.get(role)
            lines.append(f"**{label}:** ô {sample['cell']} · Z Base {sample['tcp_m_rad'][2]*1000:.3f} mm · độ mở thực {sample['position_mm']} mm" if sample else f"**{label}:** chưa lưu")
        return '  \n'.join(lines)+('\n\nĐã đủ hai mẫu; chỉ dùng để lập tuyến thử.' if len(samples)==2 else '')



    def read_grasp():
        with vision_lock:
            status = pick_place.profile_status()
            try: data=pick_place.load()
            except Exception as e:data={'error':str(e)}
            return grasp_summary(data),{**data, 'profile_status':status}



    def teach_grasp(role,cell,op,cl,ok):
        with task_lock, vision_lock:
            board_test.clear();corner_test.clear()
            try:
                data=pick_place.teach(role,cell,op,cl,ok)
            except Exception as e:data={'error':str(e)}
            return grasp_summary(data),data,False






    def read_teach_defaults():
        with vision_lock:
            try:
                d=pick_place.load().get('device',{})
                return d.get('open_mm',GRASP_DEFAULTS['open_mm']),d.get('close_mm',GRASP_DEFAULTS['close_mm'])
            except Exception:return GRASP_DEFAULTS['open_mm'],GRASP_DEFAULTS['close_mm']



    def read_grasp_evidence(phase):
        with task_lock:
            try:
                record=capture_live_grasp(pick_place,gripper,robot_driver,phase)
                result=record['evidence']
                return f"**{result['classification']}** · Z Base {record['tcp_m_rad'][2]*1000:.3f} mm · Đã lưu phản hồi thật và pose khi đứng yên (chỉ đọc). {result['reason']}", record
            except Exception as e:return 'Không đọc được: '+str(e),{'error':str(e),'motion_authorized':False}



    def dashboard_image(**kwargs):
        params = inspect.signature(gr.Image).parameters
        if "buttons" in params:
            kwargs["buttons"] = []
        elif "show_fullscreen_button" in params:
            kwargs["show_fullscreen_button"] = False
        return gr.Image(**kwargs)



    def image_zoom(image_id):
        button = gr.Button("Phóng to ảnh", size="sm", variant="secondary", elem_classes=["image-zoom-button"])
        button.click(fn=None, inputs=None, outputs=None, js=IMAGE_VIEWER_JS.replace("__IMAGE_ID__", json.dumps(image_id)), queue=False)
        return button


    DASHBOARD_CSS = (ROOT / "ui" / "dashboard.css").read_text(encoding="utf-8")
    # UI presets only: do not write to the hardware on startup or on connect.
    GRASP_DEFAULTS = json.loads((ROOT / "config" / "grasp_profile_defaults.json").read_text(encoding="utf-8"))
    GRIPPER_PRESETS = json.loads((ROOT / "config" / "gripper_ui_presets.json").read_text(encoding="utf-8"))
    IMAGE_VIEWER_JS = (ROOT / "ui" / "image_viewer.js").read_text(encoding="utf-8")

    CSS_AT_LAUNCH = "css" in inspect.signature(gr.Blocks.launch).parameters
    BLOCK_STYLE = {} if CSS_AT_LAUNCH else {"css": DASHBOARD_CSS}


    with gr.Blocks(title='Xiangqi UR3e | Calibration tools', fill_width=True, **BLOCK_STYLE) as demo:
        gr.Markdown('# Công cụ hiệu chuẩn độc lập\nKhông kết nối Game Server. Tắt runtime và các client điều khiển khác. Các thao tác chuyển động vẫn cần kiểm tra và xác nhận tại chỗ.')
        with gr.Row():
            webcam=dashboard_image(label='D435i RGB / hiệu chuẩn',type='numpy',interactive=False,height=250,elem_id='cal-camera')
            keypoints_output=dashboard_image(label='ONNX / 90 điểm',height=250,interactive=False)
        camera_note=gr.Textbox(label='Trạng thái ảnh',interactive=False)
        with gr.Tabs():
            with gr.Tab('02 · Hiệu chuẩn',id="calibration"):
                gr.Markdown("## 02 · Hiệu chuẩn\nĐối chiếu ảnh camera thực bên cạnh trước khi khóa ONNX và xác nhận A0.")
                pstatus=gr.Textbox(label="Trạng thái ánh xạ đã lưu",interactive=False)
                with gr.Accordion("1. Khóa ONNX / xác nhận A0 (chỉ khi thiết lập hoặc thay đổi bàn)",open=True):
                    gr.Markdown("Pose P mới ngày 04/12/2026. Khóa lại ONNX nếu bàn hoặc camera đã dịch chuyển, xác nhận lại A0 rồi khảo sát tự động 540 pose. Dữ liệu khảo sát cũ không dùng cho tọa độ mới.")
                    gr.Markdown("Chọn hướng nhãn, chụp một mẫu ổn định, đối chiếu đúng A0 vật lý và cả 90 giao điểm trên ảnh tĩnh rồi mới khóa. Không tự đổi hướng hoặc dữ liệu Base cũ.")
                    orientation=gr.Radio(choices=[("Giữ nhãn ONNX","onnx"),("Đảo nhãn 180°","rot180")],value=None,label="Hướng nhãn vật lý")
                    stage_btn=gr.Button("Chụp mẫu khóa (không lưu)",variant="secondary")
                    staged_image=dashboard_image(label="Mẫu tĩnh sắp được lưu / 90 điểm",height=320,interactive=False,elem_id="cal-lock-sample")
                    image_zoom("cal-lock-sample")
                    staged_details=gr.JSON(label="Mẫu đã chụp / tọa độ / độ ổn định")
                    staged_token=gr.State(None)
                    lock_confirm=gr.Checkbox(label="Đã đối chiếu mẫu tĩnh: đúng A0 vật lý, đúng 4 giao điểm và bàn/camera cố định",value=False)
                    stage_btn.click(stage_board,orientation,[staged_image,staged_token,lock_confirm,staged_details])
                    orientation.change(lambda: (None,None,False,{}),None,[staged_image,staged_token,lock_confirm,staged_details])
                    lock_btn=gr.Button("Lưu đúng mẫu đã xác nhận",variant="primary")
                    status=gr.Textbox(label="Trạng thái khóa",interactive=False)
                    with gr.Accordion("Thông tin khóa / JSON",open=False):
                        report=gr.JSON(label="Thông tin khóa")
                    lock_event=lock_btn.click(lock_board,[lock_confirm,staged_token],[status,report,staged_token,lock_confirm])
                    with gr.Accordion("Ảnh đối chiếu góc A0 đã khóa",open=True):
                        a0_focus=dashboard_image(label="Ảnh A0 từ camera hoặc sơ đồ khi thiếu ảnh mới",height=230,interactive=False,elem_id="camera-a0")
                        image_zoom("camera-a0")
                        a0_focus_status=gr.Textbox(label="Nguồn ảnh / trạng thái A0",interactive=False)
                        a0_refresh=gr.Button("Cập nhật ảnh đối chiếu",size="sm")
                    a0_refresh.click(show_locked_a0,None,[a0_focus,a0_focus_status])
                    demo.load(show_locked_a0,None,[a0_focus,a0_focus_status])
                    lock_event.success(show_locked_a0,None,[a0_focus,a0_focus_status])
                    with gr.Row():
                        pa0=gr.Dropdown(choices=list(MAPPINGS),value=None,label="P tương ứng A0")
                        hz=gr.Number(value=50,label="Cộng Z mong muốn từ P đo (mm)")
                        hspeed=gr.Dropdown(choices=LINEAR_CHOICES,value=.1,label="MoveL (m/s)")
                        hjs=gr.Dropdown(choices=JOINT_CHOICES,value=.15,label="MoveJ (rad/s)")
                    hdirect=gr.Button("Lập tuyến đến P (tự chọn Z)",variant="primary")
                    hsummary=gr.Markdown("Chọn P và lập tuyến.")
                    hroute=gr.State({});htoken=gr.State(None)
                    hview=gr.HTML();hpercent=gr.Slider(0,100,value=0,step=1,label="Xem tuyến P danh định")
                    hpercent.change(corner_frame,[hroute,hpercent],hview)
                    hdirect_ok=gr.Checkbox(label="Đã kiểm tra tuyến, khoảng hở thực tế; tay gắp rỗng, có giám sát",value=False)
                    hexecute=gr.Button("Chạy tuyến P (robot thật)",variant="stop",interactive=False)
                    pbtn=gr.Button("Xác nhận đúng A0 / lưu 90 điểm",variant="primary",visible=False)
                    with gr.Accordion("Chi tiết kỹ thuật P / JSON",open=False):
                        hresult=gr.JSON(label="Kết quả thử P")
                    with gr.Accordion("Thông tin ánh xạ / tệp xuất",open=False):
                        pjson=gr.JSON(label="Thông tin ánh xạ")
                        pfiles=gr.File(label="CSV + JSON",file_count="multiple")
                    houtputs=[hsummary,hresult,hroute,hview,hpercent,hdirect_ok,htoken,hexecute,pbtn]
                    p_plan_event=hdirect.click(corner_plan,[pa0,hz,hspeed,hjs],houtputs,queue=False)
                    p_move_event=hexecute.click(corner_execute,[htoken,hdirect_ok],[hsummary,hresult,hdirect_ok,htoken,hexecute,pbtn],queue=False)
                    for component in (pa0,hz,hspeed,hjs):component.input(reset_corner,None,houtputs)
                    lock_event.success(reset_corner,None,houtputs)
                    bind_event=pbtn.click(confirm_hover,[pa0,hz],[pstatus,pjson,pfiles,pbtn])
                    gr.Button("Xuất bảng 90 điểm").click(export_reference,None,[pstatus,pjson,pfiles])
                    demo.load(registration_status,None,[pa0,pstatus,pjson])
                    lock_event.success(registration_status,None,[pa0,pstatus,pjson])
                with gr.Accordion('Đo TCP và kiểm chứng pixel',open=False):
                    sample_cell=gr.Dropdown(choices=list(FIT+CHECK),value='E4',label='Ô đo TCP')
                    sample_confirm=gr.Checkbox(label='Đã kiểm tra đúng ô, TCP và mốc đo',value=False)
                    sample_status=gr.Textbox(interactive=False); sample_report=gr.JSON()
                    gr.Button('Đọc TCP đang đứng yên').click(capture_pose,[sample_cell,sample_confirm],[sample_status,sample_report])
                    pixel_cell=gr.Dropdown(choices=['E4','B7','I1'],value='E4',label='Ô kiểm chứng pixel')
                    sample_u=gr.Number(label='u (px)'); sample_v=gr.Number(label='v (px)')
                    gr.Button('Ghi pixel đo').click(record_board_pixel,[pixel_cell,sample_u,sample_v,sample_confirm],[sample_status,sample_report])
                    sample_files=gr.File(file_count='multiple'); sample_summary=gr.JSON(); sample_export_status=gr.Textbox()
                    gr.Button('Xuất dữ liệu đo').click(export_board,None,[sample_files,sample_summary,sample_export_status])
            with gr.Tab('03 · Robot / Home',id="robot"):
                gr.Markdown("## 03 · Robot / Home")
                with gr.Accordion("Điều khiển chuyển động",open=True):
                    gr.Markdown("**1. Chọn điểm → 2. Lập tuyến → 3. Xem và xác nhận → 4. Chạy.** Chỉ thử tay gắp rỗng, giám sát tại chỗ. Mô hình gần đúng không bảo đảm tránh va chạm.")
                    with gr.Row():
                        gcell=gr.Dropdown(choices=list(CELLS),value="E4",label="Giao điểm / nguồn")
                        gz=gr.Number(value=50,label="Cộng Z mong muốn (mm)")
                        gs=gr.Dropdown(choices=LINEAR_CHOICES,value=0.1,label="MoveL (m/s)")
                        gjs=gr.Dropdown(choices=JOINT_CHOICES,value=0.15,label="MoveJ (rad/s)")
                    with gr.Row():
                        go=gr.Button("Lập tuyến đến điểm (tự chọn Z)",variant="primary")
                        gh=gr.Button("Lập tuyến về Home",variant="secondary")
                    with gr.Accordion("Thử cả lượt nguồn → đích → Home (không gắp)",open=False):
                        with gr.Row():
                            gdest=gr.Dropdown(choices=list(CELLS),value="E5",label="Ô đích")
                            gcycle=gr.Button("Lập tuyến cả lượt")
                    gsummary=gr.Markdown("Chọn giao điểm, rồi lập tuyến.")
                    groute=gr.State({})
                    gview=gr.HTML("<p>Chưa có tuyến để xem.</p>")
                    gpercent=gr.Slider(0,100,value=0,step=1,label="Xem từng bước (mô hình danh định, không phải mesh thật)")
                    gpercent.change(grid_route_frame,[groute,gpercent],gview)
                    gtoken=gr.State(None)
                    gok=gr.Checkbox(value=False,label="Đã kiểm tra tuyến, khoảng hở toàn thân/tay gắp rỗng, TCP/payload, vùng bảo vệ; có giám sát tại chỗ")
                    gexecute=gr.Button("Chạy tuyến (robot thật)",variant="primary",interactive=False)
                    gr.Markdown("Nút chạy sáng khi đã có tuyến hợp lệ. Nếu chưa xác nhận, chương trình chỉ báo lý do, không gửi lệnh và không xóa tuyến.")
                    gv=gr.Button("Xác nhận TCP đúng trên giao điểm",visible=False)
                    with gr.Accordion("Chi tiết kỹ thuật / JSON / tiến độ 90 điểm",open=False):
                        gr.Markdown("Tốc độ >0,1 m/s hoặc >0,15 rad/s chỉ xem trước. Max tham chiếu 3 m/s và 3,14 rad/s chưa được kiểm chứng. Không tự phục hồi khi lỗi.")
                        gtarget=gr.JSON(label="Pose đích yêu cầu (m, rad)")
                        gresult=gr.JSON(label="Kết quả / trạng thái robot")
                        progress=gr.JSON(label="Tiến độ kiểm chứng 90 điểm")
                    for component in (gcell,gz): component.change(grid_preview,[gcell,gz],gtarget)
                    demo.load(grid_preview,[gcell,gz],gtarget)
                    demo.load(grid_progress,None,progress)
                    plan_outputs=[gsummary,gresult,groute,gview,gpercent,gok,gv,gtoken,gexecute]
                    execute_outputs=[gsummary,gresult,gok,gv,gtoken,gexecute]
                    go.click(grid_run,[gcell,gz,gs,gjs],plan_outputs,queue=False).success(reset_corner,None,houtputs)
                    gh.click(grid_home,[gcell,gz,gs,gjs],plan_outputs,queue=False).success(reset_corner,None,houtputs)
                    gcycle.click(grid_cycle,[gcell,gdest,gz,gs,gjs],plan_outputs,queue=False).success(reset_corner,None,houtputs)
                    gexecute.click(grid_execute,[gtoken,gok],execute_outputs,queue=False)
                    gv.click(grid_verify,gcell,[progress,gv])
                    for component in (gcell,gz,gs,gjs,gdest): component.input(reset_grid,None,plan_outputs)
                    lock_event.success(reset_grid,None,plan_outputs).then(grid_progress,None,progress)
                    bind_event.then(reset_grid,None,plan_outputs).then(grid_progress,None,progress).then(grid_preview,[gcell,gz],gtarget)
                    p_plan_event.then(reset_grid,None,plan_outputs)
                    p_move_event.success(reset_grid,None,plan_outputs)

            with gr.Tab('04 · Tay gắp',id="gripper"):
                gr.Markdown("## 04 · Tay gắp SUSGRIP-2F")
                with gr.Accordion("Điều khiển SUSGRIP-2F",open=True):
                    gr.Markdown("Thử độc lập khi cánh tay đứng yên. Kết nối chỉ đọc, không tự đóng/mở. Tự thử kết nối ban đầu mỗi 3 giây khi rảnh; nút Ngắt phiên dừng tự kết nối. Bấm Đọc trạng thái để cập nhật tab này. Tắt AUC/GUI driver cũ để giải phóng COM. Không cần ngắt COM để chạy tuyến tay gắp rỗng; kiểm tra phản hồi tay gắp và xác nhận tuyến trước khi thực hiện. Dừng vật lý phải sẵn sàng; ngắt COM không phải lệnh dừng.")
                    with gr.Row():
                        grip_mode=gr.Dropdown(choices=[('Robot thật','hardware'),('Mô phỏng','simulation')],value='hardware',label='Chế độ')
                        grip_port=gr.Textbox(value=gripper_settings['port'],label='Cổng COM')
                        grip_id=gr.Number(value=gripper_settings['slave'],precision=0,label='ID Modbus')
                        grip_baud=gr.Number(value=gripper_settings['baud'],precision=0,label='Baud')
                    with gr.Row():
                        grip_connect=gr.Button('Kết nối',variant='primary')
                        grip_read=gr.Button('Đọc trạng thái')
                        grip_disconnect=gr.Button('Ngắt phiên')
                    grip_note=gr.Textbox(value='Chưa kết nối',label='Trạng thái',interactive=False)
                    with gr.Row():
                        grip_position=gr.Number(label='Độ mở đọc từ driver (mm)',interactive=False)
                        grip_obj=gr.Textbox(label='Mã trạng thái vật',interactive=False)
                    with gr.Row():
                        grip_open=gr.Number(value=GRIPPER_PRESETS['open_mm'],precision=0,label='Vị trí mở (mm)')
                        grip_close=gr.Number(value=GRIPPER_PRESETS['close_mm'],precision=0,label='Vị trí đóng (mm)')
                        grip_target=gr.Number(value=GRIPPER_PRESETS['custom_mm'],precision=0,label='Vị trí tùy chọn (mm)')
                    gr.Markdown('Preset mặc định 130 / 1 / 40 mm theo yêu cầu. Không tự gửi lệnh khi mở giao diện hoặc kết nối. Vị trí đóng hết không phải thông số gắp quân đã hiệu chuẩn; chỉ thử khi vùng kẹp thông thoáng.')
                    grip_ok=gr.Checkbox(value=False,label='Đã kiểm tra vùng kẹp, thông số, cánh tay đứng yên và có giám sát')
                    with gr.Row():
                        grip_open_btn=gr.Button('Mở',variant='primary')
                        grip_close_btn=gr.Button('Đóng',variant='primary')
                        grip_go=gr.Button('Đến vị trí')
                    grip_empty=gr.Checkbox(value=False,label='Tay gắp rỗng, không còn chuyển động (để ngắt phiên thật)')
                    with gr.Accordion('Thông số tùy chọn / JSON',open=False):
                        with gr.Row():
                            grip_os=gr.Checkbox(value=False,label='Ghi tốc độ')
                            grip_speed=gr.Number(value=10,precision=0,label='Tốc độ (mm/s)')
                            grip_of=gr.Checkbox(value=False,label='Ghi lực')
                            grip_force=gr.Number(value=10,precision=0,label='Lực (%)')
                        gr.Markdown('Không đánh dấu = giữ nguyên tham số đang có trên thiết bị. Không tự ghi offset, mode hoặc cấu hình bảo vệ.')
                        grip_json=gr.JSON(label='Dữ liệu driver / lỗi')
                    grip_outputs=[grip_note,grip_position,grip_obj,grip_json]
                    demo.load(initial_gripper_status,None,grip_outputs)
                    for component in (grip_mode,grip_port,grip_id,grip_baud):
                        component.change(lambda: (False,False),None,[grip_ok,grip_empty])
                    grip_connect.click(lambda *a:grip_action('connect',*a),[grip_mode,grip_port,grip_id,grip_baud],grip_outputs,queue=False)
                    grip_read.click(lambda:grip_action('read'),None,grip_outputs,queue=False)
                    grip_disconnect.click(lambda x:grip_action('disconnect',x),grip_empty,grip_outputs,queue=False).success(lambda:False,None,grip_empty)
                    for btn,target in [(grip_open_btn,grip_open),(grip_close_btn,grip_close),(grip_go,grip_target)]:
                        btn.click(grip_move_ui,[target,grip_ok,grip_os,grip_speed,grip_of,grip_force,grip_mode,grip_port,grip_id,grip_baud],grip_outputs+plan_outputs+houtputs,queue=False)
            with gr.Tab("Dạy mẫu gắp / đặt"):
                with gr.Accordion("1. Dạy pose gắp và đặt",open=False):
                    gr.Markdown("### 1. Dạy pose gắp và đặt\nDùng Pendant ở tốc độ thấp, kiểm tra vùng thao tác. Thử một quân đứng riêng; ghi TCP ở đúng vị trí kẹp giữ và đúng vị trí đã thả. Không tự hạ robot. Dùng mục Tay gắp để mở/đóng khi robot đứng yên. Có thể dạy cả hai mẫu ngay cùng một ô; không cần mang quân sang ô khác để lấy mẫu.")
                    with gr.Row():
                        teach_role=gr.Radio(choices=[("Gắp đã giữ quân","pick"),("Đặt đã thả quân","place")],value="pick",label="Mẫu cần lưu")
                        teach_cell=gr.Dropdown(choices=list(CELLS),value="E4",label="Ô thực tế")
                    gr.Markdown("Cấu hình dùng chung cho cả hai mẫu. Đổi thông số sẽ bắt đầu bộ mẫu mới; bộ cũ được lưu trong history. Mặc định thử nghiệm 40/33, không gửi lệnh.")
                    with gr.Row():
                        teach_open=gr.Number(value=GRASP_DEFAULTS["open_mm"],precision=0,label="Vị trí mở đã thử (mm)")
                        teach_close=gr.Number(value=GRASP_DEFAULTS["close_mm"],precision=0,label="Lệnh đóng đã thử (mm)")
                    teach_ok=gr.Checkbox(label="Đã kiểm tra đúng ô, Active TCP175, vị trí ngón gắp và giữ/thả quân thực tế",value=False)
                    with gr.Row():
                        teach_save=gr.Button("Ghi TCP thực (chỉ đọc)",variant="primary")
                        teach_read=gr.Button("Xem mẫu đã lưu")
                    teach_summary=gr.Markdown("Chưa đọc mẫu.")
                    with gr.Accordion("Chi tiết mẫu hiệu chuẩn",open=False):
                        teach_json=gr.JSON()
                    teach_event=teach_save.click(teach_grasp,[teach_role,teach_cell,teach_open,teach_close,teach_ok],[teach_summary,teach_json,teach_ok])
                    teach_read.click(read_grasp,None,[teach_summary,teach_json]).then(read_teach_defaults,None,[teach_open,teach_close])
                    demo.load(read_grasp,None,[teach_summary,teach_json]).then(read_teach_defaults,None,[teach_open,teach_close])
                with gr.Accordion("3. Đọc phản hồi giữ/thả (không điều khiển)",open=False):
                    gr.Markdown('Dùng khi tay gắp thật đã dừng và đang kết nối độc lập. Đọc liên tiếp trạng thái tay gắp và TCP/góc khớp UR3e khi đứng yên, lưu log live_evidence. Không gửi lệnh; kết quả chỉ là dấu hiệu, không xác nhận quân đang được giữ.')
                    evidence_phase=gr.Radio(choices=[('Gắp','pick'),('Thả','place')],value='pick',label='Pha kiểm tra')
                    evidence_read=gr.Button('Đọc và phân loại phản hồi')
                    evidence_status=gr.Markdown()
                    evidence_json=gr.JSON()
                    evidence_read.click(read_grasp_evidence,evidence_phase,[evidence_status,evidence_json])
                teach_event.then(reset_grid,None,plan_outputs).then(reset_corner,None,houtputs)
                lock_event.success(read_grasp,None,[teach_summary,teach_json])
                bind_event.then(read_grasp,None,[teach_summary,teach_json])
            with gr.Tab("06 · Khảo sát / Mô phỏng",id="survey"):
                gr.Markdown("## 06 · Khảo sát & mô phỏng")
                with gr.Accordion("3. Bản đồ khả năng tiếp cận (không chuyển động)",open=False):
                    gr.Markdown("Khảo sát 90 × 6 độ cao bằng IK và giới hạn gốc trên UR3e. Robot đứng yên; yêu cầu Remote và không có chương trình điều khiển khác. Màu xanh chỉ là pose ứng viên, không kiểm tra tự va chạm hay vật cản. Bản V7.23 sử dụng dữ liệu này làm ứng viên, kiểm tra lại trên robot trước khi lập tuyến.")
                    with gr.Row():
                        rheight=gr.Dropdown(choices=list(HEIGHTS),value=100,label="Cộng Z (mm)")
                        rcell=gr.Dropdown(choices=list(CELLS),value="E8",label="Xem chi tiết điểm")
                        rscan=gr.Button("Khảo sát 540 pose (không di chuyển)",variant="primary")
                    rmap=gr.HTML()
                    rsummary=gr.JSON(label="Tổng hợp / lỗi truy vấn")
                    rdetail=gr.JSON(label="Chi tiết 6 độ cao của điểm đã chọn")
                    rfiles=gr.File(label="Kết quả khảo sát CSV + JSON",file_count="multiple")
                    with gr.Row():
                        rnote=gr.Textbox(label="Ghi chú vật cản / tự va chạm đã quan sát (tùy chọn)",placeholder="Ví dụ: thân robot chạm tay gắp khi tiếp cận E8 từ ...")
                        rmark=gr.Button("Lưu cảnh báo tại điểm đang chọn")
                    rout=[rmap,rdetail,rsummary,rfiles]
                    rscan.click(reach_scan,[rheight,rcell],rout,queue=False)
                    rmark.click(reach_mark,[rheight,rcell,rnote],rout)
                    for component in (rheight,rcell): component.change(reach_view,[rheight,rcell],rout)
                    demo.load(reach_view,[rheight,rcell],rout)
                    lock_event.success(reach_view,[rheight,rcell],rout)
                    bind_event.then(reach_view,[rheight,rcell],rout)
                with gr.Accordion("4. Lập quỹ đạo mở rộng V7.22 (chỉ mô phỏng)",open=False):
                    gr.Markdown("**Không điều khiển robot.** Mô hình DH UR3e danh định, hình học capsule ước lượng, chưa có mesh chính thức hoặc kích thước tay gắp thực. Kết quả không xác nhận tránh va chạm. Không dùng tuyến này để chạy UR3e thật; mục 2 dùng bộ lập tuyến thích ứng riêng, kiểm tra lại trên controller.")
                    with gr.Row():
                        msource=gr.Dropdown(choices=list(CELLS),value="E8",label="Nguồn")
                        mdest=gr.Dropdown(choices=["Chỉ thử một điểm"]+list(CELLS),value="J0",label="Đích")
                        mh=gr.Dropdown(choices=[20,30,50],value=20,label="Cộng Z thao tác (mm, mô phỏng hover)")
                    mextra=gr.Checkbox(value=False,label="Tìm thêm nghiệm IK danh định (chưa xác nhận trên robot)")
                    with gr.Row():
                        mplan=gr.Button("Lập tuyến Home → nguồn → đích → Home",variant="primary")
                        mcover=gr.Button("Mô phỏng Home → từng điểm → Home (90 điểm)")
                    mstate=gr.State({})
                    mview=gr.HTML()
                    mslider=gr.Slider(0,100,value=0,step=1,label="Vị trí xem trước trên tuyến (%)")
                    mreport=gr.JSON(label="Tuyến thử / khoảng hở mô hình (không phải khoảng hở thực)")
                    mtable=gr.Dataframe(headers=["Ô","Kết quả mô phỏng","+Z trung chuyển","Khoảng hở mô hình (mm)","Cặp hình học gần nhất"],interactive=False)
                    msummary=gr.JSON(label="Tổng hợp 90 tuyến mô phỏng")
                    mfile=gr.File(label="Kết quả mô phỏng JSON")
                    mplan.click(preview_plan,[msource,mdest,mh,mextra],[mstate,mview,mreport,mslider])
                    mslider.change(preview_frame,[mstate,mslider],mview)
                    mcover.click(preview_coverage,mh,[mtable,msummary,mfile])
        refresh = gr.Timer(refresh_seconds,active=True)
        refresh.tick(calibration_display,None,[webcam,keypoints_output,camera_note],queue=False,show_progress="hidden")

    native_camera.start()
    calibration_worker.start()
    demo.queue()
    demo.launch(server_name='127.0.0.1',server_port=int(os.getenv('CALIBRATION_PORT','7861')),**({'css':DASHBOARD_CSS} if CSS_AT_LAUNCH else {}))


if __name__ == '__main__':
    main()

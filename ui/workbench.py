"""Realtime Xiangqi board recognition -> stable BOARD_SNAPSHOT -> Node WebSocket.

Keep the existing project assets beside this file:
  core/chessboard_detector.py
  onnx/pose/4_v6-0301.onnx
  onnx/layout_recognition/nano_v3-0319.onnx
  resources/*.png (optional piece images for the Gradio preview)
"""

import inspect
import json
import os
import threading
import time
from pathlib import Path

import gradio as gr
from system.project_config import (camera_config, camera_intrinsics, robot_config, home_q,
                            susgrip_connection, DEFAULT_SUSGRIP_CONNECTION)
from camera.fixed_camera import FixedCamera, CELLS
from dotenv import load_dotenv
from board.base_registration import BaseRegistration
from board.project_datum import reference_z_mm
from camera.dashboard_camera import camera_health
from ur3e.ur3e_driver import UR3eDriver
from motion.adaptive_board_test import AdaptiveBoardTest, LINEAR_CHOICES, JOINT_CHOICES
from ur3e.live_telemetry import LiveTelemetry
from contextlib import nullcontext
from gripper.gripper_session import GripperSession
from system.task_coordination import PhysicalTaskLock, _try_work
from pick_place.fixed_pick_place_cycle import FixedPickPlaceCycle
from camera.service import VisionService
from camera.realsense_camera import RealSenseCamera
from vision.runtime import VisionRuntime
from vision.worker import LatestWorker
from game_bridge.vision_publisher import WebSocketPublisher
from game_bridge.supervised_game import SupervisedGameBridge
from system.system_status import SystemStatus
from ur3e import ur3e_driver as arm_motion
import atexit
from ui.planner_view import draw_route

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
WS_URL = os.getenv("XIANGQI_WS_URL", "ws://127.0.0.1:3000/ws")
STABLE_FRAMES = int(os.getenv("BOARD_STABLE_FRAMES", "4"))
FIXED_CONFIG = camera_config(ROOT)
fixed = FixedCamera(ROOT / "calibration_v7/board_session.json", FIXED_CONFIG["min_corner_score"], FIXED_CONFIG["max_corner_drift_px"], FIXED_CONFIG["stable_frames"])
task_lock = PhysicalTaskLock()  # caller-side physical tasks/commissioning only; never passed to a driver
vision_lock = threading.RLock()  # camera/model/registered observations


ROUTE_CONFLICT = 'ROUTE_CONFLICT: tuyến vật lý/hiệu chuẩn đang sử dụng điều kiện hiện tại; chưa nhận tác vụ.'

vision_service = VisionService()
intrinsics = camera_intrinsics(ROOT, FIXED_CONFIG)
# Compare actual saved preprocessing, not a session identifier.
if fixed.data.get('corners') is not None and ('intrinsics' not in fixed.data or fixed.data['intrinsics'] != intrinsics):
    fixed.data.update(corners=None, image_wh=None, samples={}, board_pixel_checks={})
registration = BaseRegistration(ROOT, fixed, intrinsics)
robot_driver = UR3eDriver(ROOT)
board_test = AdaptiveBoardTest(registration,robot_driver)
live_telemetry=LiveTelemetry()
atexit.register(live_telemetry.close)

gripper=GripperSession()
gripper_settings = dict(DEFAULT_SUSGRIP_CONNECTION)
gripper_config_error = None
try:
    gripper_settings = susgrip_connection(ROOT)
except Exception as exc:
    gripper_config_error = str(exc)  # no fallback auto-connect on invalid configuration
def close_gripper_at_exit():
    # Preserve task/connection lifetime on process exit, without a driver-level shared lock.
    with task_lock:
        gripper.close()

atexit.register(close_gripper_at_exit)
fixed_cycle=FixedPickPlaceCycle(registration,robot_driver,gripper,
                               snapshot_provider=lambda src,dst,**kw: vision_runtime.manual_cycle_snapshot(src,dst,**kw))



publisher = WebSocketPublisher(WS_URL, vision_service)
vision_runtime = VisionRuntime(ROOT, FIXED_CONFIG, vision_service, fixed, registration, intrinsics,
                               task_lock, vision_lock, publisher, STABLE_FRAMES)
onnx_worker = LatestWorker('onnx-board', vision_service, vision_runtime.process, on_missing=vision_runtime.missing)
yolo_worker = LatestWorker('yolo-pieces', vision_service, vision_runtime.yolo.process, interval=2.0)

def vision_health():
    return {'camera':native_camera.status(), 'onnx':onnx_worker.status(), 'yolo':yolo_worker.status(),
            'publisher':publisher.status_text()}

def vision_display():
    try:
        raw = vision_service.fresh().frame
    except ValueError:
        raw = None
    outputs = onnx_worker.display()
    if outputs is None:
        outputs = (None,None,[], '<p>Chưa có kết quả ONNX mới.</p>', onnx_worker.status().get('note',''), publisher.status_text())
    return (raw, *outputs)

def invalidate_manual_plans():
    board_test.clear()

def read_admission_status():
    reasons = ['Chưa tích hợp bộ thực thi game thật.']
    flags = {}
    try:
        safety = robot_config(ROOT)['safety']
        flags = {k:safety.get(k) for k in ('enable_motion','tcp_payload_verified','collision_review_verified')}
        if any(v is not True for v in flags.values()):
            reasons.append('Cấu hình motion/TCP-payload/collision chưa xác minh.')
    except Exception as exc:
        reasons.append('Cấu hình robot: '+str(exc))
    session = gripper.session_status()
    if session.get('blocker'):
        reasons.append(session['blocker'])
    # Saved registration is immutable in runtime; inspect it outside inference lock.
    camera = registration.camera_status(live_check=False)
    busy = not vision_lock.acquire(blocking=False)
    if busy:
        camera['live_camera_warning'] = 'ONNX đang bận; chưa kiểm tra ảnh trực tiếp.'
        reasons.append('Camera/hiệu chuẩn đang cập nhật; chưa có kết luận mới.')
    else:
        try:
            vision_service.fresh()
            fixed.locked()
            if onnx_worker.status().get('lock_ok') is not True:
                raise ValueError('Chưa có kiểm tra khóa ONNX mới trên phiên camera hiện tại.')
            camera['live_camera_check'] = True
        except ValueError as exc:
            camera['live_camera_check'] = False
            camera['live_camera_warning'] = str(exc)
        finally:
            vision_lock.release()
    reasons.extend(camera.get('reasons') or [])
    return {'reasons':list(dict.fromkeys(reasons)), 'busy':bool(busy or task_lock.active),
            'safety_flags':flags,'calibration':{'reasons':[],'scope':'board registration reported under camera'},
            'camera':camera,'gripper_session':session}


system_status = SystemStatus(robot_driver.connection_status,
                             gripper.connection_status, read_admission_status, vision_status=vision_health)
game_bridge = SupervisedGameBridge(WS_URL, task_lock, status_provider=system_status.collect, admission_provider=read_admission_status)



def dashboard_camera_status():
    native = '**D435i:** ' + native_camera.status() + '  \n'
    if not vision_lock.acquire(blocking=False):
        return native + vision_service.status()
    try:
        return native + camera_health(fixed)
    finally:
        vision_lock.release()


def dashboard_tab(value):
    return gr.Tabs(selected=value)


























def grid_preview(cell,z):
    with vision_lock:
        try: return board_test.preview(cell,z)
        except Exception as e: return {'error':str(e)}


def grid_progress():
    with vision_lock:
        try: return board_test.progress()
        except Exception as e: return {'error':str(e)}


def live_robot_read(enabled):
    try:
        ip=robot_driver.direct_config_status()['robot_ip']
        return live_telemetry.read(enabled,ip,reference_z_mm())
    except Exception as e:return None,None,None,None,str(e)


def dashboard_telemetry(enabled):
    z, above, speed, scale, status = live_robot_read(enabled)
    if z is None:
        summary = "**RTDE:** " + ("Chưa có dữ liệu mới" if enabled else "Tắt theo dõi Z")
    else:
        summary = f"**Z Base:** {z:.3f} mm · **Z so với mốc dự án:** {above:.3f} mm · **TCP:** {speed:.4f} m/s · **Scaling:** {scale:.1f}%"
    return z, above, speed, scale, status, summary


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
        board_test.clear()
        if game_bridge.reserved(): result={'error':'Trận đấu đang giữ quyền điều phối thiết bị.'}
        else: result=board_test.plan(cell,z,speed,home=home,joint_speed=joint_speed)
        return grid_plan_output(result)


def grid_home(cell,z,speed,joint_speed): return grid_run(cell,z,speed,joint_speed,True)


def grid_cycle(cell,dest,z,speed,joint_speed):
    with _try_work(task_lock, ROUTE_CONFLICT):
        board_test.clear()
        if game_bridge.reserved(): result={'error':'Trận đấu đang giữ quyền điều phối thiết bị.'}
        else: result=board_test.plan(cell,z,speed,destination=dest,joint_speed=joint_speed)
        return grid_plan_output(result)


def empty_tool_result(token,exc):
    return {'stage':'empty_tool_feedback','error':str(exc),'plan_id':token,'reached':False,'motion_command_attempted':False,'motion_accepted':False}


def grid_execute(token,ok):
    with _try_work(task_lock, ROUTE_CONFLICT):
        if game_bridge.reserved():
            board_test.clear(); result={'error':'Trận đấu đang giữ quyền điều phối thiết bị; lập tuyến mới sau khi kết thúc phiên.','reached':False,'motion_command_attempted':False}
        elif not board_test.can_review(token) or not ok:
            result=board_test.execute_reviewed(token,False)
        else:
            try:
                gripper.require_empty_idle_feedback()
            except Exception as exc:
                result=empty_tool_result(token,exc)
            else:
                result=board_test.execute_reviewed(token,ok)
        retained=token if board_test.can_review(token) else None
        return grid_summary(result),result,False,gr.update(visible=False),retained,gr.update(interactive=bool(retained))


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




def reset_grid():
    with task_lock: board_test.clear()
    return grid_plan_output({})
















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
            if physical_action and game_bridge.reserved():
                raise RuntimeError('Trận đấu đang giữ quyền điều phối thiết bị; không chen lệnh tay gắp thủ công.')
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
                    board_test.clear()
                    plan_invalidated = True
                info=gripper.move(target,task_preflight=robot_driver.require_stationary,confirmed=confirmed,speed=speed if override_speed else None,force=force if override_force else None,expected_config=session_config)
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
            return note,status.get('position_mm'),status.get('object_state','--'),info
    except Exception as e:
        return 'Lỗi: '+str(e)+' | Không tự thử lại lệnh chuyển động. Nếu lệnh đã gửi, không suy ra đã dừng.',None,'--',{'error':str(e),'grasp_verified':False,'plan_invalidated':plan_invalidated}


def grip_plan_ui(info):
    # Server plans were already invalidated inside the physical command scope.
    # Update only display outputs; do not reset state or re-enter task admission.
    if isinstance(info,dict) and info.get('plan_invalidated') is True:
        return grid_plan_output({})
    return tuple(gr.skip() for _ in range(9))


def grip_move_ui(*args):
    result = grip_action('move', *args)
    return (*result, *grip_plan_ui(result[3]))


def initial_gripper_status():
    session = gripper.session_status()
    if session['driver_initialized']:
        return grip_action('read')
    note = session['blocker'] or 'Chưa kết nối'
    return note, None, '--', {'session': session}
















def preview_fixed_cycle(src, dst):
    try:
        with _try_work(task_lock, ROUTE_CONFLICT):
            if game_bridge.reserved(): raise RuntimeError('Trận đấu đang giữ quyền điều phối thiết bị; chưa lập tuyến.')
            report = fixed_cycle.preview(src, dst)
        return '**Đã lập tuyến native; không gửi lệnh chuyển động.**', report
    except Exception as exc:
        return '**Lỗi lập tuyến:** '+str(exc), {'error':str(exc),'motion_authorized':False}


def execute_fixed_cycle(src, dst, op, cl, hold, release,confirmed):
    try:
        # Coordinate the retained app task boundaries and observation epochs.
        with _try_work(task_lock, ROUTE_CONFLICT):
            if game_bridge.reserved(): raise RuntimeError('Trận đấu đang giữ quyền điều phối thiết bị; không chen chu trình thủ công.')
            invalidate_manual_plans()
            result = fixed_cycle.execute(src,dst,confirmed=confirmed,
                                         params=dict(open_mm=op,close_mm=cl,hold_mm=hold,release_mm=release))
        if result.get('completed') is True:
            return f'**Hoàn thành {src} → {dst}; đã về Home.**', result
        return '**Chưa hoàn thành:** '+str(result.get('error',result.get('status'))),result
    except Exception as exc:
        return '**Lỗi chu trình:** '+str(exc),{'error':str(exc),'completed':False}


DASHBOARD_CSS = (ROOT / "ui" / "dashboard.css").read_text(encoding="utf-8")
# UI presets only: do not write to the hardware on startup or on connect.
GRIPPER_PRESETS = json.loads((ROOT / "config" / "gripper_ui_presets.json").read_text(encoding="utf-8"))
IMAGE_VIEWER_JS = (ROOT / "ui" / "image_viewer.js").read_text(encoding="utf-8")

# Disable the in-component fullscreen layer, which can escape the image column.
# Gradio 4/5 and 6 expose different constructor options.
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


def nav_handler(page_id):
    def select(evt: gr.SelectData):
        return dashboard_tab(page_id) if evt.selected else gr.skip()
    return select

# Acquisition is owned by the Python runtime, not by browser sessions.
native_camera = RealSenseCamera(FIXED_CONFIG['realsense'], vision_service.observe)
def close_vision_services():
    native_camera.close()
    onnx_worker.close()
    yolo_worker.close()
    system_status.close()
atexit.register(close_vision_services)

# Gradio 4/5 accept CSS on Blocks; Gradio 6 moved it to launch().
CSS_AT_LAUNCH = "css" in inspect.signature(gr.Blocks.launch).parameters
BLOCK_STYLE = {} if CSS_AT_LAUNCH else {"css": DASHBOARD_CSS}
NAV_ITEMS = [("01 Camera", "camera"),
             ("03 Robot / Home", "robot"), ("04 Tay gắp", "gripper"),
             ("08 Gắp đặt thật Z 5,75", "pick_fixed")]

with gr.Blocks(title="Xiangqi UR3e | Dashboard V7.27", fill_width=True, **BLOCK_STYLE) as demo:
    with gr.Column(elem_id="dashboard-header"):
        gr.Markdown("# XIANGQI · UR3e  /  V7.27\nĐiều khiển cục bộ · Một camera · Game Server điều phối", elem_id="dashboard-brand")
        telemetry_summary=gr.Markdown("**RTDE:** Tắt theo dõi Z",elem_id="telemetry-summary")
        # Real native tab bar in its own header, independent from the camera and controls.
        nav_tabs = []
        with gr.Tabs(selected="camera", elem_id="dashboard-nav"):
            for label, page_id in NAV_ITEMS:
                with gr.Tab(label, id=page_id) as nav_tab:
                    gr.Markdown("", visible=False)
                nav_tabs.append((nav_tab, page_id))
    with gr.Row(elem_id="dashboard-workspace", equal_height=False):
        with gr.Column(scale=5,min_width=320,elem_id="dashboard-camera"):
            gr.Markdown("### Quan sát & trạng thái", elem_classes=["section-title"])
            camera_health_status=gr.Markdown("Chưa nhận ảnh camera.",elem_id="camera-health")
            with gr.Accordion("Robot · RTDE (Z, tốc độ · chỉ đọc)",open=False,elem_id="robot-telemetry"):
                live_enabled=gr.Checkbox(value=False,label="Theo dõi Z và tốc độ thực qua RTDE (chỉ đọc)")
                with gr.Row():
                    live_z=gr.Number(label="Z Base (mm)",interactive=False)
                    live_above=gr.Number(label="Z so với mốc dự án (mm)",interactive=False)
                with gr.Row():
                    live_speed=gr.Number(label="TCP (m/s)",interactive=False)
                    live_scale=gr.Number(label="Speed scaling (%)",interactive=False)
                live_status=gr.Textbox(label="Trạng thái RTDE",interactive=False)
                live_outputs=[live_z,live_above,live_speed,live_scale,live_status,telemetry_summary]
            with gr.Accordion("Camera nguồn · RealSense D435i",open=True,elem_id="raw-camera-panel"):
                camera_input=dashboard_image(label="D435i RGB · tự kết nối",type="numpy",interactive=False,height=180,elem_id="camera-input")
                image_zoom("camera-input")
            keypoints_output=dashboard_image(label="Ảnh camera + ONNX / lưới 90 điểm / A0",height=280,interactive=False,elem_id="camera-overlay")
            image_zoom("camera-overlay")
            gr.Markdown("A0 đỏ · Các góc khác xanh dương · Lưới xanh khi kiểm tra khóa đạt. Ảnh có thể bị che khi robot thao tác.",elem_classes=["small-note"])
            live_timer=gr.Timer(0.5,active=True)
            live_timer.tick(dashboard_telemetry,live_enabled,live_outputs,queue=False,show_progress="hidden")
            live_enabled.change(dashboard_telemetry,live_enabled,live_outputs,queue=False,show_progress="hidden")
            camera_timer=gr.Timer(1.0,active=True)
            camera_timer.tick(dashboard_camera_status,None,camera_health_status,queue=False,show_progress="hidden")
        with gr.Column(scale=7,min_width=320,elem_id="dashboard-controls"):
            with gr.Tabs(selected="camera",elem_id="dashboard-pages") as pages:
                with gr.Tab('01 · Camera / YOLO',id="camera"):
                    gr.Markdown("## 01 · Camera & nhận diện\nDữ liệu chuẩn chỉ đọc. Khi cần hiệu chuẩn, đóng ứng dụng và mở start_calibration.bat.")
                    with gr.Accordion("Nhận diện bàn cờ / game",open=True):
                        rectified_output=dashboard_image(label="Ảnh chỉnh phối cảnh",height=280,interactive=False,elem_id="camera-rectified")
                        image_zoom("camera-rectified")
                        board_output=gr.HTML(elem_id="recognized-board")
                        with gr.Accordion("Dữ liệu nhận diện / WebSocket",open=False):
                            labels_output=gr.Dataframe(headers=[f"Cột {i + 1}" for i in range(9)],interactive=False,wrap=True)
                            timing_output=gr.Textbox(label="Chẩn đoán",interactive=False)
                            socket_output=gr.Textbox(label="WebSocket",interactive=False)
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
                        go.click(grid_run,[gcell,gz,gs,gjs],plan_outputs,queue=False)
                        gh.click(grid_home,[gcell,gz,gs,gjs],plan_outputs,queue=False)
                        gcycle.click(grid_cycle,[gcell,gdest,gz,gs,gjs],plan_outputs,queue=False)
                        gexecute.click(grid_execute,[gtoken,gok],execute_outputs,queue=False)
                        for component in (gcell,gz,gs,gjs,gdest): component.input(reset_grid,None,plan_outputs)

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
                            btn.click(grip_move_ui,[target,grip_ok,grip_os,grip_speed,grip_of,grip_force,grip_mode,grip_port,grip_id,grip_baud],grip_outputs+plan_outputs,queue=False)
                with gr.Tab("08 · Gắp đặt thật Z 5,75",id="pick_fixed"):
                    gr.Markdown("## 08 · Gắp đặt độc lập · Z Base 5,75 mm")
                    gr.Markdown("Chu trình mới, dùng tọa độ bàn và hai thiết bị hiện có. Không dùng hồ sơ tuyến hoặc mẫu dạy của chu trình cũ. Tốc độ, TCP và Home giữ nguyên.")
                    with gr.Row():
                        fixed_src=gr.Dropdown(choices=list(CELLS),value="E4",label="Ô nguồn")
                        fixed_dst=gr.Dropdown(choices=list(CELLS),value="E5",label="Ô đích")
                        gr.Number(value=5.75,interactive=False,label="Z Base gắp/thả (mm)")
                    gr.Markdown("Nhập thông số SUSGRIP đã kiểm chứng thực tế. Không tự ghi tốc độ/lực; không lấy mẫu dạy cũ.")
                    with gr.Row():
                        fixed_open=gr.Number(value=None,precision=0,label="Lệnh mở (mm)")
                        fixed_close=gr.Number(value=None,precision=0,label="Lệnh đóng (mm)")
                    with gr.Row():
                        fixed_hold=gr.Number(value=None,precision=0,label="Độ mở khi giữ quân đã đo (mm)")
                        fixed_release=gr.Number(value=None,precision=0,label="Độ mở khi đã thả đã đo (mm)")
                    gr.Markdown("Lập tuyến là tùy chọn, chỉ truy vấn native, không phát lệnh. Chạy thật hiện chưa tích hợp dữ liệu bàn thật và đánh giá tuyến mang quân; chưa phát lệnh thiết bị. Không yêu cầu định dạng file của chu trình cũ.")
                    fixed_ok=gr.Checkbox(value=False,label="Xác nhận bố trí và giám sát tại chỗ")
                    with gr.Row():
                        fixed_preview=gr.Button("Lập tuyến Z 5,75 (không di chuyển)")
                        fixed_run=gr.Button("Chạy gắp đặt thật",variant="primary")
                    fixed_preview_status=gr.Markdown("Chưa lập tuyến.")
                    fixed_preview_json=gr.JSON(label="Tuyến native / không phải xác minh vật lý")
                    fixed_status=gr.Markdown("Chưa chạy.")
                    fixed_json=gr.JSON(label="Nhật ký chu trình mới")
                    fixed_preview.click(preview_fixed_cycle,[fixed_src,fixed_dst],[fixed_preview_status,fixed_preview_json],queue=False,api_name=False)
                    fixed_run.click(execute_fixed_cycle,[fixed_src,fixed_dst,fixed_open,fixed_close,fixed_hold,fixed_release,fixed_ok],[fixed_status,fixed_json],queue=False,api_name=False)
                    for comp in (fixed_src,fixed_dst,fixed_open,fixed_close,fixed_hold,fixed_release):
                        comp.change(lambda: (False,"Chưa lập tuyến.",{},"Chưa chạy.",{}),None,[fixed_ok,fixed_preview_status,fixed_preview_json,fixed_status,fixed_json],queue=False)
    for nav_tab, page_id in nav_tabs:
        nav_tab.select(nav_handler(page_id),None,pages,queue=False,show_progress="hidden",trigger_mode="always_last")
    camera_refresh = gr.Timer(0.5, active=True)
    camera_refresh.tick(vision_display, None, [camera_input,keypoints_output,rectified_output,labels_output,board_output,timing_output,socket_output], queue=False, show_progress="hidden")

if __name__ == "__main__":
    game_bridge.start()
    system_status.start()
    native_camera.start()
    onnx_worker.start()
    yolo_worker.start()
    # Existing initial read-only auto-connect may block on serial; do not gate camera/UI startup.
    threading.Thread(target=gripper.connect_at_startup, args=(gripper_settings,),
                     kwargs={'config_error':gripper_config_error}, name='susgrip-startup', daemon=True).start()
    demo.queue()
    demo.launch(server_name="127.0.0.1",server_port=int(os.getenv("GRADIO_PORT","7860")), **({"css": DASHBOARD_CSS} if CSS_AT_LAUNCH else {}))

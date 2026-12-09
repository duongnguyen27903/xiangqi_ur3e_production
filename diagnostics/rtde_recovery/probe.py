"""Actual production recovery + planner/native queries, NO physical commands.
No game server, UI, gripper session, or automatic recovery of movement.
"""
from pathlib import Path
import argparse,json,logging,sys,time
from datetime import datetime,timezone
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[2]; HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
LOG=logging.getLogger('recovery_probe')

def run(args,folder):
    from system.runtime import Runtime
    from ur3e import ur3e_driver as arm_state
    from ur3e.connection_health import RTDETransientError,receive_fault
    from pick_place.task_manager import TaskManager
    from calibration_data.store import write_mapping
    from pick_place.scene_observation import compatible_before
    runtime=Runtime(ROOT); driver=runtime.robot_driver; cycle=runtime.fixed_cycle
    try:
        ip=driver.direct_config_status()['robot_ip']; status=driver.connection_status()
        LOG.info('INITIAL %s',status)
        if status.get('ready') is not True:raise RuntimeError('Initial robot not ready: '+str(status))
        recorded=json.loads(args.route.read_text(encoding='utf-8-sig'))['route']
        if recorded['robot_ip']!=ip or recorded.get('motion_authorized') is not False or recorded.get('native_validated') is not False:
            raise RuntimeError('Expected recorded, unapproved offline route with matching IP')
        src,dst=recorded['source'],recorded['destination']; scene_dst=args.capture_partner if dst=='CAPTURE_DROP' else dst
        xy=[1000*x for x in recorded['pick_pose_m_rad'][:2]]
        runtime.system_status.start()
        if not args.no_vision:
            for service in (runtime.camera,runtime.onnx_worker,runtime.yolo_worker):service.start()
            deadline=time.monotonic()+90
            while time.monotonic()<deadline:
                if runtime.onnx_worker.status().get('lock_ok') is True and runtime.yolo_worker.status().get('state')=='recognized':
                    runtime.raw.fresh();break
                time.sleep(.5)
            else:raise TimeoutError('Vision warmup failed: '+str(runtime.vision_health()))
            LOG.info('VISION_READY %s',runtime.vision_health())
        elif args.live_scene:raise ValueError('--live-scene requires camera workers')
        previous=None
        def attempt(number,logical_id,recovery_id):
            nonlocal previous
            result={'cycle_id':uuid4().hex,'status':'blocked','stage':'preflight','events':[],
                    'completed':False,'home_reached':False,'motion_command_attempted':False,'gripper_command_attempted':False,
                    'task_id':logical_id,'recovery_id':recovery_id,'attempt':number,'diagnostic_only':True,'motion_authorized':False}
            try:
                drop=cycle.capture_endpoint() if dst=='CAPTURE_DROP' else None
                reference=runtime.registration.reference_geometry(); source_xy=xy
                if args.live_scene:
                    rows,stamp=cycle._scene(src,scene_dst,after=time.monotonic(),check_occupancy=not bool(drop))
                    if previous is not None and not compatible_before(previous,rows,src):raise RuntimeError('Live scene changed')
                    if previous is None:previous=rows
                    source_xy=rows['centers_mm'][src]
                result['stage']='device_snapshot'
                with driver.receive(ip) as rr:
                    p,q,_=arm_state.state(rr,True)
                    if args.inject_once and number==1:
                        LOG.warning('INJECT_READ_FAULT before control; not a physical disconnect')
                        receive_fault(rr,'Injected diagnostic Receive invalidation')
                    result['stage']='offline_planning'; begin=time.monotonic()
                    plan=cycle._plan(src,dst,drop=drop,source_xy_mm=source_xy,start_state=(p.copy(),q.copy()))
                    LOG.info('PLAN elapsed_s=%.3f',time.monotonic()-begin)
                    if plan['robot_ip']!=ip or plan['board_reference']!=reference:raise RuntimeError('Reference/IP changed')
                    arm_state.state(rr,True)
                    result['stage']='native_validation'
                    with driver.control(ip) as ctl:
                        begin=time.monotonic(); evidence=cycle._validate_native(plan,rr,ctl)
                        LOG.info('NATIVE elapsed_s=%.3f evidence=%s',time.monotonic()-begin,evidence)
                        if evidence.get('native_validated') is not True:raise RuntimeError('Native validation failed')
                        arm_state.state(rr,True)
                    arm_state.state(rr,True)
                if args.live_scene:
                    result['stage']='scene_recheck'
                    current,new_stamp=cycle._scene(src,scene_dst,after=stamp,check_occupancy=not bool(drop))
                    if not compatible_before(rows,current,src):raise RuntimeError('Live scene changed after validation')
                result.update(status='complete',stage='diagnostic_complete',completed=True,native_evidence=evidence)
            except Exception as exc:
                LOG.exception('ATTEMPT_FAIL %s',number)
                result.update(error=str(exc),error_kind='RTDE_TRANSIENT' if isinstance(exc,RTDETransientError) else type(exc).__name__)
            write_mapping(folder/(result['cycle_id']+'.json'),result)
            return result
        with runtime.task_lock,cycle._admit():
            result=TaskManager(max_attempts=3).run(attempt,lambda:driver.connection_manager.recover(expected_ip=ip,cancelled=lambda:False),
                 cancelled=lambda:False,progress=lambda p:LOG.info('TASK_PHASE %s',p),persist=lambda a:write_mapping(folder/'recovery.json',a))
        LOG.info('FINAL %s',result)
        if result.get('completed') is not True:raise RuntimeError(result.get('error','Diagnostic failed'))
        if args.inject_once and len(result.get('recovery_attempts',[]))<2:raise RuntimeError('Injected failure did not exercise retry')
    finally:
        runtime.close()
        for name in ('camera','onnx_worker','yolo_worker'):
            thread=getattr(getattr(runtime,name),'_thread',None)
            if thread is not None and thread.is_alive():raise RuntimeError('Service still active: '+name)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--no-vision',action='store_true');p.add_argument('--inject-once',action='store_true');p.add_argument('--live-scene',action='store_true')
    p.add_argument('--capture-partner',default='C1');p.add_argument('--route',type=Path,default=ROOT/'diagnostics/rtde_session_probe/failed_route.json')
    a=p.parse_args()
    print('Stop production/server/other clients. Robot stationary at measured Home; workcell clear; supervise pendant.')
    print('No move/gripper command. RTDE Control script may be started/stopped for queries only.')
    if input('Type READY: ').strip()!='READY':return 2
    folder=HERE/'logs'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ');folder.mkdir(parents=True)
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(threadName)s %(levelname)s %(name)s %(message)s',handlers=[logging.FileHandler(folder/'probe.log',encoding='utf-8'),logging.StreamHandler(sys.stdout)])
    try:run(a,folder)
    except BaseException:
        LOG.exception('RESULT=FAIL_DIAGNOSTIC_ONLY');print('Log:',folder);return 1
    LOG.info('RESULT=PASS_DIAGNOSTIC_ONLY; no motion authorization');print('Log:',folder);return 0
if __name__=='__main__':raise SystemExit(main())

"""Additional real-hardware diagnostics. No task execution, move, or gripper actuation.
Uses production Runtime composition but never starts its command ingress (game bridge/UI).
"""
from contextlib import contextmanager, ExitStack
from concurrent.futures import ThreadPoolExecutor
import json
import logging
import threading
import time
from pathlib import Path

from probe import ROOT, LOG, checkpoint, snapshot, load_route


class ReceiverEvents(logging.Handler):
    """Count actual lifecycle events, including an idle automatic replacement."""
    def __init__(self):
        super().__init__()
        self.opens = 0
        self.closes = 0

    def emit(self, record):
        msg = record.getMessage()
        if msg.startswith('RTDE_RECEIVE_OPEN '):
            self.opens += 1
        elif msg == 'RTDE_RECEIVE_CLOSE':
            self.closes += 1


class Monitors:
    """Collect provider errors, including errors returned instead of raised.
    Busy/ready=False during an owned Control session is not a disconnect.
    """
    def __init__(self, driver, ip, telemetry, *, system_status=None, vision=None):
        from board.project_datum import reference_z_mm
        self.driver, self.ip, self.telemetry = driver, ip, telemetry
        self.reference = reference_z_mm()
        self.system_status, self.vision = system_status, vision
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.errors = []
        self.threads = []
        self.started_status = False
        self.saved_provider = None
        self.vision_ready = False

    def fault(self, name, value):
        message = f'{name}: {value}'
        with self.lock:
            if not self.errors:
                LOG.error('FIRST_MONITOR_FAULT %s', message)
            if len(self.errors) < 100:
                self.errors.append(message)

    def check(self):
        with self.lock:
            if self.errors:
                raise RuntimeError('Monitoring detected failure: '+self.errors[0])

    def status(self):
        try:
            result = self.driver.connection_status()
        except Exception as exc:
            self.fault('status', repr(exc))
            raise
        LOG.info('monitor.status result=%s', result)
        if result.get('connected') is not True or result.get('rtde_state_ok') is not True or result.get('error'):
            self.fault('status', result)
        return result

    def read_telemetry(self):
        value = self.telemetry.read(True, self.ip, self.reference)
        LOG.info('monitor.telemetry result=%s', value)
        if value[0] is None:
            self.fault('telemetry', value)

    def health(self):
        if self.vision is not None:
            value = self.vision.vision_health()
            LOG.info('vision.health %s', value)
            if self.vision_ready:
                for name in ('onnx', 'yolo'):
                    if value[name].get('state') == 'error':
                        self.fault('vision.'+name, value[name])
        if self.system_status is not None:
            LOG.info('system_status.collect %s', self.system_status.collect())

    def loop(self, name, interval, fn):
        while not self.stop.is_set():
            try:
                with checkpoint('monitor.'+name):
                    fn()
            except Exception as exc:
                self.fault(name, repr(exc))
                return
            self.stop.wait(interval)

    def start(self):
        # Test 9 uses the real production SystemStatus._poll threads. Wrap only
        # the arm provider to record its return, preserving its implementation.
        if self.system_status is not None:
            self.saved_provider = self.system_status._providers['arm']
            self.system_status._providers['arm'] = self.status
            self.started_status = True
            self.system_status.start()
            entries = []
        else:
            entries = [('status', 3.0, self.status)]
        entries += [('telemetry', .5, self.read_telemetry)]
        if self.vision is not None:
            entries += [('health', 3.0, self.health)]
        for name, interval, fn in entries:
            thread = threading.Thread(target=self.loop, args=(name, interval, fn), name='probe-'+name, daemon=True)
            self.threads.append(thread)
            thread.start()

    def close(self):
        self.stop.set()
        if self.started_status:
            self.system_status.close()
            for thread in self.system_status._threads:
                thread.join(8)
            if any(t.is_alive() for t in self.system_status._threads):
                self.fault('shutdown', 'SystemStatus worker did not stop')
            else:
                self.system_status._providers['arm'] = self.saved_provider
        for thread in self.threads:
            thread.join(8)
        if any(t.is_alive() for t in self.threads):
            self.fault('shutdown', 'Monitor worker did not stop')
        else:
            self.telemetry.close()


@contextmanager
def measured(name):
    start = time.process_time()
    try:
        with checkpoint(name):
            yield
    finally:
        LOG.info('CPU_TIME %s process_cpu_ms=%.3f (all process threads)', name, (time.process_time()-start)*1000)


def initial_status(driver):
    with checkpoint('driver.connection_status'):
        result = driver.connection_status()
        LOG.info('initial_status=%s', result)
        if result.get('ready') is not True:
            raise RuntimeError(f'Initial device not ready: {result}')


def channel_check(rr, name):
    with checkpoint(name):
        connected = rr.isConnected()
        LOG.info('receive_connected=%s', connected)
        if not connected:
            raise RuntimeError('RTDE Receive disconnected at '+name)


def hold_owned(driver, rr, ctl, seconds, monitors):
    with checkpoint('control_active_hold'):
        deadline = time.monotonic()+seconds
        while time.monotonic()<deadline:
            monitors.check()
            driver.require_owned_stationary(ctl, rr)
            time.sleep(.25)


def control_phase(driver, arm_state, ip, rr, plan, cycle, args, monitors):
    from geometry.pose_math import vec
    monitors.check()
    snapshot(arm_state, rr, 'before_control')
    with checkpoint('driver.control / lifecycle'):
        LOG.info('CONTROL_ENTER_REQUEST')
        with driver.control(ip) as ctl:
            LOG.info('CONTROL_ENTER_RETURN receive_connected=%s control_connected=%s script_running=%s', rr.isConnected(), ctl.isConnected(), ctl.isProgramRunning())
            channel_check(rr, 'immediately_after_control_enter')
            if plan is None:
                with checkpoint('require_owned_stationary'):
                    driver.require_owned_stationary(ctl, rr)
                with checkpoint('check_tcp'):
                    driver.check_tcp(ctl, vec(driver.direct_config_status()['expected_tcp_offset_m_rad']))
            else:
                with measured('FixedPickPlaceCycle._validate_native'):
                    evidence = cycle._validate_native(plan, rr, ctl)
                    LOG.info('native_evidence=%s', evidence)
                    if evidence.get('native_validated') is not True:
                        raise RuntimeError('Native validation did not report success')
                    LOG.warning('Native evidence is diagnostic only, not physical clearance or motion authorization.')
            snapshot(arm_state, rr, 'after_native_or_guard')
            hold_owned(driver, rr, ctl, args.hold, monitors)
            LOG.info('CONTROL_EXIT_REQUEST')
        LOG.info('CONTROL_EXIT_RETURN receive_connected=%s', rr.isConnected())
    snapshot(arm_state, rr, 'after_control_close')
    monitors.check()


def start_vision(runtime, args, monitors):
    # Actual camera, actual ONNX and YOLO workers, no simulated images.
    for service in (runtime.camera, runtime.onnx_worker, runtime.yolo_worker):
        service.start()
    with checkpoint('vision_warmup'):
        deadline = time.monotonic()+args.vision_timeout
        while time.monotonic()<deadline:
            monitors.check()
            try:
                runtime.raw.fresh()
            except ValueError:
                time.sleep(.5)
                continue
            onnx, yolo = runtime.onnx_worker.status(), runtime.yolo_worker.status()
            if onnx.get('lock_ok') is True and yolo.get('state') == 'recognized':
                LOG.info('vision_ready onnx=%s yolo=%s', onnx, yolo)
                monitors.vision_ready = True
                return
            time.sleep(.5)
        raise RuntimeError('Vision warmup failed: '+str(runtime.vision_health()))


def gripper_read(runtime):
    with checkpoint('SUSGRIP.connect_at_startup/read_only'):
        if runtime.gripper_config_error or not runtime.gripper_settings.get('auto_connect'):
            raise RuntimeError('Test 9 needs existing hardware auto-connect configuration: '+str(runtime.gripper_config_error))
        runtime.gripper.connect_at_startup(runtime.gripper_settings, config_error=runtime.gripper_config_error)
        deadline = time.monotonic()+15
        while runtime.gripper.config is None and time.monotonic()<deadline:
            time.sleep(.5)
        config = runtime.gripper.config
        if not config or config[0] != 'hardware':
            raise RuntimeError('SUSGRIP hardware connection missing: '+str(runtime.gripper.session_status()))
        info, baseline = runtime.fixed_cycle._grip_read(config)
        LOG.info('gripper_read_only status=%s baseline=%s', info['status'], baseline)
        if info['status']['object_code'] != 0 or info['status']['object_state'] != 'NONE':
            raise RuntimeError('Gripper feedback does not indicate empty')


def planned_task(runtime, arm_state, recorded, args, monitors, *, live_scene):
    cycle, driver = runtime.fixed_cycle, runtime.robot_driver
    ip = driver.direct_config_status()['robot_ip']
    src, dst = recorded['source'], recorded['destination']
    # The original scene's source XY is reconstructed from its exact saved pick
    # pose. For test 9 use new physical observation instead, never fake freshness.
    xy = [1000*x for x in recorded['pick_pose_m_rad'][:2]]
    with runtime.task_lock, cycle._admit():
        drop = cycle.capture_endpoint() if dst == 'CAPTURE_DROP' else None
        reference = runtime.registration.reference_geometry()
        if live_scene:
            with checkpoint('FixedPickPlaceCycle._scene/live'):
                rows, stamp = cycle._scene(src, args.capture_partner if drop else dst, check_occupancy=not bool(drop))
                xy = rows['centers_mm'][src]
                LOG.info('live_scene stamp=%s source_xy_mm=%s', stamp, xy)
            # Match production read-only gripper gate; never call execute().
            with checkpoint('FixedPickPlaceCycle._grip_read'):
                info, baseline = cycle._grip_read(runtime.gripper.config)
                LOG.info('gripper_before_planning=%s baseline=%s', info['status'], baseline)
                if info['status']['object_code'] != 0 or info['status']['object_state'] != 'NONE':
                    raise RuntimeError('Gripper not empty')
        else:
            LOG.info('source_xy_mm=%s input=recorded_scene_not_live_evidence', xy)
        with checkpoint('driver.receive / lease'):
            with driver.receive(ip) as rr:
                start, q = snapshot(arm_state, rr, 'device_snapshot')
                try:
                    with measured('FixedPickPlaceCycle._plan'):
                        plan = cycle._plan(src, dst, drop=drop, source_xy_mm=xy, start_state=(start.copy(), q.copy()))
                        LOG.info('candidate source=%s destination=%s legs=%s transit_z_mm=%s', src, dst, [x['name'] for x in plan['legs']], plan['transit_z_mm'])
                finally:
                    # Even on planning failure, record channel state without masking original traceback.
                    try:
                        LOG.info('PLAN_EXIT receive_connected=%s', rr.isConnected())
                    except Exception:
                        LOG.exception('PLAN_EXIT connection query failed')
                snapshot(arm_state, rr, 'immediately_after_planning')
                if plan['robot_ip'] != ip or plan['board_reference'] != reference:
                    raise RuntimeError('Robot IP or reference changed during planning')
                if plan.get('motion_authorized') is not False or plan.get('native_validated') is not False:
                    raise RuntimeError('Expected unapproved offline candidate')
                # Save generated candidate as diagnostic evidence, not as a command.
                log_file = next((h.baseFilename for h in logging.getLogger().handlers if isinstance(h, logging.FileHandler)), None)
                if log_file:
                    out = Path(log_file).with_suffix('.candidate.json')
                    out.write_text(json.dumps({'motion_authorized': False, 'route':plan}, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
                    LOG.info('candidate_file=%s', out)
                control_phase(driver, arm_state, ip, rr, plan, cycle, args, monitors)
                LOG.info('STOP_POINT=after_native_validation_no_execute_no_motion_no_gripper_write')


def lifetime(driver, arm_state, ip, args, monitors):
    with checkpoint('persistent_receive_idle_warmup'):
        deadline = time.monotonic()+args.warmup
        while time.monotonic()<deadline:
            monitors.check()
            # Let the regular provider polling exercise idle leases; no manual reconnect.
            time.sleep(min(1., max(0., deadline-time.monotonic())))
    for index in range(1, args.rounds+1):
        monitors.check()
        with checkpoint(f'control_round_{index}_of_{args.rounds}'):
            with driver.receive(ip) as rr:
                snapshot(arm_state, rr, 'device_snapshot')
                control_phase(driver, arm_state, ip, rr, None, None, args, monitors)
        # Task lease released between rounds, same driver and persistent pool.
        with checkpoint('between_tasks_idle'):
            time.sleep(args.hold)


def close_runtime(runtime):
    with checkpoint('Runtime.close'):
        runtime.close()
        alive = [name for name in ('camera', 'onnx_worker', 'yolo_worker')
                 if (thread := getattr(getattr(runtime, name), '_thread', None)) is not None and thread.is_alive()]
        if alive:
            raise RuntimeError('Runtime services still alive at shutdown: '+str(alive))


def run_extended(args, arm_state):
    from ur3e.live_telemetry import LiveTelemetry
    is_runtime = args.mode != 'lifetime'
    live_vision = args.mode in ('vision', 'runtime-preflight')
    full = args.mode == 'runtime-preflight'
    events = ReceiverEvents()
    event_logger = logging.getLogger('ur3e.receive_pool')
    event_logger.addHandler(events)
    try:
        with ExitStack() as resources:
            if is_runtime:
                from system.runtime import Runtime
                with checkpoint('Runtime.__init__ / production composition'):
                    runtime = Runtime(ROOT)
                # Runtime.start is intentionally NEVER called: it starts a real command receiver.
                resources.callback(close_runtime, runtime)
                driver, telemetry = runtime.robot_driver, runtime.live_telemetry
            else:
                runtime = None
                driver = arm_state.UR3eDriver(ROOT, persistent_receive=True)
                resources.callback(driver.close)
                telemetry = LiveTelemetry(driver=driver)
            ip = driver.direct_config_status()['robot_ip']
            LOG.info('mode=%s ip=%s hold_s=%s motion_commands=0 gripper_actuation_commands=0', args.mode, ip, args.hold)
            initial_status(driver)
            recorded = load_route(args.route, ip) if is_runtime else None
            monitors = Monitors(driver, ip, telemetry, system_status=runtime.system_status if full else None, vision=runtime if live_vision else None)
            resources.callback(monitors.close)
            monitors.start()
            if live_vision:
                start_vision(runtime, args, monitors)
            if full:
                gripper_read(runtime)
                # Same synchronous task ownership pattern as a game worker. No game network
                # or UI ingress, no actual game command, no expected board fabricated.
                with ThreadPoolExecutor(max_workers=1, thread_name_prefix='probe-task-worker') as pool:
                    pool.submit(planned_task, runtime, arm_state, recorded, args, monitors, live_scene=True).result()
            elif is_runtime:
                planned_task(runtime, arm_state, recorded, args, monitors, live_scene=False)
            else:
                lifetime(driver, arm_state, ip, args, monitors)
            monitors.check()
        monitors.check()  # include shutdown errors
    finally:
        event_logger.removeHandler(events)
        LOG.info('RECEIVER_LIFECYCLE opens=%s closes=%s', events.opens, events.closes)
    if events.opens != 1 or events.closes != 1:
        raise RuntimeError('Unexpected Receive lifecycle; inspect open/close history')

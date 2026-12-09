"""Standalone stationary RTDE diagnostics. No execution permit or motion commands."""
from __future__ import annotations
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
from importlib.metadata import version
import json
import logging
from pathlib import Path
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

BASE = '137221f9880ee66a369f0843935d60b4cdbcc804'
SUPPORTED = (BASE, '790ddd358ec218adc516871057ea3f76f12f357b')
ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
LOG = logging.getLogger('rtde_probe')
MODES = ('receive', 'pair', 'pair-monitor', 'native', 'native-monitor', 'planner', 'lifetime', 'vision', 'runtime-preflight')


def git(*args):
    return subprocess.check_output(['git', '-C', str(ROOT), *args], text=True).strip()


def verify_source():
    head = git('rev-parse', 'HEAD')
    if head not in SUPPORTED:
        raise RuntimeError(f'Expected one of {SUPPORTED}; actual {head}')
    # Config may be locally measured. Record differences; reject modified code.
    changed = subprocess.check_output(['git', '-C', str(ROOT), 'diff', '--name-only', '-z', 'HEAD']).decode().split('\0')
    bad = [p for p in changed if p and p != 'update.bat' and not p.startswith('config/')]
    if bad:
        raise RuntimeError(f'Tracked source changes: {bad}')
    return [p for p in changed if p.startswith('config/')]


@contextmanager
def checkpoint(name):
    begin = time.perf_counter()
    LOG.info('BEGIN %s', name)
    try:
        yield
    except BaseException:
        LOG.exception('FAIL %s elapsed_ms=%.3f', name, (time.perf_counter()-begin)*1000)
        raise
    else:
        LOG.info('PASS %s elapsed_ms=%.3f', name, (time.perf_counter()-begin)*1000)


def snapshot(arm_state, rr, name):
    with checkpoint(name):
        LOG.info('receive_connected=%s', rr.isConnected())
        p, q, qd = arm_state.state(rr, True)
        LOG.info('timestamp=%s pose=%s q=%s qd=%s', rr.getTimestamp(), p.tolist(), q.tolist(), qd.tolist())
        return p, q


def load_route(path, ip):
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    plan = data['route']
    if plan['robot_ip'] != ip:
        raise ValueError('Recorded route IP differs from configured robot IP')
    if plan.get('motion_authorized') is not False or plan.get('native_validated') is not False:
        raise ValueError('Expected unapproved offline candidate from failed cycle')
    LOG.info('recorded_cycle=%s source=%s destination=%s legs=%s', data.get('cycle_id'), plan['source'], plan['destination'], [r['name'] for r in plan['legs']])
    return plan


class Pollers:
    """Same device providers and intervals; no camera, game or gripper startup."""
    def __init__(self, driver, ip, contact_mm):
        from ur3e.live_telemetry import LiveTelemetry
        self.telemetry = LiveTelemetry(driver=driver)
        self.driver, self.ip, self.contact_mm = driver, ip, contact_mm
        self.stop = threading.Event()
        self.threads = []

    def _poll(self, name, interval, fn):
        while not self.stop.is_set():
            with checkpoint('monitor.'+name):
                LOG.info('monitor.%s result=%s', name, fn())
            self.stop.wait(interval)

    def start(self):
        for name, interval, fn in (
            ('status', 3.0, self.driver.connection_status),
            ('telemetry', .5, lambda: self.telemetry.read(True, self.ip, self.contact_mm)),
        ):
            t = threading.Thread(target=self._poll, args=(name, interval, fn), name='probe-'+name, daemon=True)
            t.start(); self.threads.append(t)

    def close(self):
        self.stop.set()
        for t in self.threads:
            t.join(8)
        if any(t.is_alive() for t in self.threads):
            raise RuntimeError('Monitor still blocked; exit process, do not start production until sessions are closed')
        self.telemetry.close()


def run(args):
    # Import exactly the production modules, not copied implementations.
    sys.path.insert(0, str(ROOT))
    from dotenv import load_dotenv
    load_dotenv(ROOT/'.env')
    from ur3e import ur3e_driver as arm_state
    from system.project_config import board_settings
    from geometry.pose_math import vec
    changed = verify_source()
    LOG.info('HEAD=%s branch=%s ur-rtde=%s python=%s local_config_changes=%s', git('rev-parse','HEAD'), git('rev-parse','--abbrev-ref','HEAD'), version('ur-rtde'), sys.version, changed)
    if args.mode in MODES[5:]:
        sys.modules.setdefault("probe", sys.modules[__name__])
        from extended import run_extended
        return run_extended(args, arm_state)
    driver = arm_state.UR3eDriver(ROOT, persistent_receive=True)
    cfg = driver.direct_config_status()
    ip = cfg['robot_ip']
    LOG.info('mode=%s ip=%s hold_s=%s motion_commands=0 gripper_commands=0', args.mode, ip, args.hold)
    pollers = None
    plan = None
    try:
        if args.mode.startswith('native'):
            plan = load_route(args.route, ip)
            # Reuse actual validator method. No execute() or gripper object is invoked.
            from pick_place.fixed_pick_place_cycle import FixedPickPlaceCycle
            cycle = FixedPickPlaceCycle(SimpleNamespace(root=ROOT), driver, None, None)
        if args.mode.endswith('-monitor'):
            pollers = Pollers(driver, ip, board_settings(ROOT)['contact_z_mm'])
            pollers.start()
        with checkpoint('driver.connection_status'):
            status = driver.connection_status()
            LOG.info('initial_status=%s', status)
            if not status.get('ready'):
                raise RuntimeError(f'Initial device not ready: {status}')
        with checkpoint('driver.receive / lease'):
            with driver.receive(ip) as rr:
                snapshot(arm_state, rr, 'device_snapshot')
                # Delay stands in for PC planning time; it does not calculate a new route.
                with checkpoint('offline_planning_interval_only'):
                    time.sleep(args.hold)
                snapshot(arm_state, rr, 'before_control')
                if args.mode == 'receive':
                    return
                # Context entry uploads/starts the production RTDE control script.
                # Exit uses production stopScript/disconnect. No move API is called.
                with checkpoint('driver.control / lifecycle'):
                    LOG.info('CONTROL_ENTER_REQUEST')
                    with driver.control(ip) as ctl:
                        LOG.info('CONTROL_ENTER_RETURN receive_connected=%s control_connected=%s script_running=%s', rr.isConnected(), ctl.isConnected(), ctl.isProgramRunning())
                        # Exact guard used in _validate_native, without moving.
                        if plan is None:
                            with checkpoint('require_owned_stationary'):
                                driver.require_owned_stationary(ctl, rr)
                            with checkpoint('check_tcp'):
                                driver.check_tcp(ctl, vec(cfg['expected_tcp_offset_m_rad']))
                            snapshot(arm_state, rr, 'after_control_open')
                        else:
                            with checkpoint('FixedPickPlaceCycle._validate_native'):
                                evidence = cycle._validate_native(plan, rr, ctl)
                                LOG.info('native_evidence=%s', evidence)
                                LOG.warning('Native evidence is diagnostic only; physical_clearance_validated from production is not independent physical clearance evidence or motion authorization.')
                        with checkpoint('control_active_hold'):
                            deadline = time.monotonic()+args.hold
                            while time.monotonic()<deadline:
                                driver.require_owned_stationary(ctl, rr)
                                time.sleep(.25)
                        LOG.info('CONTROL_EXIT_REQUEST')
                    LOG.info('CONTROL_EXIT_RETURN receive_connected=%s', rr.isConnected())
                snapshot(arm_state, rr, 'after_control_close')
    finally:
        if pollers is not None:
            with checkpoint('stop_monitors'):
                pollers.close()
        with checkpoint('driver.close'):
            driver.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=MODES, nargs='?', default='receive')
    parser.add_argument('--route', type=Path, default=HERE/'failed_route.json')
    parser.add_argument('--hold', type=float, default=3.0, help='Seconds of stationary observation, 0..30')
    parser.add_argument('--warmup', type=float, default=60.0, help='Test 7 idle seconds, 5..600')
    parser.add_argument('--rounds', type=int, default=3, help='Test 7 control sessions, 1..10')
    parser.add_argument('--vision-timeout', type=float, default=90.0, help='Tests 8/9 model readiness timeout, 10..300 seconds')
    parser.add_argument('--capture-partner', default='C1', help='Test 9 board cell associated with CAPTURE_DROP scene')
    args = parser.parse_args()
    if not 5 <= args.warmup <= 600 or not 1 <= args.rounds <= 10 or not 10 <= args.vision_timeout <= 300:
        parser.error('Invalid warmup / rounds / vision timeout')
    if not 0 <= args.hold <= 30:
        parser.error('--hold must be 0..30')
    print('Stop production runtime and other robot clients. Keep workcell clear; operator supervises at pendant.')
    print('No motion or gripper actuation commands. Control modes start/stop the actual RTDE control script.')
    if args.mode == 'runtime-preflight':
        print('Test 9 opens real camera and read-only SUSGRIP connection; no game commands, UI or network publisher.')
    if input('Type READY to confirm robot stationary, no other clients/programs: ').strip() != 'READY':
        print('Cancelled. No device connection.'); return 2
    folder = HERE/'logs'; folder.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
    path = folder/f'{stamp}_{args.mode}.log'
    fmt = logging.Formatter('%(asctime)s.%(msecs)03dZ %(threadName)s %(levelname)s %(name)s %(message)s', datefmt='%Y-%m-%dT%H:%M:%S')
    fmt.converter = time.gmtime
    logging.basicConfig(level=logging.INFO, handlers=[logging.FileHandler(path,encoding='utf-8'),logging.StreamHandler(sys.stdout)])
    for h in logging.getLogger().handlers: h.setFormatter(fmt)
    try:
        run(args)
    except BaseException:
        LOG.exception('RESULT=FAIL; no automatic retry; no motion authorization')
        print(f'Log: {path}'); return 1
    LOG.info('RESULT=PASS_DIAGNOSTIC_ONLY; no motion authorization')
    print(f'Log: {path}'); return 0


if __name__ == '__main__':
    raise SystemExit(main())

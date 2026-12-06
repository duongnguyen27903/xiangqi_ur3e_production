"""Read-only project configuration. No device, UI, planner or test imports.

Keep existing file locations and legacy defaults during T04 migration. Values
are not safety approvals. A0 taught Home and physical profiles are separate.
"""
from pathlib import Path
import json
import math
import numpy as np
import yaml

DEFAULT_HOME_DEG = (0, -90, 0, -90, 0, 0)


def read_yaml_mapping(path, *, missing_ok=False, empty_ok=False):
    path = Path(path)
    try:
        raw = yaml.safe_load(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        if missing_ok:
            return {}
        raise
    if raw is None and empty_ok:
        return {}
    if not isinstance(raw, dict):
        raise ValueError(f'{path}: expected YAML mapping')
    return raw


def board_config(root, *, missing_ok=False, empty_ok=False):
    return read_yaml_mapping(Path(root)/'config/board_test.yaml',
                             missing_ok=missing_ok, empty_ok=empty_ok)


def home_q(root):
    """Existing operating Home, six joint angles in radians; no motion."""
    cfg = board_config(root, missing_ok=True)
    q = cfg.get('home_q_deg')
    if q is None:
        q = DEFAULT_HOME_DEG  # historical fallback, not physical verification
    a = np.asarray(q, dtype=float)
    if a.shape != (6,) or not np.isfinite(a).all():
        raise ValueError('Invalid vector / missing configuration')
    return np.deg2rad(a)


def board_settings(root):
    """Nominal contact Z and piece height in mm; distinct from project datum."""
    cfg = board_config(root, missing_ok=True)
    z = float(cfg.get('contact_z_mm', 6.75))
    h = float(cfg.get('piece_height_mm', 10.0))
    if not np.isfinite([z, h]).all() or h <= 0:
        raise ValueError('Invalid contact Z / piece height')
    return {'contact_z_mm': z, 'piece_height_mm': h}


def planning_settings(root):
    """Transit clearance and proxy review margin in mm, not certified limits."""
    cfg = board_config(root, empty_ok=True)
    values = float(cfg.get('transit_z_add_mm', 100)), float(cfg.get('proxy_review_margin_mm', 5))
    if not all(math.isfinite(x) for x in values):
        raise ValueError('Invalid transit clearance / proxy review margin')
    return values


def robot_config(root):
    return read_yaml_mapping(Path(root)/'config/ur3e_real.yaml')


def camera_config(root):
    return read_yaml_mapping(Path(root)/'config/camera1_fixed.yaml')


def camera_intrinsics(root, cfg):
    path = cfg.get('intrinsics_file')
    return json.loads((Path(root)/path).read_text(encoding='utf-8')) if path else None


# Defaults preserve the original UI values; only a valid explicit file enables
# startup connection. No calibration or device imports in this reader.
DEFAULT_SUSGRIP_CONNECTION = {'auto_connect': False, 'port': 'COM3', 'slave': 2, 'baud': 115200}


def susgrip_connection(root):
    cfg = read_yaml_mapping(Path(root)/'config/susgrip_connection.yaml')
    if set(cfg) != set(DEFAULT_SUSGRIP_CONNECTION):
        raise ValueError('Invalid SUSGRIP connection configuration fields')
    if type(cfg['auto_connect']) is not bool:
        raise ValueError('auto_connect must be boolean')
    port = cfg['port']
    if not isinstance(port, str) or not port.strip():
        raise ValueError('SUSGRIP port must be nonempty')
    for key, maximum in (('slave', 247), ('baud', 10000000)):
        if type(cfg[key]) is not int or not 1 <= cfg[key] <= maximum:
            raise ValueError('Invalid SUSGRIP '+key)
    return {**cfg, 'port': port.strip()}

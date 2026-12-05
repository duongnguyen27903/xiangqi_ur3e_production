"""A0 commissioning registration and hover envelope configuration. Not a production safety rating."""
import json
import math
import hashlib
from pathlib import Path
import numpy as np
import yaml
from vision.fixed_camera import FixedCamera
from vision.base_registration import BaseRegistration
from robot_controller.pose_math import vec
from robot_controller.motion_settings import DEFAULT_TCP

def registered(root):
    root = Path(root)
    cfg = yaml.safe_load((root/'config/camera1_fixed.yaml').read_text(encoding='utf-8'))
    intr = json.loads((root/cfg['intrinsics_file']).read_text(encoding='utf-8')) if cfg.get('intrinsics_file') else None
    profile = hashlib.sha256(json.dumps(intr,sort_keys=True).encode()).hexdigest()
    reg = BaseRegistration(root, FixedCamera(root/'calibration_v7/board_session.json'), profile)
    data = reg.load()  # checks lock/dataset identity, NOT live-camera visibility
    cell = next(c for c in data['cells'] if c['cell']=='A0')
    return data, vec(cell['reference_tcp_pose_m_rad'])


def target_for(reference, clearance_mm):
    if not math.isfinite(clearance_mm) or not 50 <= clearance_mm <= 150:
        raise ValueError('Hover clearance must be 50..150 mm; verify actual tool clearance')
    p = vec(reference).copy(); p[2] += clearance_mm/1000
    return p


def configuration_issues(cfg):
    """Report all missing/invalid inputs without opening robot connections."""
    fields = {'workspace_min_base_m':3, 'workspace_max_base_m':3,
              'min_safe_tcp_z_m':None, 'expected_tcp_offset_m_rad':6}
    issues = {}
    if not isinstance(cfg, dict):
        return {'config':'Expected a YAML mapping'}
    for key,n in fields.items():
        value = cfg.get(key)
        if value is None:
            issues[key] = 'Missing (null); enter verified actual value'
            continue
        try:
            if n is None:
                if isinstance(value, bool) or not math.isfinite(float(value)): raise ValueError()
            else:
                vec(value,n)
        except (ValueError, TypeError, OverflowError):
            issues[key] = 'Expected finite scalar in m' if n is None else f'Expected {n} finite numbers in m/rad' if n==6 else 'Expected [X,Y,Z] in m'
    return issues


def resolve_config(cfg, data):
    """Fill legacy nulls with a narrow board-hover test envelope, not a safety rating.

    Explicit values are never silently replaced. No robot safety settings changed.
    """
    if not isinstance(cfg, dict):
        raise ValueError('Expected YAML mapping')
    poses = data.get('measured_poses_mm_rad', {})
    if set(poses) != {'P1','P2','P3','P4'}:
        raise ValueError('Four measured P poses required for automatic hover envelope')
    xyz = np.array([vec(p)[:3] for p in poses.values()]) / 1000.
    low, high = xyz.min(axis=0), xyz.max(axis=0)
    floor = float(high[2] + .05)
    defaults = {
        'hover_z_add_mm': 100,
        'expected_tcp_offset_m_rad': DEFAULT_TCP.copy(),
        'workspace_min_base_m': [float(low[0]-.05), float(low[1]-.05), floor],
        'workspace_max_base_m': [float(high[0]+.05), float(high[1]+.05), float(high[2]+.30)],
        'min_safe_tcp_z_m': floor,
    }
    resolved = dict(cfg)
    sources = {}
    for k,v in defaults.items():
        if resolved.get(k) is None:
            resolved[k] = v
            sources[k] = 'user_confirmed_tcp' if k == 'expected_tcp_offset_m_rad' else 'board_hover_default'
        else:
            sources[k] = 'existing_config'
    return resolved, sources


def checked_bounds(cfg, data, clearance):
    issues = configuration_issues(cfg)
    if issues:
        raise ValueError('config/a0_commissioning.yaml: ' + '; '.join(f'{k}: {v}' for k,v in issues.items()))
    lo,hi = vec(cfg['workspace_min_base_m'],3),vec(cfg['workspace_max_base_m'],3)
    floor = float(cfg['min_safe_tcp_z_m'])
    if not math.isfinite(floor) or np.any(lo>=hi) or not lo[2]<=floor<hi[2]:
        raise ValueError('Invalid measured workspace / minimum safe TCP Z')
    # Never plan under highest of measured board references plus 50mm.
    highest = max(p[2]/1000 for p in data['measured_poses_mm_rad'].values())
    if floor < highest + .05 - 1e-9:
        raise ValueError(f'min_safe_tcp_z_m must be >= {highest+.05:.5f} m (measured highest reference + 50mm); verify actual clearance')
    return lo,hi,floor

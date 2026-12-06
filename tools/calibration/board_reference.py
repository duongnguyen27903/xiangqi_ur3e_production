"""Explicit export of the existing measured board reference, without app/game/robot startup.
Run from project root: python -m tools.calibration.board_reference --export --runtime-stopped
Stop runtime and all other calibration writers before running this tool.
"""
import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--export', action='store_true', required=True)
    parser.add_argument('--runtime-stopped', action='store_true', required=True,
                        help='Confirm runtime and other calibration writers are stopped.')
    args = parser.parse_args()
    from system.project_config import camera_config, camera_intrinsics
    from calibration_data.identity import camera_profile_id
    from tools.calibration.camera import CalibrationCamera as FixedCamera
    from tools.calibration.registration import CalibrationRegistration as BaseRegistration
    from calibration_data.store import read_mapping
    root = Path(__file__).resolve().parents[2]
    cfg = camera_config(root)
    profile = camera_profile_id(camera_intrinsics(root, cfg))
    fixed = FixedCamera(root / 'calibration_v7/board_session.json', cfg['min_corner_score'],
                        cfg['max_corner_drift_px'], cfg['stable_frames'])
    registration = BaseRegistration(root, fixed, profile)
    # Existing measured binding only. No new lock, binding, pose or authority.
    candidate = registration._build_reference()
    if registration.json_path.exists():
        old = read_mapping(registration.json_path)
        if (old.get('registration_id') != candidate['registration_id'] or
                old.get('calibration_ids') != candidate['calibration_ids'] or
                old.get('cells') != candidate['cells']):
            raise ValueError('Bảng hiện tại khác dữ liệu tính lại; không ghi đè. Kiểm tra hiệu chuẩn gốc.')
    result, paths = registration.export()
    print('registration_id:', result['registration_id'])
    print('cells:', len(result['cells']))
    print('motion_authorized:', result['motion_authorized'])
    print(*paths, sep='\n')


if __name__ == '__main__':
    main()

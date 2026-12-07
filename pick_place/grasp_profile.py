"""Read-only measured grasp samples, no historical rebind or identity machinery."""
from calibration_data.store import load_profile, read_mapping, validate_profile

class GraspProfile:
    def __init__(self, registration, driver, board_test=None, gripper=None):
        if gripper is None: raise ValueError('A gripper session is required')
        self.reg, self.driver, self.board, self.grip = registration, driver, board_test, gripper
        self.directory = registration.root / 'calibration_v7/pick_place'
        self.path = self.directory / 'taught.json'

    def context(self):
        reg = self.reg.load()
        cfg = self.driver.direct_config_status()
        return reg, {'reference_poses_m_rad': {r['cell']: r['reference_tcp_pose_m_rad'] for r in reg['cells']},
                     'robot_ip': cfg['robot_ip'],
                     'expected_tcp_offset_m_rad': list(cfg['expected_tcp_offset_m_rad'])}

    def load(self):
        _, key = self.context()
        data = load_profile(self.path, key)
        if any(data.get(k) != v for k, v in key.items()):
            raise ValueError('Tọa độ bàn, robot hoặc TCP không khớp mẫu đã ghi.')
        return data

    def profile_status(self):
        result = {'sample_roles': [], 'strict_valid': False, 'reasons': []}
        try:
            data = self.load()
            result['sample_roles'] = sorted(data['samples'])
            result['strict_valid'] = bool(data['samples'])
            if set(data['samples']) != {'pick', 'place'}:
                result['reasons'].append('Chưa có đủ mẫu gắp và đặt.')
        except Exception as exc:
            result['reasons'].append(str(exc))
        return result

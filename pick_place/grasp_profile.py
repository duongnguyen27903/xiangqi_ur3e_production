"""Read and validate saved grasp data. No teaching, planner, or command entrypoint."""
from calibration_data.identity import profile_mismatches, verify_profile_scopes, historical_preview
from calibration_data.store import load_profile, read_mapping, validate_profile

class GraspProfile:
    def __init__(self, registration, driver, board_test=None, gripper=None):
        if gripper is None: raise ValueError("A gripper session is required")
        self.reg, self.driver, self.board, self.grip = registration, driver, board_test, gripper
        self.directory = registration.root / 'calibration_v7/pick_place'
        self.path = self.directory / 'taught.json'

    def context(self):
        reg = self.reg.load()
        cfg = self.driver.direct_config_status()
        return reg, {'registration_id':reg['registration_id'], 'robot_ip':cfg['robot_ip'],
                     'expected_tcp_offset_m_rad':list(cfg['expected_tcp_offset_m_rad'])}

    def _stored_profile(self, key):
        return load_profile(self.path, key)

    def _strict_profile(self, reg, key, data):
        mismatches = profile_mismatches(data, key)
        if mismatches:
            raise ValueError('Hiệu chuẩn gắp không khớp: ' + ', '.join(mismatches) +
                             '. Nếu bố trí không đổi, dùng lại hồ sơ đã lưu trong mục dạy pose; nếu khác, cần dạy lại.')
        verify_profile_scopes(reg, key, data)
        return data

    def load(self):
        """Strict physical profile; never accepts a historical preview view."""
        reg, key = self.context()
        return self._strict_profile(reg, key, self._stored_profile(key))

    def profile_status(self):
        """Read-only, independent of game and motion; never rewrites a profile."""
        result = {'saved_registration_id': None, 'active_registration_id': None,
                  'mismatches': None, 'sample_roles': [], 'strict_valid': False,
                  'reuse_evidence_available': False, 'reasons': []}
        data = None
        try:
            data = validate_profile(read_mapping(self.path))
            result['saved_registration_id'] = data['registration_id']
            result['sample_roles'] = sorted(data['samples'])
        except FileNotFoundError:
            result['reasons'].append('Chưa có hồ sơ taught.json.')
        except Exception as exc:
            result['reasons'].append('Hồ sơ đã lưu: '+str(exc))
        try:
            reg, key = self.context()
            result['active_registration_id'] = key['registration_id']
        except Exception as exc:
            result['reasons'].append('Hiệu chuẩn hiện tại: '+str(exc))
            return result
        if data is None:
            return result
        result['mismatches'] = profile_mismatches(data, key)
        try:
            self._strict_profile(reg, key, data)
            result['strict_valid'] = True
        except Exception as exc:
            result['reasons'].append(str(exc))
        if set(data['samples']) != {'pick', 'place'}:
            result['reasons'].append('Chưa có đủ mẫu gắp và đặt cùng registration.')
        if result['mismatches'] == ['registration_id'] and set(data['samples']) == {'pick', 'place'}:
            try:
                view = self.load_preview(context=(reg, key))
                result['reuse_evidence_available'] = bool(view.get('preview_compatibility'))
            except Exception as exc:
                result['reuse_error'] = str(exc)
        return result

    def load_preview(self, *, context=None):
        """Historical data view for preview only. No change to stored samples."""
        reg, key = self.context() if context is None else context
        data = self._stored_profile(key)
        mismatches = profile_mismatches(data, key)
        if not mismatches:
            verify_profile_scopes(reg, key, data)
            return data
        if mismatches != ['registration_id']:
            raise ValueError('Không khớp hồ sơ gắp: ' + ', '.join(mismatches) + '. Không dùng mẫu cũ.')
        try:
            binding = read_mapping(self.reg.binding)
            old = old_binding = None
            if 'calibration_ids' not in data:
                old, old_binding = self.reg.historical_pair(data['registration_id'], reg, binding)
            return historical_preview(data, reg, key, binding, old, old_binding)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            raise ValueError('Không đủ bằng chứng dùng mẫu cũ để xem trước: ' + str(exc) +
                             '. Giữ dữ liệu gốc; cần xác minh hiệu chuẩn.') from exc

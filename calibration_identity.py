"""Calibration identities and preview-only legacy compatibility (HF01/T04).

Pure data operations: no device, filesystem, UI or planning dependencies.
Legacy encodings remain stable. Scoped IDs identify data, not physical proof.
"""
import hashlib
import json
import math
import uuid

SCHEMA = 'calibration-identity-v1'
CELLS = frozenset(f'{r}{c}' for r in 'ABCDEFGHIJ' for c in range(9))
BOARD_FIELDS = ('mapping', 'geometry_version', 'measured_poses_mm_rad',
                'grid_to_base_mm', 'contact_z_mm', 'piece_height_mm',
                'step_col_mm', 'step_row_mm', 'orientation_reference_rad',
                'measured_contact_reference', 'project_datum')


def digest(value):
    """Legacy compact SHA-256, also the canonical encoding for scoped IDs."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                    allow_nan=False).encode()).hexdigest()


def camera_profile_id(intrinsics):
    """Existing spaced JSON encoding: preserve persisted camera profile IDs."""
    return hashlib.sha256(json.dumps(intrinsics, sort_keys=True).encode()).hexdigest()


def new_camera_lock_id():
    """Session identifier, deliberately not a geometry fingerprint."""
    return uuid.uuid4().hex


def scoped_id(scope, payload):
    return digest({'schema': SCHEMA, 'scope': scope, 'payload': payload})


def registration_id(binding, geometry_version, settings):
    """Existing combined registration identity; do not alter legacy consumers."""
    return digest({'binding': binding, 'geometry_version': geometry_version,
                   'settings': settings})


def _poses(table):
    rows = table['cells']
    poses = {r['cell']: r['reference_tcp_pose_m_rad'] for r in rows}
    if len(rows) != 90 or set(poses) != CELLS or len(poses) != 90:
        raise ValueError('Bảng tham chiếu không đủ 90 ô duy nhất')
    if any(not isinstance(p, (list, tuple)) or len(p) != 6 or
           any(isinstance(v, bool) or not isinstance(v, (int, float)) or
               not math.isfinite(v) for v in p) for p in poses.values()):
        raise ValueError('Pose tham chiếu không hợp lệ')
    return poses


def registration_scopes(table, binding):
    """Compute independent scopes from a complete validated registration table.

    Camera lock is excluded from the physical geometry scope. Dataset identity,
    mapping, exact poses, contact slope and declared datum remain included.
    """
    settings = {k: table[k] for k in ('contact_z_mm', 'piece_height_mm')}
    if (binding.get('motion_authorized') is not False or
            binding['image_lock'] != table['image_lock'] or
            registration_id(binding, table['geometry_version'], settings) != table['registration_id']):
        raise ValueError('Binding/khóa ảnh hoặc registration ID không nhất quán')
    physical = {k: table[k] for k in BOARD_FIELDS}
    physical['binding'] = {k: binding[k] for k in ('a0', 'dataset_sha256')}
    physical['poses'] = _poses(table)
    return {'schema': SCHEMA,
            'board_id': scoped_id('board', physical),
            'camera_id': scoped_id('camera', binding['image_lock']),
            'camera_profile_id': binding['image_lock']['profile_id'],
            'camera_context_id': scoped_id('camera_context', {k: binding['image_lock'][k]
                for k in ('profile_id', 'image_wh', 'corner_source')})}


def profile_scopes(registration_scopes_, key, data):
    """ID of taught geometry and tool/profile data, independent of camera lock."""
    scopes = registration_scopes_
    if scopes['schema'] != SCHEMA:
        raise ValueError('Unknown calibration identity schema')
    if not isinstance(scopes['board_id'], str) or not scopes['board_id']:
        raise ValueError('Missing board identity')
    robot = scoped_id('robot_endpoint', key['robot_ip'])
    tool = scoped_id('tcp', key['expected_tcp_offset_m_rad'])
    # A robot endpoint is not a physical serial number. TCP is the configured
    # offset, not proof of the actual installed tool. Device settings are bound
    # separately into the grasp identity.
    return {'schema': SCHEMA, 'board_id': scopes['board_id'],
            'robot_id': robot, 'tool_id': tool,
            'camera_profile_id': scopes['camera_profile_id'],
            'camera_context_id': scopes['camera_context_id'],
            'grasp_id': scoped_id('grasp', {'board_id': scopes['board_id'],
                'robot_id': robot, 'tool_id': tool,
                'device': data['device'], 'samples': data['samples']})}


def profile_mismatches(data, key):
    return [k for k, v in key.items() if data.get(k) != v]


def verify_profile_scopes(reg, key, data):
    """Legacy profiles have no scoped metadata; never fabricate it on read."""
    if 'calibration_ids' not in data:
        return
    if 'calibration_ids' not in reg:
        raise ValueError('Thiếu định danh hình học hiện hành')
    actual = data['calibration_ids']
    expected = profile_scopes(reg['calibration_ids'], key, data)
    if not isinstance(actual, dict):
        raise ValueError('Định danh hồ sơ gắp không hợp lệ')
    mismatches = sorted(k for k in set(actual) | set(expected) if actual.get(k) != expected.get(k))
    if mismatches:
        raise ValueError('Định danh hồ sơ gắp không khớp: ' + ', '.join(mismatches))


def verify_historical_profile(data, reg, key, binding, old=None, old_binding=None):
    """Compare exact calibration data, not physical continuity or motion safety."""
    mismatch = profile_mismatches(data, key)
    if mismatch != ['registration_id']:
        raise ValueError('Không khớp hồ sơ gắp: ' + ', '.join(mismatch))
    if (set(data.get('samples', {})) != {'pick', 'place'} or
            data.get('motion_authorized') is not False or
            data.get('real_collision_validated') is not False):
        raise ValueError('Hồ sơ cũ thiếu mẫu hoặc cờ chỉ xem trước không hợp lệ')
    if key['registration_id'] != reg['registration_id']:
        raise ValueError('Registration context changed')
    current = registration_scopes(reg, binding)
    if 'calibration_ids' in data:
        verify_profile_scopes({'calibration_ids': current}, key, data)
        source = 'scoped_profile'
    else:
        if old is None or old_binding is None:
            raise ValueError('Thiếu binding và bảng tham chiếu lịch sử')
        if old.get('registration_id') != data['registration_id']:
            raise ValueError('Không tái tạo được ID gốc từ binding lưu trữ')
        try:
            previous = registration_scopes(old, old_binding)
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError('Không tái tạo được ID gốc: ' + str(exc)) from exc
        if ({k:v for k,v in binding.items() if k != 'image_lock'} !=
                {k:v for k,v in old_binding.items() if k != 'image_lock'}):
            raise ValueError('Binding vật lý đã đổi')
        for field in ('profile_id', 'image_wh', 'corner_source'):
            if binding['image_lock'][field] != old_binding['image_lock'][field]:
                raise ValueError('Cấu hình ảnh đã đổi: ' + field)
        for field in BOARD_FIELDS:
            if old[field] != reg[field]:
                raise ValueError('Dữ liệu vật lý khác: ' + field)
        if _poses(old) != _poses(reg) or previous['board_id'] != current['board_id']:
            raise ValueError('90 pose tham chiếu không khớp')
        reconstructed = old.get('historical_reconstruction')
        if reconstructed is not None:
            if (not isinstance(reconstructed, dict) or reconstructed.get('source') != 'saved_camera_backup'
                    or reconstructed.get('registration_id') != data['registration_id']):
                raise ValueError('Invalid reconstruction provenance')
            # Match the originally recorded teaching offsets against the recomputed
            # geometry. 1e-6 mm is numerical equality only, NOT a physical tolerance.
            poses = _poses(old)
            for role, sample in data['samples'].items():
                ref = poses[sample['cell']]
                expected = [(sample['tcp_m_rad'][i]-ref[i])*1000 for i in range(3)]
                if (len(sample['offset_xyz_mm']) != 3 or
                        any(not math.isclose(a,b,rel_tol=0,abs_tol=1e-6)
                            for a,b in zip(expected,sample['offset_xyz_mm']))):
                    raise ValueError('Taught offset does not match recovered geometry: '+role)
            source = 'reconstructed_camera_backup'
        else:
            source = 'archived_registration'
    evidence = {'source': source, 'board_id': current['board_id'],
                'original_registration_id': data['registration_id'],
                'original_profile_digest': digest(data), 'motion_authorized': False}
    if source == 'reconstructed_camera_backup':
        evidence['reconstruction'] = reconstructed
    return evidence


def historical_preview(data, reg, key, binding, old=None, old_binding=None):
    """Ephemeral preview only; never save this view as a teaching record."""
    evidence = verify_historical_profile(data, reg, key, binding, old, old_binding)
    return {**data, 'registration_id': key['registration_id'],
            'preview_compatibility': {'mode': 'historical_geometry_preview_only', **evidence}}


def rebind_saved_profile(data, reg, key, binding, old=None, old_binding=None, *, confirmed=False):
    """Explicit operator migration of unchanged saved measurements, not route approval.

    Caller must validate stored profile schema and confirm actual board, robot,
    installed TCP/tool, gripper and piece geometry are unchanged and samples valid.
    A matching digest alone cannot establish physical continuity.
    """
    if confirmed is not True:
        raise ValueError('Xác nhận bố trí vật lý và hiệu lực hai mẫu đã lưu trước khi dùng lại.')
    if 'preview_compatibility' in data or set(data.get('samples', {})) != {'pick','place'}:
        raise ValueError('Cần hồ sơ gốc có đủ hai mẫu, không dùng dữ liệu xem trước.')
    evidence = verify_historical_profile(data, reg, key, binding, old, old_binding)
    current = registration_scopes(reg, binding)
    if reg.get('calibration_ids') != current:
        raise ValueError('Định danh hình học hiện tại không nhất quán')
    rebound = {**data, 'registration_id': key['registration_id'],
               'calibration_ids': profile_scopes(current, key, data)}
    verify_profile_scopes(reg, key, rebound)
    return rebound, evidence

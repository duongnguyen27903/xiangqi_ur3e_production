"""T04 calibration persistence. No UI, hardware, planning or motion imports.

IDs are data identities, never physical approval. Existing paths are retained.
Historical registration pairs are only supplied to the HF01 preview verifier.
"""
from pathlib import Path
import hashlib
import json
import math
import os
import re
import tempfile
from calibration_data.identity import CELLS, registration_scopes


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON key: ' + key)
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError('Invalid JSON number: ' + value)


def decode_mapping(raw):
    data = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique,
                      parse_constant=_reject_constant)
    if not isinstance(data, dict):
        raise ValueError('Expected JSON mapping')
    # Also reject overflows (e.g. 1e999) anywhere, not just explicit NaN tokens.
    json.dumps(data, allow_nan=False)
    return data


def read_mapping(path):
    return decode_mapping(Path(path).read_bytes())


def _atomic(path, raw):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.calibration-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def write_mapping(path, data):
    if not isinstance(data, dict):
        raise ValueError('Expected JSON mapping')
    _atomic(path, json.dumps(data, indent=2, allow_nan=False).encode('utf-8'))


def _number(value):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value))


def _vector(value, size):
    return isinstance(value, list) and len(value) == size and all(_number(v) for v in value)


def _identifier(value):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value) is not None


def validate_profile(data):
    """Validate original stored records, including partial teaching records.

    Does not establish current registration/device compatibility; the identity
    verifier and hardware admission still perform their existing checks.
    """
    if not isinstance(data, dict) or 'preview_compatibility' in data:
        raise ValueError('File taught.json không phải hồ sơ hiệu chuẩn gốc hợp lệ.')
    if (not _identifier(data.get('registration_id')) or
            not isinstance(data.get('robot_ip'), str) or not data['robot_ip'] or
            not _vector(data.get('expected_tcp_offset_m_rad'), 6)):
        raise ValueError('Invalid grasp registration/robot/TCP identity')
    samples = data.get('samples')
    if not isinstance(samples, dict) or not set(samples) <= {'pick', 'place'}:
        raise ValueError('Invalid grasp samples')
    if samples:
        if data.get('motion_authorized') is not False or data.get('real_collision_validated') is not False:
            raise ValueError('Invalid calibration evidence flags')
        device = data.get('device')
        if not isinstance(device, dict):
            raise ValueError('Missing grasp device profile')
        conn, fw = device.get('connection'), device.get('firmware')
        if (not isinstance(conn, list) or len(conn) != 4 or conn[0] != 'hardware' or
                not isinstance(conn[1], str) or not conn[1] or
                not all(_number(v) for v in conn[2:]) or
                not isinstance(fw, list) or not fw or not all(_number(v) for v in fw)):
            raise ValueError('Invalid grasp device identity')
        if not all(_number(device.get(k)) for k in ('offset_mm','open_mm','close_mm','speed_mm_s','force_percent')):
            raise ValueError('Invalid grasp device parameters')
        if device['close_mm'] >= device['open_mm']:
            raise ValueError('Invalid grasp opening/closing positions')
    for role, sample in samples.items():
        if (not isinstance(sample, dict) or sample.get('cell') not in CELLS or
                not _vector(sample.get('tcp_m_rad'), 6) or not _vector(sample.get('q_rad'), 6) or
                not _vector(sample.get('offset_xyz_mm'), 3) or not _number(sample.get('position_mm')) or
                sample.get('operator_confirmed') is not True):
            raise ValueError('Invalid taught sample: ' + role)
    if 'calibration_ids' in data and not isinstance(data['calibration_ids'], dict):
        raise ValueError('Invalid scoped calibration identities')
    return data


def load_profile(path, key):
    try:
        return validate_profile(read_mapping(path))
    except FileNotFoundError:
        return {**key, 'samples': {}}


def _archive_bytes(path, raw):
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError('Archive checksum collision: ' + str(path))
    else:
        _atomic(path, raw)


def save_profile(path, data):
    """Archive exact previous bytes before every explicit teaching write.

    No automatic migration or overwrite on read. A mismatched legacy record
    remains available even when explicit teaching starts a new record.
    """
    validate_profile(data)
    path = Path(path)
    raw = json.dumps(data, indent=2, allow_nan=False).encode('utf-8')
    if path.exists():
        old = path.read_bytes()
        validate_profile(decode_mapping(old))
        if old == raw:
            return
        checksum = hashlib.sha256(old).hexdigest()
        _archive_bytes(path.parent/'history'/('taught_'+checksum+'.json'), old)
        if path.read_bytes() != old:
            raise RuntimeError('Taught profile changed during save')
    _atomic(path, raw)


def _checked_pair(table, binding):
    scopes = registration_scopes(table, binding)
    if 'calibration_ids' in table and table['calibration_ids'] != scopes:
        raise ValueError('Archived registration scopes do not match')
    return table, binding


def archive_registration_pair(table_path, binding_path):
    """Preserve a consistent pair before replacement; not a motion authority.

    Incomplete/stale pairs cannot be used as evidence. Existing backup files
    are still handled by the caller, so incomplete first-time calibration is
    not turned into a new startup requirement.
    """
    table_path, binding_path = Path(table_path), Path(binding_path)
    try:
        table, binding = _checked_pair(read_mapping(table_path), read_mapping(binding_path))
    except (FileNotFoundError, ValueError, KeyError, TypeError, AttributeError):
        return False
    rid = table['registration_id']
    if not _identifier(rid):
        raise ValueError('Invalid registration archive identity')
    path = binding_path.parent/'history'/('registration_'+rid+'.json')
    # Same ID can be exported with different live camera warnings; retain the
    # first verified pair, without rewriting it on later exports.
    if path.exists():
        old = read_mapping(path)
        t, b = _checked_pair(old['table'], old['binding'])
        if t['registration_id'] != rid or registration_scopes(t,b) != registration_scopes(table,binding):
            raise ValueError('Conflicting registration archive')
    else:
        write_mapping(path, {'table':table,'binding':binding})
    return True


def historical_registration(table_path, binding_path, registration_id):
    """Resolve original ID, not simply the most recent .backup pair."""
    if not _identifier(registration_id):
        raise ValueError('Invalid historical registration ID')
    table_path, binding_path = Path(table_path), Path(binding_path)
    archive = binding_path.parent/'history'/('registration_'+registration_id+'.json')
    if archive.exists():
        record = read_mapping(archive)
        table, binding = _checked_pair(record['table'], record['binding'])
    else:
        table, binding = _checked_pair(
            read_mapping(table_path.with_name(table_path.name+'.backup')),
            read_mapping(binding_path.with_name(binding_path.name+'.backup')))
    if table['registration_id'] != registration_id:
        raise ValueError('Historical registration ID mismatch')
    return table, binding

"""Task observation: ONNX identity and independent YOLO position, no I/O.

Missing centers remain explicitly unknown, never empty space or measured poses.
This data is an input to physical route assessment, not an execution permit.
"""
import math
from copy import deepcopy

CELLS = frozenset(f'{r}{c}' for r in 'ABCDEFGHIJ' for c in range(9))
CODES = frozenset(f'{s}_{p}' for s in 'rb' for p in 'kanbrcp')


def _finite_vector(value, n):
    return (isinstance(value, (list, tuple)) and len(value) == n
            and all(type(x) in (int, float) and math.isfinite(x) for x in value))


def _json_safe(value):
    # Diagnostic records must remain writable even when an observation is invalid.
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else repr(value)
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    return repr(value)


def occupied(board):
    if not isinstance(board, list) or len(board) != 10 or any(not isinstance(row, list) or len(row) != 9 for row in board):
        raise ValueError('ONNX chưa trả đủ 90 ô.')
    result = {}
    for r, row in enumerate(board):
        for c, piece in enumerate(row):
            if piece is not None:
                if not isinstance(piece, str) or piece not in CODES:
                    raise ValueError('ONNX còn ô chưa xác định.')
                result[f'{chr(65+r)}{c}'] = piece
    return result


def observation(result, *, expected_board=None, diagnostics=None):
    """Retain both independent observations, even when they disagree."""
    if diagnostics is None:
        diagnostics = {}
    board = result['board']
    diagnostics['onnx_board'] = _json_safe(board)
    diagnostics['piece_geometry'] = _json_safe(result.get('piece_geometry'))
    diagnostics['source_status'] = result.get('source_status')
    diagnostics['source_cell'] = result.get('source_cell')
    logical = occupied(board)
    candidates = result['candidates']
    unassigned = result.get('unassigned', [])
    if not isinstance(candidates, list) or not isinstance(unassigned, list):
        raise ValueError('Dữ liệu YOLO không hợp lệ.')
    diagnostics.update(onnx_board=deepcopy(board), onnx_count=len(logical),
                       yolo_raw_count=len(result.get('raw_detections', [])),
                       yolo_mapped_count=len(candidates), raw_detections=_json_safe(result.get('raw_detections', [])),
                       candidates=_json_safe(candidates), unassigned=_json_safe(unassigned),
                       captured_monotonic=result['captured_monotonic'])
    by_cell = {}
    invalid = []
    for item in candidates:
        if not isinstance(item, dict):
            invalid.append(repr(item)); continue
        cell = item.get('cell')
        xyz = item.get('reference_xyz_mm')
        if not isinstance(cell, str) or cell not in CELLS or not _finite_vector(xyz, 3):
            invalid.append(repr(item))
            continue
        by_cell.setdefault(cell, []).append(item)
    conflicts = set(result.get('association_conflicts', [])) & set(logical)
    ambiguous = sorted(conflicts | {c for c, items in by_cell.items() if len(items) != 1 or items[0].get('ambiguous')})
    centers = {c: [float(x) for x in items[0]['reference_xyz_mm'][:2]]
               for c, items in by_cell.items() if c in logical and c not in ambiguous}
    missing = sorted(set(logical) - set(by_cell))
    unexpected = sorted(set(by_cell) - set(logical))
    scene = {'occupied': logical, 'centers_mm': centers, 'missing_yolo_cells': missing,
             'ambiguous_yolo_cells': ambiguous, 'unexpected_yolo_cells': unexpected,
             'unknown_occupied_cells': sorted(set(logical) - set(centers)),
             'candidates': _json_safe(candidates), 'unassigned': _json_safe(unassigned), 'invalid_candidates': invalid,
             'mapping': result.get('mapping_mode','unknown'),
             'piece_geometry': _json_safe(result.get('piece_geometry')),
             'source_status': result.get('source_status'),
             'source_cell': result.get('source_cell'),
             'association_conflicts': sorted(conflicts),
             'motion_authorized': False}
    diagnostics.update(deepcopy(scene))
    if expected_board is not None and board != expected_board:
        raise ValueError('Bàn ONNX không khớp trạng thái nhiệm vụ game.')
    if invalid:
        raise ValueError('Tọa độ tâm YOLO không hợp lệ: '+ '; '.join(invalid))
    # if unassigned:
    #     raise ValueError('Có quân YOLO chưa ánh xạ được vào bàn; xem unassigned.')
    # if unexpected:
    #     raise ValueError('YOLO phát hiện tại ô ONNX báo rỗng: '+ ', '.join(unexpected))
    return scene


def require_source(scene, src, dst, *, destination_empty=True):
    if src not in scene['occupied']:
        raise ValueError('ONNX không thấy quân nguồn: '+src)
    if src in scene.get('ambiguous_yolo_cells', []):
        raise ValueError('ONNX thấy quân '+src+' nhưng YOLO có nhiều vị trí cạnh tranh; chưa thể gắp đúng quân.')
    if src not in scene['centers_mm']:
        raise ValueError('ONNX thấy quân '+src+' nhưng YOLO chưa có vị trí thực tế duy nhất.')
    if destination_empty and dst in scene['occupied']:
        raise ValueError('ONNX xác nhận ô đích chưa rỗng: '+dst)
    return list(scene['centers_mm'][src])


def pick_xy_m(center_mm):
    if not _finite_vector(center_mm, 2):
        raise ValueError('Base XY quân nguồn không hợp lệ.')
    return [float(x)/1000 for x in center_mm]


def compatible_before(first, second, src, tolerance_mm=1.0):
    """Board identity + target consistency; other unknown centers stay unknown.

    Both observations must be supplied to the independent route reviewer.
    """
    if first['occupied'] != second['occupied']:
        return False
    a, b = first['centers_mm'], second['centers_mm']
    if src not in a or src not in b:
        return False
    return all(math.dist(a[c], b[c]) <= tolerance_mm for c in set(a) & set(b))


def verify_after(first, final, src, dst, *, offboard, tolerance_mm=1.0):
    expected = dict(first['occupied'])
    piece = expected.pop(src)
    if not offboard:
        expected[dst] = piece
    if final['occupied'] != expected:
        raise RuntimeError('Bàn ONNX sau chu trình không khớp.')
    # if src in final['centers_mm'] or src in final['ambiguous_yolo_cells']:
    #     raise RuntimeError('YOLO vẫn thấy quân ở nguồn cũ: '+src)
    # if not offboard and dst not in final['centers_mm']:
    #     raise RuntimeError('YOLO chưa xác định tâm quân vừa đặt: '+dst)
    a,b = first['centers_mm'],final['centers_mm']
    # if any(math.dist(a[c],b[c]) > tolerance_mm for c in (set(a)&set(b))-{src,dst}):
    #     raise RuntimeError('Vị trí quân không liên quan thay đổi.')

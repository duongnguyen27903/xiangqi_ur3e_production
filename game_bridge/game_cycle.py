"""Local game-to-cycle contract; no network dispatch or route authorization.

Call only from a trusted in-process game integration, after game rules and
turn checks. The supplied logical board is not independent physical evidence.
Logical decoding is not a physical route or execution permit.
"""
import re


def _board(value):
    if not isinstance(value, list) or len(value) != 10:
        raise ValueError('Board must have ten rows')
    for row in value:
        if not isinstance(row, list) or len(row) != 9:
            raise ValueError('Board must have nine columns')
        if any(p is not None and (not isinstance(p, str) or not re.fullmatch(r'[rb]_[kanbrcp]', p)) for p in row):
            raise ValueError('Unknown or invalid piece on logical board')
    return [row.copy() for row in value]


def _position(value):
    if not isinstance(value, dict):
        raise ValueError('Invalid game position')
    r, c = value.get('r'), value.get('c')
    if type(r) is not int or type(c) is not int or not (0 <= r < 10 and 0 <= c < 9):
        raise ValueError('Invalid game coordinates')
    return r, c, f'{chr(65+r)}{c}'


def decode_move(command, board, revision):
    """Check contract, logical occupancy and expected result, not physical safety."""
    if not isinstance(command, dict) or command.get('type') != 'ROBOT_EXECUTE_MOVE':
        raise ValueError('Invalid game task')
    task = command.get('taskId')
    if not isinstance(task, str) or not task.strip():
        raise ValueError('Missing task identifier')
    if type(revision) is not int or revision < 0 or type(command.get('revision')) is not int or command['revision'] != revision:
        raise ValueError('Stale game revision')
    operation = command.get('operation')
    if operation not in ('PICK_AND_PLACE', 'CAPTURE_AND_MOVE'):
        raise ValueError('Unknown game operation')
    sr, sc, source = _position(command.get('from'))
    dr, dc, destination = _position(command.get('to'))
    if source == destination:
        raise ValueError('Source equals destination')
    current = _board(board)
    side = command.get('side')
    if side not in ('r', 'b') or command.get('robotSide') != side or command.get('humanSide') not in ('r', 'b') or command['humanSide'] == side:
        raise ValueError('Invalid side assignment')
    piece = current[sr][sc]
    if piece is None or piece != command.get('piece') or not piece.startswith(side+'_'):
        raise ValueError('Source piece mismatch')
    captured = current[dr][dc]
    if operation == 'PICK_AND_PLACE':
        if captured is not None or command.get('capturedPiece') is not None:
            raise ValueError('Destination occupied or inconsistent capture')
    elif (captured is None or captured != command.get('capturedPiece')
          or not captured.startswith(command['humanSide'] + '_')):
        raise ValueError('Captured piece mismatch')
    current[sr][sc] = None
    current[dr][dc] = piece
    if current != _board(command.get('expectedBoard')):
        raise ValueError('Expected board mismatch')
    return source, destination


def execute_capture(cycle, command, source, destination, *, confirmed, cancelled, progress):
    """One game task, two calls of the same cycle; never issue a driver command here."""
    if command.get('operation') != 'CAPTURE_AND_MOVE':
        raise ValueError('Expected capture task')
    before = _board(command.get('beforeBoard'))
    if decode_move(command, before, command.get('revision')) != (source, destination):
        raise ValueError('Capture coordinates mismatch')
    status = cycle.capture_status()
    if status.get('available') is not True:
        raise RuntimeError(status.get('reason') or 'Capture unavailable')
    drop = cycle.capture_endpoint()
    dr, dc, _ = _position(command['to'])
    middle = _board(before)
    middle[dr][dc] = None
    final = _board(command['expectedBoard'])
    results = []
    for phase, src, dst, old, new in (
        ('REMOVE_CAPTURED', destination, 'CAPTURE_DROP', before, middle),
        ('MOVE_ATTACKER', source, destination, middle, final),
    ):
        if cancelled():
            raise RuntimeError('Capture cancelled; verify actual board')
        progress(phase)
        step = dict(command, beforeBoard=_board(old), expectedBoard=_board(new))
        result = cycle.execute_game(src, dst, command=step, confirmed=confirmed,
                                    cancelled=cancelled, progress=progress,
                                    capture_context=drop, capture_partner=source)
        if (not isinstance(result, dict) or result.get('completed') is not True
                or result.get('home_reached') is not True):
            detail = result.get('error', 'incomplete') if isinstance(result, dict) else 'no result'
            raise RuntimeError(phase + ': ' + str(detail) + '; verify actual board')
        results.append(result)
        if cancelled():
            raise RuntimeError('Capture cancelled; verify actual board')
    return {'completed': True, 'home_reached': True, 'cycles': results}

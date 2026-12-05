"""Independent illustrative pick/place. No device, camera, game or calibration imports."""
import time
from html import escape
from robot_controller.path_search import shortest_path

CELLS = tuple(f'{row}{col}' for row in 'ABCDEFGHIJ' for col in range(9))
# One illustrative transfer-layer obstacle, not a physical board measurement.
OBSTACLE = 'E5'


def neighbors(cell):
    row, col = ord(cell[0]), int(cell[1])
    for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        nxt = f'{chr(row + dr)}{col + dc}'
        if nxt in CELLS:
            yield nxt, 1.


def plan(source, destination):
    if source not in CELLS or destination not in CELLS or source == destination:
        raise ValueError('Chọn hai ô khác nhau trên bàn cờ.')
    if OBSTACLE in (source, destination):
        raise ValueError('Ô E5 là vật cản minh họa tại tầng di chuyển; chọn ô khác.')
    route = shortest_path(source, destination, neighbors, lambda a, b: b != OBSTACLE)
    if route is None:
        raise ValueError('Không tìm được đường trong lưới mô phỏng.')
    return route


def steps(route):
    source, destination = route[0], route[-1]
    yield 'Tiếp cận nguồn', source, source, 'mở', 'trên cao'
    yield 'Hạ tay gắp', source, source, 'mở', 'thấp'
    yield 'Gắp quân', source, source, 'đóng', 'thấp'
    yield 'Nâng quân', source, source, 'đóng', 'trên cao'
    for cell in route[1:]:
        yield 'Chuyển quân', cell, cell, 'đóng', 'trên cao'
    yield 'Hạ quân', destination, destination, 'đóng', 'thấp'
    yield 'Đặt quân', destination, destination, 'mở', 'thấp'
    yield 'Hoàn tất', destination, destination, 'mở', 'trên cao'


def render(route, step):
    phase, arm, piece, grip, height = step
    def xy(cell):
        return 32+int(cell[1])*38, 24+(ord(cell[0])-65)*31
    def label(x,y,s):
        return f'<text x="{x}" y="{y}" text-anchor="middle" font-size="10" fill="#334155">{escape(str(s))}</text>'
    parts = ['<svg viewBox="0 0 370 330" role="img" aria-label="Mô phỏng gắp đặt" style="width:100%;max-width:520px;background:#f4e6cc;border-radius:8px">']
    for row in range(10):
        y=24+row*31
        parts.append(f'<line x1="32" x2="336" y1="{y}" y2="{y}" stroke="#b69b70"/>')
        parts.append(label(13,y+3,chr(65+row)))
    for col in range(9):
        x=32+col*38
        parts.append(f'<line x1="{x}" x2="{x}" y1="24" y2="303" stroke="#b69b70"/>')
        parts.append(label(x,319,col))
    ox,oy=xy(OBSTACLE)
    parts.append(f'<rect x="{ox-12}" y="{oy-12}" width="24" height="24" rx="3" fill="#475569"/>')
    points=' '.join(f'{x},{y}' for x,y in map(xy,route))
    parts.append(f'<polyline points="{points}" fill="none" stroke="#0f766e" stroke-width="3" stroke-dasharray="5 3"/>')
    for cell, color in ((route[0],'#2563eb'),(route[-1],'#0f766e')):
        x,y=xy(cell);parts.append(f'<circle cx="{x}" cy="{y}" r="14" fill="none" stroke="{color}" stroke-width="2"/>')
    x,y=xy(piece)
    parts.append(f'<circle cx="{x}" cy="{y}" r="9" fill="#dca15c" stroke="#784a20" stroke-width="1.5"/>')
    parts.append(f'<text x="{x}" y="{y+4}" text-anchor="middle" font-size="12" fill="#713f12">兵</text>')
    x,y=xy(arm); gap=11 if grip=='đóng' else 17
    parts.append(f'<path d="M{x-gap} {y+9} V{y-14} H{x+gap} V{y+9}" stroke="#334155" stroke-width="3" fill="none"/>')
    parts.append('</svg>')
    return (f'<p><strong>{escape(phase)}</strong> · Tay gắp {escape(grip)} · {escape(height)}</p>'
            f'<p>Dijkstra: {escape(" → ".join(route))} · {len(route)-1} bước</p>' + ''.join(parts))


def simulate(source, destination):
    try:
        route = plan(source, destination)
    except ValueError as exc:
        yield '<p>'+escape(str(exc))+'</p>'
        return
    for step in steps(route):
        yield render(route, step)
        time.sleep(.18)

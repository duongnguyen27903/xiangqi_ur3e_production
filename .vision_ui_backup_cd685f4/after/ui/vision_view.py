"""Gradio adapter only; consume results, never run inference."""
import cv2
import numpy as np
from camera.fixed_camera import CELLS, CORNERS, grid_pixels, matrix
from vision.a0_focus import highlight_a0
import base64
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

LABEL_TO_CHINESE = {
    ".": "Ô trống", "x": "Bị che khuất",
    "K": "红帅", "A": "红士", "B": "红相", "N": "红马",
    "R": "红车", "C": "红炮", "P": "红兵",
    "k": "黑将", "a": "黑仕", "b": "黑象", "n": "黑傌",
    "r": "黑車", "c": "黑砲", "p": "黑卒",
}
LABEL_TO_IMAGE = {
    "K": "red_K.png", "A": "red_A.png", "B": "red_B.png",
    "N": "red_N.png", "R": "red_R.png", "C": "red_C.png",
    "P": "red_P.png", "k": "black_k.png", "a": "black_a.png",
    "b": "black_b.png", "n": "black_n.png", "r": "black_r.png",
    "c": "black_c.png", "p": "black_p.png",
}
_image_cache = {}


def image_data(filename: str) -> str:
    if filename not in _image_cache:
        path = ROOT / "resources" / filename
        if not path.is_file():
            return ""
        _image_cache[filename] = "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")
    return _image_cache[filename]


def board_html(labels):
    rows = []
    for row in labels:
        cells = []
        for label in row:
            if label == ".":
                content = ""
            elif label == "x":
                content = '<span style="color:#dc2626;font-weight:bold">UNKNOWN</span>'
            else:
                src = image_data(LABEL_TO_IMAGE.get(label, ""))
                content = f'<img src="{src}" width="48" height="48" style="object-fit:contain">' if src else label
            title = LABEL_TO_CHINESE.get(label, label)
            cells.append(
                '<td title="{}" style="width:52px;height:52px;text-align:center;'
                'border:1px solid #9b825d;background:#f0dfbd">{}</td>'.format(title, content)
            )
        rows.append("<tr>" + "".join(cells) + "</tr>")
    return '<div style="overflow:auto"><table style="border-collapse:collapse;margin:auto">{}</table></div>'.format("".join(rows))


def render(runtime):
    try:
        raw = runtime.raw.fresh().frame
    except ValueError:
        raw = None
    observation = runtime.onnx_worker.latest()
    socket = runtime.publisher.status_text()
    if observation is None:
        return raw,None,None,[], '<p>Chưa có kết quả ONNX mới.</p>', runtime.onnx_worker.status().get('note',''),socket
    result = observation.report
    overlay = observation.rgb.copy()
    color = (40,230,90) if result['lock_ok'] else (255,175,40)
    points = np.asarray(observation.corners,dtype=float)
    grid_points = np.asarray(result['saved_corners'],dtype=float) if result['lock_ok'] and result['saved_corners'] is not None else points
    for cell,uv in zip(CELLS,grid_pixels(matrix(grid_points,overlay.shape))):
        u,v = map(int,np.round(uv))
        cv2.circle(overlay,(u,v),3,color,-1)
        cv2.putText(overlay,cell,(u+4,v-4),cv2.FONT_HERSHEY_SIMPLEX,.35,color,1,cv2.LINE_AA)
    highlight_a0(overlay,grid_points)
    if result['lock_ok']:
        for uv in points:
            cv2.drawMarker(overlay,tuple(np.round(uv).astype(int)),(255,65,65),cv2.MARKER_CROSS,9,1)
    drift = result.get('drift_px') or {}
    note = f"ONNX {result['known_cells']}/90 | {result['elapsed_s']:.2f}s | {result['note']}"
    if drift:
        note += ' | Lệch góc: '+', '.join(f'{k}={v:.1f}px' for k,v in drift.items())+f" (ngưỡng {result['drift_limit_px']}px)"
    table = [[LABEL_TO_CHINESE.get(ch,ch) for ch in row] for row in observation.labels]
    html = board_html(observation.labels)
    if not result['lock_ok']:
        html = '<p style="color:#a65b00">Nhận diện ảnh trực tiếp; chưa xác minh ánh xạ vật lý. Không dùng để chạy robot.</p>'+html
    return raw,overlay,observation.rectified,table,html,note,socket


def render_yolo(runtime):
    """Display the last completed inference on its own image, never the live frame."""
    import time
    from html import escape
    status = runtime.yolo_worker.status()
    state = str(status.get('state', 'unknown'))
    mode = 'nền' if runtime.yolo_worker.enabled else 'theo tác vụ'
    snapshot = runtime.vision.yolo.last_display()
    if snapshot is None:
        return None, f"**YOLO ({mode}):** chưa có ảnh nhận diện · {escape(state)}", []
    bgr, rows, captured, source = snapshot
    # cvtColor allocates a new buffer. Never draw into cached inference input.
    overlay = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    h, w = overlay.shape[:2]
    data = []
    for name, confidence, bbox, center in rows:
        if not np.isfinite((*bbox, *center, confidence)).all():
            continue
        x1,y1,x2,y2 = [int(round(v)) for v in bbox]
        x1,x2 = [max(0,min(w-1,x)) for x in (x1,x2)]
        y1,y2 = [max(0,min(h-1,y)) for y in (y1,y2)]
        u,v = map(lambda x:int(round(x)),center)
        color = (239,80,80) if name.startswith('red_') else (50,210,240)
        cv2.rectangle(overlay,(x1,y1),(x2,y2),color,2)
        if 0 <= u < w and 0 <= v < h:
            cv2.circle(overlay,(u,v),4,(255,235,60),-1)
        cv2.putText(overlay,f'{confidence:.2f}',(x1,max(14,y1-4)),cv2.FONT_HERSHEY_SIMPLEX,.48,color,1,cv2.LINE_AA)
        data.append({'class':name,'confidence':confidence,'bbox_xyxy':list(bbox),'pixel_uv':list(center)})
    age = 'không rõ' if captured is None else f'{max(0.0,time.monotonic()-captured):.1f} s trước'
    origin = {'task':'tác vụ','background':'nền'}.get(source,'không rõ')
    note = (f'**YOLO ({mode}):** {len(data)} detection · ảnh lưu từ {origin}, {age} · '
            f'trạng thái nền: {escape(state)}. Đây là ảnh lịch sử, không phải ảnh camera trực tiếp hoặc xác minh chuyển động.')
    return overlay,note,data


def render_vision(runtime):
    existing = render(runtime)
    try:
        yolo = render_yolo(runtime)
    except Exception as exc:
        # Keep existing camera/ONNX output available when YOLO display fails.
        yolo = (None, f'Không hiển thị được YOLO: {type(exc).__name__}', [])
    return (*existing,*yolo)

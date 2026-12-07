"""Read-only dashboard display for the existing one-camera session."""
import time
import numpy as np
import cv2
from camera.fixed_camera import CORNERS, corner_alignment, matrix
from vision.a0_focus import highlight_a0, locked_diagram


def camera_health(fixed, now=None):
    now = time.monotonic() if now is None else now
    raw = fixed.raw
    if raw is None:
        return '**Camera:** Chưa nhận ảnh.'
    age = max(0., now - raw[0])
    if age > 5:
        return f'**Camera: ảnh cũ ({age:.1f} giây).** Kiểm tra kết nối USB D435i; không dùng ảnh này để khóa góc.'
    h, w = raw[1].shape[:2]
    latest = fixed.latest
    if latest is None or now - latest[0] > 5:
        detail = 'chưa có 4 góc ONNX hợp lệ (có thể bị che)'
    elif fixed.data.get('corners') is None:
        detail = 'có góc ONNX, chưa khóa'
    else:
        try:
            fixed.locked()
            detail = 'khóa góc đang đạt kiểm tra'
        except ValueError:
            detail = 'ảnh trực tiếp, khóa góc chưa đạt kiểm tra'
    return f'**Camera:** {w} × {h} · ảnh {age:.1f}s trước · {detail}.'


def locked_camera_view(fixed):
    """Use only fresh, matching-resolution imagery; otherwise a clearly labeled schematic."""
    fixed.saved_lock()
    corners = fixed.data['corners']
    w, h = fixed.data['image_wh']
    u, v = corners[0]
    label = f'A0 khóa: ({u:.1f}, {v:.1f}) px. '
    try:
        frame = fixed.raw_frame()
        if frame.shape[:2] != (h,w):
            raise ValueError('Độ phân giải camera khác ảnh khóa')
    except ValueError as exc:
        return locked_diagram(corners, (w,h)), label + f'SƠ ĐỒ LƯU, không phải ảnh camera. {exc}'
    img = np.array(frame, copy=True)
    highlight_a0(img,corners)
    # When possible, compare both sets on the EXACT same recognized frame.
    # Draw saved labels/rings and current ONNX crosses independently.
    try:
        _,observed,points,_ = fixed.require_fresh()
        if observed.shape[:2] != (h,w):
            raise ValueError('Kích thước mẫu ONNX khác ảnh khóa')
        img=np.array(observed,copy=True)
        highlight_a0(img,corners)
        matrix(points,img.shape)
        comparison=corner_alignment(points,corners,fixed.drift_px)
        for cell,uv in zip(CORNERS, np.asarray(points)[comparison['permutation']]):
            u,v=map(int,np.round(uv))
            cv2.drawMarker(img,(u,v),(40,230,90),cv2.MARKER_CROSS,22,2)
        raw = comparison['raw_drift_px']
        aligned = comparison['drift_px']
        detail=(comparison['status']+' | raw: '+', '.join(f'{k}={v:.1f}' for k,v in raw.items())+
                ' px | aligned: '+', '.join(f'{k}={v:.1f}' for k,v in aligned.items())+' px')
        fixed.locked()
        detail += ' | khóa đạt tại thời điểm chụp.'
    except ValueError as exc:
        detail = locals().get('detail','')+' | Chưa đạt kiểm tra khóa: '+str(exc)
    return img, label+'Ảnh đối chiếu (vòng tròn: khóa; dấu + xanh: ONNX trực tiếp). '+detail

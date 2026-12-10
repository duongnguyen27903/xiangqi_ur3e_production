"""Pinned, local, reversible Vision UI candidate. No hardware imports or writes."""
from pathlib import Path
import argparse, subprocess, hashlib, tempfile, shutil, sys, difflib
BASE='cd685f4fe689c0fae99d21992b7eac89f0136627'
BLOBS={'ui/workbench.py':'d7f7b8b1f0eeea77494516beacc916f0c3dea1d1','ui/vision_view.py':'38a3df50fd40017ba6ea7bf171a181702f3b1d80','vision/worker.py':'07c5daecf49dc09e818c78d1a588a705c1193109','vision/runtime.py':'0bde47f73c8b4a96b517c9e795a9b6a471c0e140','ui/dashboard.css':'39b7c31f272f7d9aed8c86cff145d29bcfbc2709','ROADMAP.md':'ac70c89dd8e8b22c6fd77ecb16de57b432d71623','PROJECT_STATE.md':'c6b70f69e0aff834f72f295232266bdace1aac15','ARCHITECTURE.md':'f86ba600aa6f8334fc90cfdf233e35245e73af58','SYSTEM_DESCRIPTION.md':'c9de926ef4a33661cbd9388bbd7c8da39644bf17','docs/tracking/decisions.md':'d0465f540ed372eb38c65cad3f69b0dc8a1bd3be'}
BACKUP='.vision_ui_backup_cd685f4'

def once(s,a,b):
    if s.count(a)!=1: raise ValueError('Expected one anchor: '+repr(a[:120]))
    return s.replace(a,b,1)

def workbench(s):
    s=once(s,'from ui.vision_view import render','from ui.vision_view import render_vision')
    s=once(s,'        return render(runtime)','        return render_vision(runtime)')
    s=once(s,'NAV_ITEMS = [("01 Camera", "camera"),','NAV_ITEMS = [("01 Vision", "camera"),')
    s=once(s,'''                with gr.Accordion("Camera nguồn · RealSense D435i",open=True,elem_id="raw-camera-panel"):
                    camera_input=dashboard_image(label="D435i RGB · tự kết nối",type="numpy",interactive=False,height=180,elem_id="camera-input")
                    image_zoom("camera-input")
                keypoints_output=dashboard_image(label="Ảnh camera + ONNX / lưới 90 điểm / A0",height=280,interactive=False,elem_id="camera-overlay")
                image_zoom("camera-overlay")
                gr.Markdown("A0 đỏ · Các góc khác xanh dương · Lưới xanh khi kiểm tra khóa đạt. Ảnh có thể bị che khi robot thao tác.",elem_classes=["small-note"])
''','')
    s=once(s,'''                    with gr.Tab('01 · Camera / YOLO',id="camera"):
                        gr.Markdown("## 01 · Camera & nhận diện\\nDữ liệu chuẩn chỉ đọc. Khi cần hiệu chuẩn, đóng ứng dụng và mở start_calibration.bat.")
                        with gr.Accordion("Nhận diện bàn cờ / game",open=True):
                            rectified_output=dashboard_image(label="Ảnh chỉnh phối cảnh",height=280,interactive=False,elem_id="camera-rectified")
                            image_zoom("camera-rectified")
                            board_output=gr.HTML(elem_id="recognized-board")
                            with gr.Accordion("Dữ liệu nhận diện / WebSocket",open=False):
                                labels_output=gr.Dataframe(headers=[f"Cột {i + 1}" for i in range(9)],interactive=False,wrap=True)
                                timing_output=gr.Textbox(label="Chẩn đoán",interactive=False)
                                socket_output=gr.Textbox(label="WebSocket",interactive=False)
''','''                    with gr.Tab('01 · Vision',id="camera"):
                        gr.Markdown("## 01 · Vision · chỉ đọc", elem_id="vision-heading")
                        with gr.Row(elem_id="vision-images", equal_height=True):
                            with gr.Column(scale=1,min_width=220):
                                camera_input=dashboard_image(label="Camera · D435i RGB",type="numpy",interactive=False,height=230,elem_id="camera-input")
                                image_zoom("camera-input")
                            with gr.Column(scale=1,min_width=220):
                                keypoints_output=dashboard_image(label="ONNX · lưới 90 điểm / A0",height=230,interactive=False,elem_id="camera-overlay")
                                image_zoom("camera-overlay")
                            with gr.Column(scale=1,min_width=220):
                                yolo_output=dashboard_image(label="YOLO · ảnh nhận diện gần nhất",height=230,interactive=False,elem_id="camera-yolo")
                                image_zoom("camera-yolo")
                        yolo_note=gr.Markdown("YOLO: chờ kết quả nhận diện.",elem_id="vision-yolo-status")
                        with gr.Row(elem_id="vision-details",equal_height=True):
                            with gr.Column(scale=1,min_width=220):
                                rectified_output=dashboard_image(label="ONNX · ảnh chỉnh phối cảnh",height=240,interactive=False,elem_id="camera-rectified")
                                image_zoom("camera-rectified")
                            with gr.Column(scale=1,min_width=220):
                                gr.Markdown("**Bàn cờ ONNX**")
                                board_output=gr.HTML(elem_id="recognized-board")
                            with gr.Column(scale=1,min_width=220):
                                timing_output=gr.Textbox(label="Chẩn đoán ONNX",interactive=False,lines=3)
                                socket_output=gr.Textbox(label="WebSocket",interactive=False)
                                gr.Markdown("Các ảnh có thể khác thời điểm. YOLO chỉ hiển thị lần suy luận đã có, không tự chạy model. Hiệu chuẩn: đóng runtime rồi mở start_calibration.bat.")
                        with gr.Accordion("Dữ liệu ONNX / YOLO",open=False):
                            labels_output=gr.Dataframe(headers=[f"Cột {i + 1}" for i in range(9)],interactive=False,wrap=True)
                            yolo_data=gr.JSON(label="YOLO · detection thô (chỉ đọc)")
''')
    s=once(s,'[camera_input,keypoints_output,rectified_output,labels_output,board_output,timing_output,socket_output], queue=False','[camera_input,keypoints_output,rectified_output,labels_output,board_output,timing_output,socket_output,yolo_output,yolo_note,yolo_data], queue=False')
    return s

WORKER_METHODS='''    def _remember_display(self, bgr, detections, captured_monotonic, source):
        """Diagnostic-only snapshot of the actual inference input; no model calls."""
        try:
            rows = tuple((str(d.class_name), float(d.confidence),
                          tuple(float(v) for v in d.bbox_xyxy),
                          tuple(float(v) for v in d.center_uv)) for d in detections)
            # Keep one frame only; UI converts it to a separate RGB buffer.
            snapshot = (bgr.copy(), rows, captured_monotonic, source)
            with self._display_lock:
                self._display_snapshot = snapshot
        except Exception:
            # Observation failure must not affect the physical task result.
            with self._display_lock:
                self._display_snapshot = None

    def last_display(self):
        """Borrow a read-only snapshot; renderer must not mutate its image."""
        with self._display_lock:
            return self._display_snapshot

'''

def worker(s):
    s=once(s,'''        self._model = None

    def detect(self, bgr):''','''        self._model = None
        self._display_lock = threading.Lock()
        self._display_snapshot = None

    def detect(self, bgr, *, captured_monotonic=None, source='unknown'):''')
    s=once(s,'''            return self._model.detect(bgr)

    def process(self, item):''','''            detections = self._model.detect(bgr)
            self._remember_display(bgr, detections, captured_monotonic, source)
            return detections

'''+WORKER_METHODS+'''    def process(self, item):''')
    return once(s,'        detections = self.detect(cv2.cvtColor(frame, cv2.COLOR_RGB2BGR))','        detections = self.detect(cv2.cvtColor(frame, cv2.COLOR_RGB2BGR), captured_monotonic=item.received_monotonic, source="background")')

def runtime(s):
    return once(s,'                detections=self.yolo.detect(cv2.cvtColor(frame,cv2.COLOR_RGB2BGR))','                detections=self.yolo.detect(cv2.cvtColor(frame,cv2.COLOR_RGB2BGR), captured_monotonic=captured_monotonic, source="task")')

VIEW_ADDITION='''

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
'''

def view(s):
    if 'def render_vision(' in s: raise ValueError('Vision UI already exists')
    return s.rstrip()+'\n'+VIEW_ADDITION

CSS_ADDITION='''
/* Vision candidate: one full-width workspace, no fixed camera column. */
#dashboard-workspace { flex-direction: column !important; gap: 8px !important; }
#dashboard-camera, #dashboard-controls { flex: 0 0 auto !important; width: 100% !important; }
#dashboard-camera { position: static !important; max-height: none !important; overflow: visible !important; padding: 6px 10px !important; gap: 3px !important; }
#dashboard-camera .section-title { display: none; }
#dashboard-controls { padding: 0 !important; }
#vision-heading h2 { margin: 0; }
#vision-images, #vision-details { gap: 8px !important; align-items: flex-start !important; }
#vision-yolo-status p { font-size: .82rem; margin: 0; }
#camera-yolo { min-width: 0 !important; max-width: 100% !important; }
#camera-yolo :is(img,video,canvas) { max-width: 100% !important; max-height: 100%; object-fit: contain; }
#camera-yolo button:is([aria-label*="ullscreen"],[title*="ullscreen"]) { display: none !important; }
#recognized-board table { width: min(100%, 225px); }
#recognized-board td img { max-width: 88%; height: auto; }
@media (min-width: 1000px) and (max-height: 900px) {
  #vision-images :is(#camera-input,#camera-overlay,#camera-yolo), #camera-rectified { max-height: 190px; }
  #recognized-board table { width: min(100%, 180px); }
}
'''
DOC='''

## Unified read-only Vision dashboard HF01 — candidate (10/12/2026)
- Base `stable_code` `cd685f4fe689c0fae99d21992b7eac89f0136627`; last recorded whole-ticket acceptance V8.1-T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`. T08/T11 scoped UI candidate; Excel tracker STALE.
- Move raw D435i, ONNX overlay, rectified board, logical board and YOLO into one full-width Vision tab. Keep robot/gripper/manual cycle controls in their existing tabs. UI reads existing camera/ONNX and YOLO diagnostic cache; keeps 2s refresh, no new inference calls. YOLO cache contains only the last successful inference input and immutable detection values, shows capture age and origin, never overlays stale coordinates on new camera data. Background YOLO remains unchanged (off on base). No change to model, confidence, camera rate, task validation, planning, game or hardware commands.
- Cache adds one image copy per successful YOLO inference and a short independent display lock; UI rendering still uses CPU. Offline focused source-shaped fixture tests only; local installer checks exact HEAD and input blobs and compiles all changed Python before writing. No complete checkout (DNS unavailable), actual Windows/Gradio browser/hardware acceptance, or stable claim. No commit/push by installer. HF01 corrects the exact background YOLO call anchor (space after comma); all ten replacement anchors independently matched once against pinned GitHub source.
'''

def transform(path,s):
    if path=='ui/workbench.py': return workbench(s)
    if path=='ui/vision_view.py': return view(s)
    if path=='vision/worker.py': return worker(s)
    if path=='vision/runtime.py': return runtime(s)
    if path=='ui/dashboard.css': return s.rstrip()+'\n'+CSS_ADDITION
    return s.rstrip()+'\n'+DOC

def git(root,*args):
    p=subprocess.run(['git','-C',str(root),*args],capture_output=True,check=True)
    return p.stdout

def blob(data): return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()

def candidate(root):
    if git(root,'rev-parse','HEAD').decode().strip()!=BASE: raise ValueError('Wrong HEAD; expected '+BASE)
    original={}; changed={}
    for path,sha in BLOBS.items():
        canonical=git(root,'show',f'HEAD:{path}')
        if blob(canonical)!=sha: raise ValueError('Wrong Git blob: '+path)
        actual=(root/path).read_bytes()
        if actual.replace(b'\r\n',b'\n')!=canonical.replace(b'\r\n',b'\n'): raise ValueError('Modified target: '+path)
        # Check staged edits too; unrelated user config is deliberately untouched.
        if git(root,'diff','--cached','--name-only','--',path).strip(): raise ValueError('Staged target: '+path)
        result=transform(path,canonical.decode('utf-8').replace('\r\n','\n'))
        if path.endswith('.py'): compile(result,path,'exec')
        original[path]=actual
        changed[path]=result.replace('\n','\r\n').encode('utf-8') if b'\r\n' in actual else result.encode('utf-8')
    return original,changed

def write_atomic(path,data):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        f.write(data); tmp=Path(f.name)
    try: tmp.replace(path)
    finally:
        if tmp.exists(): tmp.unlink()

def main():
    p=argparse.ArgumentParser(); p.add_argument('--check',action='store_true'); p.add_argument('--rollback',action='store_true'); p.add_argument('--root',type=Path,default=Path(__file__).resolve().parent); args=p.parse_args()
    root=args.root.resolve(); backup=root/BACKUP
    if args.rollback:
        if not backup.is_dir(): raise ValueError('Backup not found')
        # Refuse to overwrite edits made after the update.
        for path in BLOBS:
            if (root/path).read_bytes()!=(backup/'after'/path).read_bytes(): raise ValueError('Changed since update: '+path)
        for path in BLOBS: write_atomic(root/path,(backup/'before'/path).read_bytes())
        shutil.rmtree(backup); print('Rollback complete'); return
    originals,changes=candidate(root)
    if args.check:
        print('Exact HEAD, all target blobs, anchors and Python syntax OK. No files written.'); return
    if backup.exists(): raise ValueError('Backup already exists; inspect or rollback first')
    for path in BLOBS:
        for group,data in [('before',originals[path]),('after',changes[path])]:
            dest=backup/group/path; dest.parent.mkdir(parents=True,exist_ok=True); dest.write_bytes(data)
    written=[]
    try:
        for path,data in changes.items():
            if (root/path).read_bytes()!=originals[path]: raise ValueError('Target changed during apply: '+path)
            write_atomic(root/path,data); written.append(path)
    except Exception:
        for path in reversed(written): write_atomic(root/path,originals[path])
        raise
    print('Candidate applied; backup:',backup)
    print('Changed:',', '.join(changes)); print('No commit/push. Hardware acceptance pending.')

if __name__=='__main__':
    try: main()
    except Exception as exc: print('ERROR:',exc,file=sys.stderr); sys.exit(1)

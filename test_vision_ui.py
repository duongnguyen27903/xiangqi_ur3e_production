"""Focused offline checks. Source-shaped fixtures; no hardware or model files."""
import unittest, types, threading, time
import cv2, numpy as np
from update_vision import worker, runtime, view, workbench, CSS_ADDITION, BLOBS, BASE

# Exact class body from the pinned GitHub source (other workers not needed here).
SOURCE='''class YoloRuntime:
    """Independent RGB inference. Pixel centers are diagnostic, not Base coordinates."""
    def __init__(self, root, config, intrinsics):
        self.root, self.config, self.intrinsics = root, config, intrinsics
        self._lock = threading.Lock()
        self._model = None

    def detect(self, bgr):
        with self._lock:
            if self._model is None:
                import torch
                torch.set_num_threads(1)
                from vision.yolo_detector import YoloPieceDetector
                c = self.config['yolo']
                self._model = YoloPieceDetector(str(self.root/c['weights']), c['confidence'], c['image_size'], augment=False)
            return self._model.detect(bgr)

    def process(self, item):
        import cv2
        import numpy as np
        frame = item.frame
        if self.intrinsics is not None:
            h, w = frame.shape[:2]
            if self.intrinsics['image_wh'] != [w,h]:
                raise ValueError('Intrinsics resolution mismatch')
            frame = cv2.undistort(frame, np.asarray(self.intrinsics['camera_matrix'], float), np.asarray(self.intrinsics['dist_coeffs'], float))
        detections = self.detect(cv2.cvtColor(frame, cv2.COLOR_RGB2BGR))
        points = [{'class':d.class_name, 'confidence':float(d.confidence), 'pixel_uv':[float(x) for x in d.center_uv]} for d in detections]
        return ({'state':'recognized', 'count':len(points), 'note':'Tâm pixel; Base XY chỉ ánh xạ khi yêu cầu và đủ dữ liệu hiệu chuẩn', 'motion_authorized':False}, points)
'''
class MockModel:
    def __init__(self):
        self.calls=0
        self.result=[types.SimpleNamespace(class_name='red_horse',confidence=.72,bbox_xyxy=(3.,4.,22.,25.),center_uv=(12.,14.))]
    def detect(self,img): self.calls+=1; return self.result

class Tests(unittest.TestCase):
    def setUp(self):
        ns={'threading':threading}; exec(compile(worker(SOURCE),'worker_fixture','exec'),ns)
        self.y=ns['YoloRuntime'](None,{},None); self.y._model=MockModel()
        self.r=types.SimpleNamespace(vision=types.SimpleNamespace(yolo=self.y),yolo_worker=types.SimpleNamespace(enabled=False,status=lambda:{'state':'on_demand'}))
        self.ns={'cv2':cv2,'np':np}; exec(compile(view('def render(runtime):\n    return tuple(range(7))\n'),'view_fixture','exec'),self.ns)
        self.image=np.zeros((40,50,3),np.uint8);self.image[:,:,0]=127
    def test_no_snapshot_no_inference(self):
        im,note,rows=self.ns['render_yolo'](self.r)
        self.assertIsNone(im); self.assertIn('chưa có',note); self.assertEqual(rows,[]);self.assertEqual(self.y._model.calls,0)
    def test_task_preserves_result(self):
        result=self.y.detect(self.image,captured_monotonic=time.monotonic(),source='task')
        self.assertIs(result,self.y._model.result);self.assertEqual(self.y._model.calls,1)
        self.assertEqual(self.y.last_display()[3],'task')
    def test_display_input_exact_and_not_mutated(self):
        original=self.image.copy();self.y.detect(self.image,captured_monotonic=time.monotonic(),source='task'); self.image[:]=0
        before=self.y.last_display()[0].copy()
        overlay,note,rows=self.ns['render_yolo'](self.r)
        np.testing.assert_array_equal(before,original);np.testing.assert_array_equal(self.y.last_display()[0],before)
        self.assertEqual(tuple(overlay[39,49]),(0,0,127));self.assertIn('lịch sử',note);self.assertEqual(rows[0]['pixel_uv'],[12.,14.]);self.assertEqual(self.y._model.calls,1)
    def test_background_preserves_points_and_source(self):
        item=types.SimpleNamespace(frame=self.image,received_monotonic=time.monotonic()); state,points=self.y.process(item)
        self.assertEqual(points,[{'class':'red_horse','confidence':.72,'pixel_uv':[12.,14.]}]);self.assertFalse(state['motion_authorized']);self.assertEqual(self.y.last_display()[3],'background');self.assertEqual(self.y.last_display()[2],item.received_monotonic)
    def test_cache_error_does_not_break_model_result(self):
        self.y._model.result=[object()];result=self.y.detect(self.image)
        self.assertIs(result,self.y._model.result);self.assertIsNone(self.y.last_display())
    def test_render_preserves_existing_outputs(self):
        output=self.ns['render_vision'](self.r);self.assertEqual(output[:7],tuple(range(7)));self.assertEqual(len(output),10)
    def test_render_failure_isolated(self):
        self.r.vision.yolo=None;output=self.ns['render_vision'](self.r);self.assertEqual(output[:7],tuple(range(7)));self.assertIsNone(output[7]);self.assertIn('Không hiển thị',output[8])
    def test_exact_github_worker_anchor(self):
        self.assertIn("cv2.cvtColor(frame, cv2.COLOR_RGB2BGR), captured_monotonic=item.received_monotonic",worker(SOURCE))
        with self.assertRaisesRegex(ValueError,"Expected one anchor"):
            worker(SOURCE.replace("frame, cv2.COLOR_RGB2BGR", "frame,cv2.COLOR_RGB2BGR"))
    def test_task_call_anchor(self):
        s='                detections=self.yolo.detect(cv2.cvtColor(frame,cv2.COLOR_RGB2BGR))'; self.assertIn('captured_monotonic=captured_monotonic, source="task"',runtime(s))
    def test_gradio_vision_layout_smoke(self):
        import gradio as gr, textwrap
        source=next(c for c in workbench.__code__.co_consts if isinstance(c,str) and "with gr.Tab('01 · Vision'" in c)
        namespace={'gr':gr,'dashboard_image':gr.Image,'image_zoom':lambda *args:None}
        with gr.Blocks() as app:
            with gr.Tabs():
                exec(compile(textwrap.dedent(source),'vision_layout_fixture','exec'),namespace)
        ids={v.get('props',{}).get('elem_id') for v in app.config['components']}
        self.assertTrue({'camera-input','camera-overlay','camera-yolo','camera-rectified','recognized-board'} <= ids)
        for name in ('camera_input','keypoints_output','rectified_output','labels_output','board_output','timing_output','socket_output','yolo_output','yolo_note','yolo_data'):
            self.assertIn(name,namespace)
    def test_scope_and_css(self):
        self.assertNotIn('config/camera1_fixed.yaml',BLOBS);self.assertNotIn('system/runtime.py',BLOBS);self.assertIn('flex-direction: column',CSS_ADDITION);self.assertIn('#camera-yolo',CSS_ADDITION)

if __name__=='__main__': unittest.main(verbosity=2)

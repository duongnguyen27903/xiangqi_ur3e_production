> **T11.09 candidate:** `run_all.bat` starts core with optional Workbench; `run_all.bat --headless` starts core and Game Server without Gradio. See the T11.09 section below; older webcam instructions are historical.

> **T11.05 candidate:** tab 05 và tab 07 của Workbench đã bỏ; chỉ giữ tab 08 cho chu trình riêng (xem trước được, chạy thật chưa khả dụng). Dữ liệu đo và các công cụ hiệu chuẩn riêng giữ nguyên. Xem PROJECT_STATE.md.

> **Mô tả hệ thống hiện hành:** xem [SYSTEM_DESCRIPTION.md](SYSTEM_DESCRIPTION.md), [PROJECT_STATE.md](PROJECT_STATE.md) và [ARCHITECTURE.md](ARCHITECTURE.md). Các phần V7 bên dưới là lịch sử; trạng thái V8 xem tracking.

> **V8.1 T02 runtime:** gói vận hành không chứa bộ test hoặc CLI nghiệm thu A0. Công cụ kiểm thử lưu trong gói phát triển riêng. Các màn hình kỹ thuật cũ vẫn còn cho đến T11/T13; gắp–đặt thật vẫn bị chặn nếu thiếu bộ cấp tuyến đã nghiệm thu.

> **V7.33 cập nhật:** đọc [README_GAME_V7_33.md](README_GAME_V7_33.md) trước. Tài liệu V7 Lite dưới đây là lịch sử kiến trúc ban đầu; phần game/driver/khởi động đã được cập nhật ở tài liệu mới. Chưa nghiệm thu gắp đặt thật.

# Xiangqi UR3e V7 Lite — Single Fixed Camera / READ-ONLY

Bản V7 phát triển từ `xiangqi_ur3e_staging` V6. Đây là bản hiệu chuẩn và xem trước tọa độ, chưa phải bản điều khiển robot tự động. Không có lệnh di chuyển robot hay ghi Modbus trong luồng V7. Game trên dashboard vẫn chạy mô phỏng như V6.

## 0. Gói Lite và model

- Bản đầy đủ có đủ 3 model. Nếu tải bản source-only, đặt ba ZIP `v7_model_1_corners.zip`, `v7_model_2_pieces_onnx.zip`, `v7_model_3_yolo.zip` cạnh `setup_once.bat` (không cần giải nén từng ZIP). Script tự giải nén đúng file và xác minh SHA-256. Không tải model từ Internet.
- Nếu đã có V6/V7 cũ, có thể chép hai ONNX đúng tên vào đường dẫn cũ `onnx/` và chép `models/camera2/xiangqi_piece_yolo.pt` vào `models/xiangqi_piece_yolo.pt`. Có thể giữ đường dẫn YOLO cũ trong thư mục Lite: prepare_models.py sẽ tự chuyển bản hợp lệ. Không chép nhầm model 4_v3.onnx.
- Mã nguồn dùng `models/xiangqi_piece_yolo.pt`, không còn thư mục camera2 trong luồng mới. Giữ V6/V7 cũ riêng làm bản lưu dữ liệu hiệu chuẩn và tài liệu tay gắp. Không ghi đè project cũ.

## 1. Chạy trên Windows

- Cài Python 3.12 x64 (có Python Launcher `py`) và Node.js LTS nếu chưa có.
- Giải nén vào thư mục mới, không chép đè V6. Chạy `setup_once.bat` lần đầu. Script tạo `.venv`, cài Python packages (ONNX Runtime, OpenCV, Gradio, ur-rtde, YOLO), `npm ci`, chuẩn bị model và tạo cấu hình còn thiếu (không chạy test). Cần Internet để cài dependencies.
- Chạy `run_all.bat` (hoặc `start_all.bat` tương thích tên cũ). Dashboard: `http://localhost:3000`; Camera 1 + Workbench: `http://localhost:7860`. Nếu trình duyệt mở trước lúc service sẵn sàng, tải lại trang.
- Chọn một webcam trong giao diện Gradio; iVCam hoặc USB đều được nếu browser thấy camera. Không bật Camera 2. Không chạy V6 đồng thời (trùng port/camera). Chỉ dùng localhost, một người vận hành. Đóng hai cửa sổ terminal để dừng.
- IP robot lấy từ `config/ur3e_real.yaml` (mặc định `192.168.1.10` theo V6). Chỉ nút đọc pose mới kết nối RTDEReceive. Không khởi chạy robot client cũ.

## 2. Mục tiêu 1: thấy 90 giao điểm

1. Gắn camera cứng, nhìn thẳng xuống, thấy toàn bộ lưới 9 cột × 10 hàng; bàn cố định so với Base. Giá đỡ phải ở ngoài vùng chuyển động đã đánh giá. Chọn focus, zoom và kích thước ảnh cố định; không xoay/flip ảnh sau hiệu chuẩn.
2. Tắt checkbox gửi trạng thái game khi hiệu chuẩn. Nhìn ảnh Keypoints, kiểm tra bốn nhãn A0/A8/J0/J8 đúng theo quy ước bàn điện tử. Điểm phải là giao điểm đường kẻ ngoài cùng, không phải mép gỗ. Không chấp nhận xoay/đảo nhãn dù hình học nhìn hợp lý.
3. 90 chấm xanh là lưới chiếu từ 4 keypoint. Khi có đủ 8 frame hợp lệ và ổn định, xác nhận bố trí và nhấn **Khóa 4 góc**. Khóa mới xóa toàn bộ dữ liệu đo cũ. Ngưỡng mặc định score 0.35 (score SimCC, không phải xác suất đã hiệu chuẩn), drift 5 px, 8 frame; chỉ là giá trị thử nghiệm, chỉnh trong `config/camera1_fixed.yaml` sau đo thực.
4. Chọn E4 hoặc bất kỳ điểm nào và nhấn **Xem pixel và Base**. Khi chưa đo Base, trường Base là null. Có thể xuất CSV/JSON với trạng thái chưa đạt. Không lấy số trong CSV để chạy robot.

## 3. Mục tiêu 2: hiệu chuẩn Base (chỉ đọc)

- Xác nhận TCP, payload và điểm chuẩn vật lý của công cụ sau khi bỏ camera gắn tay nếu có; không mặc định TCP175 là tâm tiếp xúc. Không dùng bộ Hand-Eye D455f V6. Dùng datum đã đo/kiểm chứng, cùng hướng công cụ ở tất cả các điểm. Nếu datum lệch TCP thì các giá trị xuất ra là pose TCP khi datum trùng vị trí, KHÔNG phải tọa độ vật lý mặt bàn tại gốc TCP; không cộng offset suy đoán. Chưa có module xác minh offset điểm gắp.
- Chỉ người vận hành được huấn luyện thao tác Teach Pendant theo quy trình an toàn của phòng lab. Không cho chương trình tự di chuyển robot. Sau mỗi lần đưa datum đến đúng giao điểm, robot phải đứng yên, chọn giao điểm, xác nhận và bấm **Đọc pose UR3e (chỉ đọc)**. Chương trình đọc 5 mẫu RTDE, kiểm tra tốc độ/độ dao động rồi lưu median. Giữ camera thấy các góc; nếu tool che góc, chọn bố trí đo khác an toàn để quan sát. Không vô hiệu hóa kiểm tra drift để ép lưu.
- Đo theo thứ tự A0, A8, J0 (fit), rồi J8, E4, B7, I1 (held-out). Ghi lại điểm fit sẽ xóa các điểm held-out để tránh PASS cũ.
- Kiểm tra sai số `board_validation`: RMS XYZ ≤ 2 mm, max XYZ ≤ 3 mm, đủ 4 điểm độc lập. Đây là ngưỡng dự kiến cần xác nhận theo cơ khí gắp. PASS chỉ có ý nghĩa đối với datum, hướng và phép đo hiện tại, không bảo đảm khả năng gắp.
- Kiểm chứng ánh xạ ảnh độc lập: mở khu vực YOLO, chọn lần lượt E4/B7/I1, nhấn **Chụp ảnh không vẽ lưới để đo pixel**, click giao điểm đường kẻ thật trên ảnh không chú thích hoặc nhập u,v. Xác nhận pixel là giao điểm trên mặt bàn, bấm **Ghi pixel kiểm chứng mặt bàn**. Không click chấm dự đoán. `board_pixel_validation` yêu cầu đủ 3 điểm, max ≤ 3 mm. Chỉ khi cả hai bộ kiểm tra đạt và camera không drift thì JSON mới có `coordinate_validation_pass: true`. Đây không phải giấy phép chuyển động.
- Xuất CSV/JSON từ nút tương ứng. Dữ liệu `calibration_v7/board_session.json` lưu riêng, không tự sửa config robot V6. `calibration_v7/export/board_coordinates.json` gồm 90 điểm, pixel, 6-value TCP pose tham chiếu (m/rad), kết quả kiểm chứng; CSV dùng m/rad, px. `motion_authorized` luôn false. Nếu thay camera, vị trí, độ phân giải, crop/zoom, bàn, TCP hoặc datum: khóa lại và đo lại. Drift so với 4 góc chỉ bắt được biến đổi hình học nhìn thấy, không thay thế xác nhận bố trí.

## 4. Mục tiêu 3: YOLO trên cùng Camera 1

- Dùng lại `models/xiangqi_piece_yolo.pt` (chỉ là file model, không mở Camera 2). YOLO hoạt động nội bộ trên ảnh RGB từ webcam đang dùng ONNX. Không còn công cụ snapshot thủ công. Mô hình chưa được kiểm thử góc nhìn overhead.
- YOLO chỉ cung cấp tâm bbox (u,v); dùng ánh xạ XY mặt bàn đã đăng ký, không bù chiều cao hoặc đối chiếu ONNX. Tọa độ ước lượng không phải pose gắp đã xác minh. ONNX vẫn nhận diện thế cờ riêng. Không cấp xác minh vật lý cho game thật.

## 5. Hiệu chỉnh méo Camera 1

Mặc định chưa có intrinsics vì chưa có dữ liệu Camera 1 thật. Preview vẫn chạy ảnh gốc. Để đo chính xác, chụp ≥12 ảnh đa dạng của bàn hiệu chuẩn checkerboard có kích thước đo thật, cùng camera, focus, độ phân giải, không resize/crop; chuyển ảnh vào `calibration_images/`. Ví dụ minh họa cho mẫu có 9×6 **góc trong** và ô 20 mm (thay đúng thông số tấm thật):

```bat
.venv\Scripts\python.exe calibrate_intrinsics.py --images "calibration_images/*.png" --cols 9 --rows 6 --square-mm 20
```

Kiểm tra RMS và lỗi từng ảnh; phải kiểm chứng độc lập tại bàn cờ. Sau đó sửa `intrinsics_file: calibration_v7/camera1_intrinsics.json` trong `config/camera1_fixed.yaml` và khởi động lại. Cấu hình nội tại thay đổi tự xóa khóa cũ. Không tái dùng intrinsics D455f nếu khác camera/profile.

## 6. Chơi cờ / công việc tiếp theo

Bật checkbox gửi trạng thái game khi không hiệu chuẩn và camera thấy rõ bàn; server giữ logic đồng thuận và luật cờ cũ. Dashboard chơi mô phỏng, không điều khiển phần cứng. Chưa tích hợp tự động game move → physical task, chưa có driver SUSGRIP-2F đã xác minh, chưa có Z gắp, hướng ngón, offset contact, khay quân bị ăn, workspace/va chạm, hoặc state machine an toàn. Cần nghiệm thu các bước này trước khi cấp quyền robot chuyển động. Không mở khóa `enable_motion` dựa vào kết quả V7.

## 7. File chính

- `app.py`: một webcam, ONNX nhận diện + overlay, workbench và YOLO snapshot.
- `vision/fixed_camera.py`: homography, lưới, kiểm tra drift, Base geometry, top-plane, export.
- `vision/yolo_detector.py`: adapter thuần RGB sao chép từ V6.
- `calibrate_intrinsics.py`: hiệu chuẩn intrinsics offline.
- `config/camera1_fixed.yaml`: ngưỡng và cấu hình camera.
- `tests/test_v7_fixed_camera.py`: kiểm thử số học/guard bằng dữ liệu giả lập, không phải dữ liệu robot thật.
- `setup_once.bat`: cài đặt/cấu hình; `run_all.bat`: khởi động, không chạy kiểm thử.
- `robot_controller/`: giữ module đọc pose, hình học và adapter RTDE đã có làm nền tảng tích hợp sau này. Không khởi chạy robot client cũ trong V7.
- Bỏ Camera 2, depth, Hand-Eye, RealSense, model trùng, model ONNX cũ, ảnh/dữ liệu huấn luyện và ROS/Gazebo SUSGRIP. Driver tay gắp thật vẫn chưa triển khai.

## 8. Kết quả kiểm tra tại môi trường xây dựng

- Kiểm thử bản Lite: xem `TEST_RESULTS.txt`.
- Không có camera/UR3e thật; runtime ONNX, YOLO và RTDE không được cài trong môi trường tạo ZIP; chưa kiểm thử inference thật, browser streaming, Windows batch và phần cứng. Chạy setup trên PC đích, kiểm tra console. Không có dữ liệu tọa độ robot giả được ghi vào config.


## Component folders — structural candidate (06/12/2026)

Base: `main` / `e6b36beeb2ed7ceea7528c2917a6e2330223466b`. Last whole-ticket acceptance: T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`.
Scope: C01–C14, T11/T13 structural migration only; no new functional acceptance.
HF01: review the exact `vision/project_datum.py` resource path when moving to `board/project_datum.py`; both have the same depth. Keep the path, data, and reporting-only validation unchanged. Unknown `__file__` usage still blocks installation.
Canonical current source paths: [file move map](docs/tracking/component_folders/file_moves.csv). Earlier paths in historical sections remain historical.
UR3e/Gripper retain separate device state, existing physical task coordination, D10 guards, motion algorithms and configuration. Runtime does not import calibration tools. No hardware route, speed, Home, TCP, calibration, protocol or game permissions changed. Existing R01/T12 and hardware game blockers remain.
Start runtime via `run_all.bat`, or `python -m ui.workbench`; calibration separately via `start_calibration.bat` or `python -m tools.calibration.app`. Stop all device clients before updating or switching tools. Node server remains `npm start`. `robot_controller/.env.robot` remains an intentional data-path compatibility exception (not a Python package).
Offline candidate preflight: Python compile, static imports and Node syntax; not GUI/native library/hardware regression tests. No matching current Development Assets supplied. Excel STALE. No automatic commit/push or stable claim.

## T11.09 — Headless runtime and independent image observations (candidate, 07/12/2026)

- GitHub base `main` `2c24e571159aec3767c08f72df3527a01ce23443` (`t11.8`); last recorded fully accepted whole ticket V8.1-T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`. C04/C09/C11/C12/C13; T08/T11; R04; D09/D10. Operator confirms native acquisition, reports ONNX 90/90 with camera/board drift, no accepted snapshot, alternating monitor messages, and requests UI-independent acquisition/recognition/results and composition. No stable or physical acceptance claimed.
- `system/runtime.py` owns one Runtime instance, camera, ONNX/YOLO workers, game publication and bridge, device/status providers and shutdown. `python -m system.runtime` is headless; `--ui` starts the same core first and optionally attaches Gradio. UI import/build failure is logged and does not stop core. `ui/workbench.py` is built with the existing runtime object; no device objects created by importing UI, no UI-triggered inference, no second runtime. Existing manual callbacks and task coordination retained. `start_vision.bat` and `run_all.bat` support `--headless`; default retains Workbench. No test at startup; missing models are reported by their worker rather than preempting whole launcher.
- `vision/runtime.py`: OnnxRecognizer takes RGB, validates current 4-corner quadrilateral, uses existing detector and classifier, returns live corners, labels and 10x9 board. It has no game or Gradio import and owns model serialization; live inference does not acquire the shared calibration lock. VisionRuntime reads the latest FrameSnapshot; optional registration branch tries the existing vision lock without waiting, checks idle task epoch and current camera generation, retains existing fixed-corner verification and saved-corner classifier for registered evidence only. The raw result stays independent when saved geometry is missing, drifted or busy. BoardObservation includes image, rectified image, board, live/saved corners, per-corner pixel drift, capture time, generation, optional registered board and report. The old HTML and overlay presentation are moved to `ui/vision_view.py`; GUI reads data only. YOLO independent periodic worker and manual mapping checks remain; `LatestWorker.latest()` returns cached data. Neither raw nor YOLO data is motion approval.
- `camera/fixed_camera.py`: optional load_saved=False permits runtime-only empty RAM geometry if persisted lock cannot be decoded; default remains unchanged for calibration tools. Invalid/mismatched intrinsics are explicitly reported, raw RGB recognition only, no valid registered lock in RAM; no file rewritten or new calibration accepted. Valid camera configuration/profile still required. `max_corner_drift_px` unchanged. `tools/calibration/app.py` now uses same native D435i settings, raw store and worker; tool remains standalone with no concurrent runtime. `tools/calibration/camera.py` checks live frame source/generation/freshness before using native observations. Existing freeze confirmation and binding invalidation remain. No automatic re-lock/re-bind, no automatic physical changes. Operator must verify real A0 labels and alignment before changing calibration.
- `game_bridge/vision_publisher.py`: BoardPublication consumes cached ONNX results, not called by UI and never calls the detector. Separate latest transport slots for VISION_OBSERVATION (unverified diagnostic) and BOARD_SNAPSHOT. Raw observation may be sent even with invalid registration or active task; server validates role, shape, age and forwards it only to dashboard, without game mutation. Independently stabilized live board can use existing unverified BOARD_SNAPSHOT in simulation; hardware mode still rejects hardwareVerified=false. Only fresh, idle, registered fixed-perspective complete consensus can use the pre-existing hardwareVerified=true snapshot field; do not treat it as robot motion authorization. Capture generation, freshness and task epoch checked again before send. No changes to `server/game_manager.js`, game rules, ARM, controller, gripper motion, physical executor, calibration measurements, 50 px drift limit or physical authority. R01/T12 remain open. WebSocket publisher explicitly starts and stops; role acknowledged before sends. SupervisedGameBridge gains close/start lifecycle only; existing ROBOT_READY and SYSTEM_TELEMETRY semantics retained.
- `public/js/dashboard.js`: separate ONNX and Game/snapshot cards; each rendered once per update, no raw observation treated as accepted game board; drift displayed; event handler does not log each diagnostic packet. ONNX raw board stays available even if hardware snapshot is refused. If stable live orientation is wrong, simulation observations may be wrong; validate corner labels before use. Physical game executor remains unavailable; no automatic motion permission.
- Runtime is still one Python process with multiple threads (not process/native-crash or CPU isolation). Optional registration may invoke a second classifier on valid saved corners; manual use of same ONNX/YOLO model is serialized. No throughput or physical regression claim. Calibration tool still uses Gradio as explicit user tool; it uses native acquisition independent of browser Record and must never run concurrently with runtime.
- Validation here: 18/18 focused isolated tests passed with synthetic RGB and mock detector, source-shaped calibration/task/consensus fixtures, actual new templates, exact SHA-matched T11.08 raw store and worker. Tested independent live recognition when missing/drifted/busy calibration, invalid current geometry, generation disconnect, registered vs unverified publication, task epoch, diagnostic server isolation, native calibration source guard, and composition boundary. Python templates and updater compiled. GitHub exact source anchors reviewed via connector; terminal clone failed DNS. No full checkout or full transformed application executed here, no real ONNX/YOLO inference, SDK, browser, Windows or robot/serial regression. Local updater pins HEAD and all relevant blobs, refuses dirty tracked files outside staging, checks exact anchors, Python syntax, Node syntax, UI closure names and static local core import boundary before writes; backup/rollback. Full matching Development Assets absent from Project; please attach them for full regression (separate supplement is not a replacement). Excel tracker STALE. No auto commit/push; no stable claim. Historical docs/staging preserved. 


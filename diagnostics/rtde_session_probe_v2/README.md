# RTDE Session Probe v2 (chẩn đoán độc lập)

Nguồn GitHub main: 137221f9880ee66a369f0843935d60b4cdbcc804. Tương thích thêm 790ddd358ec218adc516871057ea3f76f12f357b (diff chỉ thêm bộ test/log và launcher, không thay đổi code vận hành). Mốc nghiệm thu dự án gần nhất: V8.1-T02, 27206b46c60dab9e6e8c384290ec768c32951b1a. Năm test cũ đã PASS trên robot thật theo log người vận hành ở 790ddd35; bốn test mới chưa chạy thật.

## Vận hành
Tắt runtime, camera client, game server và mọi client robot khác. Giữ workcell trống, robot đứng yên, không có chương trình chạy, giám sát bằng pendant. Không thay đổi điều kiện an toàn để chạy test. Mỗi test một tiến trình, không có moveJ/moveL, không gắp/thả. Test 2–9 mở/dừng RTDE Control script thật; không phải mọi test đều thuần đọc. Test 9 mở phiên SUSGRIP thật theo config auto_connect, chỉ connect/inspect/disconnect, không ghi thanh ghi điều khiển. Không dùng test để cấp quyền chuyển động. Nếu phát sinh lỗi, không tự chạy lại hoặc Home robot bằng module này. Chỉ tiếp tục khi phiên cũ đã đóng và robot được xác nhận đứng yên.

Chạy `diagnostics\rtde_session_probe_v2\run.bat`, chọn số, nhập READY. Test 1–5 giữ nguyên các lời gọi và dữ liệu tuyến của bản cũ, chỉ mở rộng kiểm tra SHA và CLI. Các test mới dùng chung module gốc, không sao chép thuật toán production.

| Test | Thiết kế |
| --- | --- |
| 1 | Receive độc lập |
| 2 | Receive + Control |
| 3 | Receive + Control + hai polling |
| 4 | `_validate_native` trên route lỗi đã ghi |
| 5 | Test 4 + polling |
| 6 | Runtime.__init__ (không start), source XY lấy từ pick pose trong log J1→CAPTURE_DROP; đọc registration/seed/drop thật; nhận snapshot RTDE thật; `_plan` thật + `_validate_native` thật; có polling; không camera |
| 7 | Driver persistent, polling, chờ 60s rồi 3 phiên Control tuần tự, mỗi phiên giữ 3s mặc định, giải phóng lease giữa các phiên; không lập tuyến, không camera |
| 8 | Test 6 + RealSense, LatestWorker ONNX/YOLO thật; chờ fresh frame, ONNX lock_ok, YOLO recognized; dùng source XY ghi lại để cô lập tải thị giác |
| 9 | Runtime.__init__ thật, SystemStatus.start thật, camera/workers, SUSGRIP startup đọc-only, LiveTelemetry, worker thread + PhysicalTaskLock + cycle._admit; `_scene` camera mới, `_grip_read`, `_plan`, `_validate_native`; dừng ở đây, không execute/FrozenTask/game command |

Test 9 là tái hiện **phần preflight** của runtime, không phải chạy runtime đầy đủ: cố ý không gọi Runtime.start(), không khởi động GameBridge, WebSocket publisher, BoardPublication, server hoặc Gradio để tránh đường nhận lệnh vật lý. Không giả lập expected_board/expected_after, không kiểm thử xác minh bàn theo lệnh game, không kiểm thử các bước sau native. Camera/ONNX/YOLO phải có dữ liệu thật; nếu calibration/SDK/config lỗi, đây là blocker riêng, không kết luận RTDE. Các test 6/8 không coi XY log là quan sát hiện tại hoặc bằng chứng an toàn. Tests 6/8/9 tính tuyến mới, có thể khác tuyến log, không di chuyển. Test 9 mặc định kiểm tra cặp J1/C1 (capture partner từ log lỗi), đích ngoài bàn CAPTURE_DROP; có thể chỉ định partner khác nếu dùng log khác. Không bắt buộc bàn phải giống lần lỗi, nhưng source cần quan sát hợp lệ. Không tự thay cấu hình hoặc calibration.

## CLI (tùy chọn)
```bat
run.bat planner
run.bat lifetime --warmup 120 --rounds 5 --hold 3
run.bat vision --vision-timeout 120
run.bat runtime-preflight --capture-partner C1 --vision-timeout 120
run.bat native --route "D:\path\failed_cycle.json"
```
Default: --warmup 60 (5..600s), --rounds 3 (1..10), --hold 3 (0..30s), --vision-timeout 90 (10..300s). `--route` chỉ nhận JSON chứa route offline chưa xác minh, không sử dụng để gửi lệnh. Test 7 không dùng route. --hold chỉ thời gian giữ Control trong test 6–9 (test 7 cũng là nghỉ giữa phiên), không thay thế `_plan`.

## Đọc log
- Test 6: `PLAN_EXIT receive_connected`, `immediately_after_planning`, `CONTROL_ENTER_RETURN`, `FixedPickPlaceCycle._validate_native`; phân biệt mất Receive trước/sau planner và sau mở Control. `CPU_TIME` là CPU toàn process trong khoảng đo, không phải CPU riêng planner.
- Test 7: `RECEIVER_LIFECYCLE opens=1 closes=1` kỳ vọng. Driver được phép thay receiver khi rảnh theo thiết kế; nếu xảy ra, module ghi nhận và đánh FAIL, không cưỡng bức reconnect.
- Test 8: `vision_ready`, `vision.health`; nếu ảnh/mô hình không sẵn sàng, xem blocker, không kết luận RTDE.
- Test 9: `FixedPickPlaceCycle._scene/live`, `_grip_read`, `probe-task-worker`, `STOP_POINT=after_native_validation_no_execute_no_motion_no_gripper_write`.
- Test 6–9 kiểm tra cả kết quả trả về của monitor, `FIRST_MONITOR_FAULT`, trạng thái Receive ở checkpoint, lifecycle; busy=True/ready=False trong phiên Control không tính lỗi kết nối. Các test cũ giữ monitor gốc, đọc thêm kết quả provider nếu PASS. `physical_clearance_validated=True` là giá trị production, không phải bằng chứng độc lập tránh va chạm.
- `*.log` và `*.candidate.json` ở thư mục logs. Gửi cả console nếu C++ SDK in trực tiếp ngoài Python logging. Không đưa candidate này vào bất kỳ executor nào. PASS chỉ xác nhận thử nghiệm tương ứng. Không phải nghiệm thu robot hay nguyên nhân gốc đã được xác định.

Không sửa file vận hành; không push/commit/reset. Không thay tần số, không thay TCP/Home, không bỏ guard. Log bổ sung có thể làm thay đổi timing, monitor mới có thể phát hiện lỗi mà main trước đây không thấy. Windows/SDK/camera/SUSGRIP/UR3e chưa kiểm thử cho v2.

# RTDE session probe (chẩn đoán độc lập)

Base: main `790ddd358ec218adc516871057ea3f76f12f357b` (one commit after PR #9). Last whole-ticket accepted: V8.1-T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`. Candidate diagnostics only, not a stable release.

## Chạy
- Tắt runtime, server/vision và mọi client khác kết nối UR3e. Giữ vùng làm việc trống, giám sát bằng pendant, robot đứng yên; không thay đổi cấu hình an toàn để vượt lỗi.
- Chạy `diagnostics\rtde_session_probe\run.bat`, chọn 1–5 và nhập READY khi đáp ứng điều kiện. Mỗi lần chỉ chạy một chế độ. Không tự động thử lại, không có lệnh di chuyển hay gắp nhả. Chế độ 2–5 mở script RTDE Control thật và đóng bằng stopScript/disconnect đúng driver dự án; không phải chẩn đoán thuần đọc. Chế độ 1 chỉ đọc.
- Chế độ 1: driver.connection_status -> driver.receive -> state -> đợi -> state. Dùng persistent ReceivePool thực.
- Chế độ 2: thêm driver.control -> require_owned_stationary -> check_tcp -> state -> giám sát đứng yên -> đóng Control -> state.
- Chế độ 3: giống 2, thêm driver.connection_status mỗi 3 giây và LiveTelemetry.read mỗi 0.5 giây trong hai thread, dùng chung driver. Chỉ tái hiện hai nguồn polling RTDE, không khởi động toàn bộ SystemStatus, GUI hoặc camera.
- Chế độ 4: giống 2, nhưng gọi nguyên bản FixedPickPlaceCycle._validate_native(plan, rr, ctl) trên route J1 → CAPTURE_DROP lấy từ log thực cf138fe8dea64d82bda09a82f02b3ce1. Không gọi execute. Phải ở Home đúng với route; nếu pose/nhánh IK đã đổi, native validation có thể từ chối hợp lệ.
- Chế độ 5: giống 4, thêm hai polling như 3.
- `run.bat native --route "C:\path\cycle.json" --hold 3` dùng log lỗi khác có route ứng viên offline chưa xác minh. Không dùng route này để chạy robot.
- Thư mục logs chứa log UTC, thread, thời gian từng checkpoint, trạng thái và traceback Python. Nếu thư viện C++ in trực tiếp ra console, lưu thêm nội dung console vì Python logging không nhất thiết bắt được stdout/stderr native.

## Đọc kết quả
1 FAIL trước Control: kiểm tra Receive, trạng thái, mạng/cấu hình trước khi kết luận Control. 1 PASS nhưng 2 FAIL ngay tại CONTROL_ENTER_RETURN hoặc require_owned_stationary: tập trung vào sự cùng tồn tại của hai phiên. 2 PASS nhưng 3 FAIL: nghi tương tác polling, chưa chứng minh nguyên nhân. 2 PASS nhưng 4 FAIL trong _validate_native: đọc traceback để phân biệt native IK/limit/pose mismatch và mất kết nối. 4 PASS nhưng 5 FAIL: nghi tải kết hợp polling + native queries. FAIL khi đóng Control: xem riêng lifecycle cleanup. PASS chỉ là kết quả một lần thử; monitor có thể báo lỗi độc lập mà main vẫn PASS, đọc các dòng monitor. Không chứng minh tuyến an toàn hoặc robot đã được nghiệm thu.

## Phạm vi khác biệt với production
Không chạy camera/ONNX/YOLO, game bridge, SUSGRIP, FrozenTask, motion executor. Giữ nguyên driver, ReceivePool, native validator, trạng thái và polling provider. Khoảng đợi 3 giây chỉ thay cho thời gian lập tuyến; không tái tính Offline Planner. Route thật đã ghi được dùng làm dữ liệu truy vấn, không thay thế feedback thật. Không đổi tần số mặc định, không reconnect cưỡng bức, không monkeypatch source. Log bổ sung có thể làm thay đổi thời gian. Không khẳng định lỗi xảy ra do race/SDK/mạng trước khi có kết quả.

Không cập nhật production hoặc thiết lập an toàn. Không tạo commit/push. Chỉ dùng ở HEAD đã pin; runtime ghi danh sách config sửa tại máy nếu có và từ chối code tracked khác. Kết quả Windows/UR3e thực tế chưa có.

## Rebase 790ddd35
GitHub main changed only the return field `physical_clearance_validated` from False to True in `pick_place/route_validation.py`. This flag is not independent physical clearance evidence. The probe logs the raw result but never treats it as authorization. No motion, validation implementation, calibration or RTDE lifecycle changes.

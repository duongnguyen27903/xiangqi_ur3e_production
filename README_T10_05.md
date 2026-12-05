# T10.05 — refactor một phần kiểm tra tuyến nội bộ

Nền: main b070107c0268b286a0adc612e2142ffe61b32dbc (T10.04).
Mốc nghiệm thu toàn ticket: T02 27206b46c60dab9e6e8c384290ec768c32951b1a.

**Không phải bản mở thực thi gắp–đặt thật.** Tách kiểm tra dữ liệu tuyến khỏi reviewer; vẫn giữ các kiểm tra vật lý và trạng thái chặn hiện hành vì chưa có bằng chứng tương đương cho va chạm, môi trường, giữ và đặt quân. Không đổi cấu hình, dữ liệu hiệu chuẩn, TCP, Home, tốc độ, driver, startup, game hay auto-connect SUSGRIP.

## Sử dụng
1. Dừng ứng dụng và lưu lại thay đổi local. Giải nén vào thư mục gốc checkout đúng commit trên (thư mục có app.py); chỉ thay staging update.bat và _update/apply.py của gói cũ, không xóa dữ liệu cũ.
2. Mở cmd ở thư mục gốc; chạy `update.bat --check` để kiểm tra HEAD, SHA Git blob, anchor và compile. Không ghi file dự án ở chế độ này.
3. Chạy `update.bat` để áp dụng nếu preflight đạt. Sao lưu nguyên bytes tại `_update/backup_T10_05/`.
4. Nếu cần hoàn tác, dừng app rồi chạy `update.bat --rollback`. Từ chối nếu file đã bị chỉnh sửa sau cập nhật.

Không commit staging `_update/` hoặc `update.bat` mới vào mã Production. Không tự push. Tài liệu tracking ghi trạng thái partial candidate và Excel STALE.

## Thay đổi
- `robot_controller/safety_service.py`: `candidate_legs()` và `native_sequence()` kiểm tra tuyến trực tiếp. `prepare_route()` tái sử dụng trước khi gọi reviewer; kiểm tra callback và so sánh tuyến review vẫn giữ.
- `robot_controller/hardware_cycle.py`: `prepare()` tái sử dụng kiểm tra mới, báo `native_contract_validated: true`, `physical_review_validated: false`; `admission_report()` báo riêng các chứng cứ vật lý thiếu. `run()` vẫn chặn, không gửi lệnh phần cứng.
- Đồng bộ AGENTS, ROADMAP, PROJECT_STATE, ARCHITECTURE, SYSTEM_DESCRIPTION, CHANGELOG, decisions, D10, development_assets và history T10_05.

## Kiểm thử và giới hạn
24/24 kiểm thử offline đạt (19 contract + 5 updater); riêng SafetyService và RoutePlan khớp Git blob trước sửa. Ba anchor hardware_cycle đối chiếu trực tiếp, đều duy nhất. Compile full hardware_cycle và kiểm tra tất cả file pin tại máy người dùng khi apply. Không clone được từ terminal do DNS, đã đọc GitHub qua connector. Chưa chạy Windows, app/game tích hợp, full regression hoặc robot. ZIP Development Assets hiện có chỉ đến T03.02, vì vậy supplement riêng không thay thế toàn bộ bộ dev hiện hành. Không nghiệm thu vật lý, không đóng R01/T12.

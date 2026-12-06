# T10.17 — Thu hẹp cơ chế nhận tác vụ chung (BẢN SỬA MỘT PHẦN)

Nền: `main` / `6805c5bf49e5db193d1112707d2df1634b26d034` (T10.16).
Mốc nghiệm thu toàn ticket gần nhất: T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`.

## Delta
- `app.py`: xóa `command_scope`, `reject_busy_command`, bỏ wrapper lồng nhau; tám entry thực hiện tuyến/truy vấn controller vẫn dùng kiểm tra tương thích tuyến hiện có. Lệnh mô phỏng, dừng tự kết nối khi chưa có phiên, đọc/kết nối không cần khóa tác vụ vật lý. Ghi chú khảo sát dùng khóa dữ liệu hiện có. Nút di chuyển tay gắp trả kết quả và cập nhật hiển thị tuyến trong cùng callback, không reset dữ liệu tuyến lần thứ hai.
- `robot_controller/gripper_session.py`: đối chiếu cấu hình phiên dự kiến dưới khóa nội bộ hiện có, trước thao tác; tránh phiên mô phỏng bị đổi thành phiên thật giữa khi nhận lệnh.
- `AGENTS.md`, `ROADMAP.md`, `PROJECT_STATE.md`, `ARCHITECTURE.md`, `SYSTEM_DESCRIPTION.md`, `CHANGELOG.md`, `docs/tracking/{decisions,D10_motion_gate_policy,development_assets}.md` và báo cáo lịch sử: ghi giả định một nguồn điều phối, trạng thái, giới hạn.

## Không đạt yêu cầu cuối
**PhysicalTaskLock vẫn được giữ cho tuyến vật lý, hiệu chuẩn và epoch ảnh.** Mở/đóng SUSGRIP thật khi UR3e đang thực hiện tuyến vẫn có thể bị từ chối; `ROUTE_CONFLICT` phân biệt lỗi đó với BUSY của thiết bị, không phải đã xóa ràng buộc vật lý. Không có quyền chuyển động mới; chưa xác minh tổ hợp chuyển động đồng thời. Không nên cập nhật chỉ với kỳ vọng xử lý được tình huống hardware trong ảnh. Không sửa tốc độ, Home, TCP, hiệu chuẩn, firmware, route, game run stub hay cơ chế xác minh phản hồi. Không thêm module quản lý hoặc khóa chung mới.

## Áp dụng tùy chọn
Dừng ứng dụng và thiết bị theo quy trình hiện có. Giải nén vào gốc repo đã checkout đúng commit nền. Chạy `update.bat --check` trước; nếu báo lỗi thì dừng. `update.bat` áp dụng và tạo `_update/backup_T10_17`; `update.bat --rollback` hoàn tác nếu file sau cập nhật chưa thay đổi. Không tự commit/push. Staging `_update/` là tạm; không đưa bộ test vào runtime.

## Bằng chứng
25/25 kiểm thử tập trung offline đạt: kiểm tra gripper full blob (đối chiếu GitHub HEAD), callback mới, cấu hình phiên thay đổi, giữ preflight hardware, lỗi xác nhận, admission và fixture tổng hợp cho biến đổi app. Không chạy toàn bộ app hoặc Gradio. Các anchor app đối chiếu GitHub; toàn bộ file sau sửa được compile và audit trên repo local bằng `--check`. Không có bộ Development Assets đầy đủ đúng HEAD; chỉ có supplement riêng. Không nghiệm thu Windows/robot thật. Excel STALE. Candidate một phần, không stable.

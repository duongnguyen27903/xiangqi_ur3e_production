# T10.10 — Trạng thái bận riêng, không xếp hàng lệnh (candidate)

Nền GitHub main: `d81e1126b73fd93c2bc9f0457ec727a945ea6526` (T10.09).
Mốc nghiệm thu toàn ticket: T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`.

## Cập nhật
Dừng ứng dụng và xác minh workcell đang ở trạng thái an toàn trước khi cập nhật. Giải nén vào thư mục gốc dự án, giữ cấu trúc `update.bat` và `_update/apply.py`. Chạy `update.bat --check` rồi `update.bat`. Không áp dụng nếu kiểm tra HEAD/blob thất bại. Không ghi đè dữ liệu hiệu chuẩn hay file cấu hình. `update.bat --rollback` hoàn tác nếu các file vẫn đúng hash sau cập nhật; backup tại `_update/backup_T10_10`. Không tự commit/push.

## Phạm vi
- `resource_manager.py`: đọc snapshot trạng thái tay gắp bằng khóa trạng thái ngắn; `try_work` từ chối ngay khi không lấy được khóa.
- `ur3e_driver.py`, `gripper_session.py`: trạng thái `busy` riêng cho thao tác RTDE Control và connect/move/disconnect SUSGRIP; không khóa theo chủ sở hữu; không giữ yêu cầu bị từ chối. Khóa điều phối workcell vẫn bảo vệ các thao tác vật lý; nó không được coi là busy của cả hai thiết bị.
- `hardware_cycle.py`, `supervised_game.py`: từ chối yêu cầu bận ngay tại điểm vào, không tự chạy muộn. Game vẫn lưu task giao thức để xác nhận cục bộ và kiểm tra freshness/revision; không có hàng đợi lệnh thiết bị mới.
- `app.py`: bỏ Gradio queue cho 14 đăng ký callback điều khiển/lập tuyến liên quan, bảo vệ callback trước khi làm thay đổi dữ liệu, giữ default same-event trigger policy; nhánh BUSY không được đi tiếp vào callback reset đầu tiên. Các callback đọc/hiệu chuẩn khác ngoài phạm vi không được thay toàn bộ.

## Giới hạn quan trọng
Chưa loại bỏ liên động B02 khi SUSGRIP thật đang kết nối, chưa cho phép hai chuyển động vật lý đồng thời và chưa tách hoàn toàn khóa workcell. Không cấp quyền chạy chỉ vì `busy=False`. Giữ xác minh tuyến, stationarity, phản hồi, cancellation và stop/fault. Chu trình T10.07 cần hồ sơ tuyến đã xác minh; Game `run()` vẫn bị chặn. Không thay thông số vật lý, không chạy robot. Đây không phải bản hoàn thành yêu cầu độc lập chuyển động. Chưa nghiệm thu Windows, UI, toàn runtime hoặc thiết bị thật.

## Kiểm thử
42/42 offline, gồm 32 regression, 8 case mới và 2 case wrapper callback. Bốn module full được khớp blob GitHub chính xác; app và hardware_cycle kiểm tra anchor, full compile khi apply. Không có full Development Assets đồng bộ; supplement chỉ chứa kiểm thử tập trung. Excel STALE. Không thêm kiểm thử vào production/setup.

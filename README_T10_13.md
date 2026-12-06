# T10.13 — Tách khóa hai driver (candidate)
Nền GitHub main: 4d4ddba834966a2de0e95f15930dd5a18a922acc (T10.12).
Bản đã nghiệm thu toàn ticket gần nhất: T02 27206b46c60dab9e6e8c384290ec768c32951b1a.

Dừng ứng dụng. Giải nén ZIP vào gốc repository. Chạy `update.bat --check`, sau đó `update.bat`. Khi cần hoàn tác, `update.bat --rollback` (không ghi đè thay đổi sau cập nhật). Không commit `_update/` và không xóa backup trước khi nghiệm thu. Các file staging cũ chưa được dọn.

Thay đổi: UR3eDriver và GripperSession bỏ tham số task_lock, không giữ khóa chung. UR3e chỉ có control lock; SUSGRIP giữ operation lock, serial lock, bản ghi phản hồi và kiểm tra stationary. PhysicalTaskLock chuyển về hardware_cycle.py, không còn trong ResourceManager. App, HardwareCycle, Game Bridge vẫn điều phối tác vụ vật lý tuần tự. Không phát thêm lệnh hoặc cho phép điều khiển vật lý đồng thời qua đường gọi thô. Camera epoch, tuyến đã xác minh, dừng/lỗi, kiểm tra phản hồi giữ nguyên. Không sửa thông số, UI, hiệu chuẩn, game run stub.

47/47 kiểm thử tập trung offline đạt trên các blob hiện tại, không gọi phần cứng. Hai file app.py/hardware_cycle.py kiểm tra anchor trực tiếp GitHub; biên dịch toàn file và audit caller tại --check. Chưa kiểm thử full runtime/Windows/robot thật. Không có bộ Development Assets đầy đủ tương ứng HEAD; cần bổ sung bộ đầy đủ nếu muốn chạy hồi quy toàn dự án. Excel STALE. Không commit/push, chưa ổn định.

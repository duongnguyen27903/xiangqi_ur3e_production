# T10.19 — Viết lại chu trình tab 08 (bản ứng viên, chưa chạy thật)

Commit nền: bd179c33bc7ec015b736dd3d1d740b3fc99362e4 (T10.18).

Chỉ thay `app.py` và `robot_controller/fixed_pick_place_cycle.py` cùng tài liệu tracking. Chu trình mới không dùng PickPlace, HardwareCycle, cycle_preflight, SafetyService, grasp_verification, taught.json, reviewed_routes hoặc kết quả bấm nút kiểm tra trước. Sử dụng bộ lập tuyến native và các driver hiện có; Z Base gắp/thả 5,75 mm. Tab 08 cho nhập độ mở/đóng và độ mở giữ/thả đã đo thật, không sử dụng mặc định thử nghiệm làm dữ liệu nghiệm thu. Lập tuyến không phát lệnh chuyển động. Không thay cấu hình, TCP, Home, tốc độ, lực hoặc dữ liệu hiệu chuẩn.

**Giới hạn quan trọng:** chưa có đánh giá vật lý độc lập cho tuyến mang quân, nên `physical_assessor` chưa được kết nối tại composition trong app. Nút chạy thật báo thiếu đánh giá và dừng trước khi phát lệnh; không giả lập nghiệm thu, không yêu cầu hồ sơ tuyến cũ. Interface mới nhận dữ liệu tuyến/scene/device hiện tại và cần đánh giá thực từ người tích hợp có trách nhiệm, không phải một hàm mặc định trả về True. Không dùng các adapter giả lập của bộ test trên phần cứng. Khóa tác vụ ở app vẫn giữ khi các callback cũ cùng tồn tại; không thuộc module chu trình mới. Nếu chỉ cần chạy robot ngay thì không nên cài bản ứng viên với kỳ vọng đó.

## Áp dụng

Dừng ứng dụng. Giải nén vào root repo đang ở commit nền, không ghi đè sửa đổi người dùng; `_update/` là staging. Chạy `update.bat --check` trước, rồi `update.bat` nếu preflight đạt. Bản vá đối chiếu blob của từng file phụ thuộc, biên dịch mã thay đổi, sao lưu tại `_update/backup_T10_19`. Dùng `update.bat --rollback` nếu cần hoàn tác (chỉ khi file chưa đổi sau cập nhật). Không tự commit/push. Không chạy test khi setup hoặc startup.

16/16 kiểm thử tập trung offline đã đạt với các adapter giả lập; không phải kiểm thử toàn bộ native planner, Gradio hay robot thật. Bộ Development Assets đầy đủ tương ứng HEAD chưa có; supplement được phát hành riêng.

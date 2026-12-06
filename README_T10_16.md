# T10.16 — Phân tách trách nhiệm thiết bị và tác vụ (ứng viên một phần)

**Không phải bản sửa cho phép mở/đóng SUSGRIP trong khi một tuyến UR3e khác đang chạy.** Vẫn giữ điều phối tác vụ vật lý hiện có; không xóa các bảo vệ tuyến chưa được xác minh. Thông báo WORKCELL_BUSY vẫn có thể xuất hiện trong tình huống này. Không đánh dấu độc lập vận hành hoàn toàn.

Commit nền bắt buộc: `55b0a7f91364d7e6fa0d5bdbc9c09d1a1aed2b1d` (T10.15, main). Mốc đã nghiệm thu trước đó: T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`.

## Thay đổi
- `robot_controller/gripper_session.py`: không lưu callback UR3e trong phiên; kiểm tra tác vụ được cung cấp rõ tại mỗi move/disconnect thật, khóa cục bộ không đổi; đọc phản hồi có chế độ đồng bộ I/O cục bộ khi chu trình cần.
- `robot_controller/ur3e_driver.py`: kiểm tra STOPPED/đứng yên thuộc UR3eDriver, giữ nguyên điều kiện đọc trạng thái.
- `app.py`, `robot_controller/hardware_cycle.py`, `robot_controller/pick_place.py`, `robot_controller/live_grasp_evidence.py`: cập nhật caller. HardwareCycle không chiếm khóa serial xuyên suốt chu trình, chỉ gọi API đọc/ghi của thiết bị.
- AGENTS và các tài liệu tracking: ghi nguyên tắc độc lập vận hành, trạng thái ứng viên chưa hoàn tất, các giới hạn.

## Cài đặt
Dừng hoàn toàn ứng dụng và bảo đảm thiết bị ở trạng thái an toàn. Giữ nguyên config, dữ liệu hiệu chuẩn và hồ sơ người dùng. Giải nén vào thư mục gốc repository hiện tại. Chạy từ CMD:

```
update.bat --check
update.bat
```

Preflight yêu cầu đúng HEAD và blob của các file nguồn/tài liệu liên quan, kiểm tra anchor, biên dịch file sửa và rà tham chiếu runtime. Nếu sai nền hoặc có lỗi, dừng; không ép áp dụng. Không dùng gói này trên mốc khác. Hoàn tác khi cần: `update.bat --rollback` (kiểm tra không ghi đè thay đổi mới, lưu backup tại `_update/backup_T10_16`). Updater không chạy kiểm thử phần cứng, không commit/push.

## Kiểm thử và giới hạn
30/30 kiểm thử offline tập trung đạt trên hai module thiết bị đã đối chiếu chính xác blob hiện tại và adapter giả. Bốn file còn lại kiểm tra anchor trên GitHub; compile đầy đủ khi chạy --check tại local. Không kiểm thử toàn app/Gradio, Windows hay thiết bị thật. Thiếu bộ Development Assets đầy đủ khớp HEAD; chỉ cung cấp supplement riêng. Không cập nhật Excel, đánh dấu STALE. Không thay đổi route review, Home, TCP, tốc độ hoặc calibration. Không xóa overlay cũ trong staging. Độc lập vận hành thực tế chưa hoàn tất.

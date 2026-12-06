# T10.09 · API thiết bị không phụ thuộc nguồn gọi (bản ứng viên một phần)

**Base** `149f45c6df13473b2467efda2c6ec43fb976d24a` (main/T10.08). Không dùng bản ZIP mã nguồn cũ. Mốc nghiệm thu cả ticket: T02. Không ghi đè config/hiệu chuẩn. Không tự commit/push.

## Nội dung

- `ResourceManager`: bỏ quản lý GameState và token chủ sở hữu game/tay gắp. Giữ RLock chung, đăng ký một driver SUSGRIP, config/trạng thái phản hồi lệnh, uncertain.
- `SupervisedGameBridge`: giữ ARM, active, pending và cancel tại tầng giao thức game; không chuyển token quyền xuống thiết bị.
- `GripperSession.move`: API không nhận game_owner, chỉ nhận lệnh và callback hủy tổng quát. Trả lỗi BUSY nếu luồng khác đang giữ work_lock; bảo toàn kiểm tra và phản hồi phần cứng. Không tự chạy lại. Kết nối ban đầu vẫn chỉ đọc.
- `UR3eDriver.control`: dùng work_lock chung với ứng dụng; trả lỗi BUSY nếu khóa thuộc luồng khác, vẫn kiểm Remote Control/STOPPED và đóng RTDE như trước. RTDE Receive vẫn đọc độc lập.
- `SafetyService` và `PickPlaceService`: loại đối số quyền game, giữ điều kiện xác nhận, hủy, tuyến đã review và các guard vật lý. `app.py`: truyền cùng work_lock cho driver.

## Giới hạn quan trọng

B02 (`blocks_arm`) vẫn giữ cho các thao tác tay không độc lập và lập tuyến, vì chưa có căn cứ vật lý để cho phép mọi tuyến trong trạng thái gripper đang kết nối/giữ quân. Không xóa điều kiện an toàn đó. T10.07 vẫn yêu cầu hồ sơ tuyến đã nghiệm thu; game run vẫn trả blocked. Đây không phải bản mở gắp–đặt tùy ý. Shared work_lock vẫn bảo đảm một tác vụ I/O tại một thời điểm; các callback UI ngoài vẫn có thể chờ khóa thay vì trả BUSY tức thì. Không đổi tốc độ, TCP, Home, cấu hình hoặc dữ liệu hiệu chuẩn. Không thêm UI/module mới.

## Cập nhật

1. Dừng toàn bộ ứng dụng và thực hiện các bước dừng thiết bị theo quy trình hiện tại. Không cập nhật khi robot đang chuyển động.
2. Giải nén nội dung gói vào thư mục gốc repository đúng commit base.
3. `update.bat --check` (kiểm HEAD, blob, compile toàn bộ file Python thay đổi, không ghi file dự án).
4. Nếu đạt, `update.bat` (sao lưu rồi áp dụng).
5. Nếu cần hoàn tác và chưa sửa các file sau cập nhật, `update.bat --rollback`.

Nếu sai HEAD/blob, dừng, không reset hay ghi đè. Bộ test riêng không thuộc runtime.

## Kiểm thử

32/32 kiểm thử offline: 14 gripper, 5 RTDE Control, 9 game bridge, 4 updater. Mock thiết bị, mạng và callback. Bốn module đầy đủ khớp blob GitHub được kiểm thử; các chỉnh sửa còn lại đối chiếu anchor và được compile khi áp dụng. Chưa có bộ Development Assets đầy đủ tương ứng, chưa kiểm thử Windows, UI thực, toàn runtime hay phần cứng. R01/T12/B02 còn mở, Excel STALE. Không đánh dấu ổn định.

# T10.11 | Bỏ khóa theo kết nối SUSGRIP

Nền duy nhất: GitHub `main`, HEAD `aacd8361ed150d21ceb1e6a497f7419594d32d40` (T10.10). Mốc nghiệm thu toàn ticket gần nhất T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`.

## Nội dung
- Xóa `blocks_arm`, `arm_blocked`, nút “Ngắt COM / trả quyền cánh tay” và các callback tương ứng trong các đường gọi đã rà soát.
- Khi tay gắp thật kết nối, tuyến tay gắp rỗng dùng phản hồi trạng thái thực tế, không yêu cầu ngắt COM. Giữ xác nhận tay gắp rỗng/tuyến thực tế có sẵn; NONE không chứng minh tuyệt đối tay gắp rỗng. Không thêm checkbox.
- `ResourceManager` cập nhật trạng thái cached bằng khóa trạng thái riêng, không giữ work_lock cho việc cập nhật này.
- Không đổi tốc độ, Home, TCP, dữ liệu hiệu chuẩn, giao thức game, hoặc quyền chạy tuyến chưa xác minh.
- **Không xóa work_lock cho các thao tác vật lý.** Hai thiết bị cùng một cơ cấu; các đường gọi UI và game vẫn có thể chen vào giữa chu trình. Giữ khóa phối hợp và khóa riêng thiết bị, phản hồi BUSY không xếp hàng, xử lý lỗi/mất phản hồi. Đây là giới hạn có chủ đích; chưa đạt yêu cầu xóa toàn bộ khóa chung. Không cho phép chuyển động đồng thời tùy ý.

## Áp dụng
Dừng ứng dụng. Giải nén 3 file vào thư mục gốc repository T10.10. Chạy `update.bat --check`, rồi `update.bat` nếu kiểm tra thành công. Updater chỉ sửa các blob đúng nền và biên dịch file Python đã sửa trước khi ghi, tạo bản sao tại `_update/backup_T10_11`. `update.bat --rollback` chỉ hoàn tác khi các file vẫn đúng nội dung sau cập nhật. Không đưa `_update` lên GitHub. Không xóa dữ liệu local hoặc tự commit/push.

## Kiểm thử / giới hạn
26/26 kiểm thử cô lập đạt: 22 trường hợp trạng thái, phản hồi, đồng bộ còn giữ; 4 kiểm tra updater (blob, anchor, manifest rollback). Ba module đối chiếu đúng blob GitHub hiện tại; các anchor app đối chiếu riêng. Chưa chạy toàn app/Gradio/Windows hoặc robot thật. Không có bộ Development Assets đầy đủ khớp HEAD; supplement riêng chỉ phục vụ kiểm thử này. Không chạy test khi setup/startup. Excel STALE; R01/T12 vẫn mở; yêu cầu hồ sơ tuyến T10.07 không thay đổi. Không đánh dấu ổn định.

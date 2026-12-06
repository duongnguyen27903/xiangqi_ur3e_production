# T10.18 | Gắp đặt thật Z Base 5,75 mm (candidate)

Commit nền: `96e105bbfaa761d03c6e0dde72c21db7098a583c` (main, T10.17). Mốc nghiệm thu toàn ticket gần nhất: T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`.

## Cài đặt

1. Dừng ứng dụng và đảm bảo robot ở trạng thái an toàn. Không cài trong lúc đang vận hành.
2. Giải nén gói vào thư mục gốc repository đúng commit nền. Gói chứa `update.bat` và staging `_update/`.
3. Chạy `update.bat --check` để kiểm tra commit, blob các file sửa/đọc và biên dịch mã đổi. Nếu lỗi, không ép cập nhật.
4. Chạy `update.bat` để áp dụng, sau đó khởi động ứng dụng theo cách hiện có. Không có lệnh thiết bị trong updater.
5. Hoàn tác bằng `update.bat --rollback` khi cần, trước khi sửa các file cập nhật. Bản sao lưu ở `_update/backup_T10_18`. Không commit `_update/`.

## Tab 08 · Gắp đặt thật Z 5,75

- Chọn ô nguồn/đích. Z tuyệt đối Base 5,75 mm cho cả gắp và thả; không cộng thêm 1 mm. Giữ nguyên tư thế đã dạy, XY từ đăng ký bàn, Home, tốc độ thực thi chu trình hiện có (0,01 m/s, 0,15 rad/s), thông số mở/đóng theo hồ sơ hiện tại.
- **Lập tuyến / kiểm tra** là tùy chọn, không phát lệnh di chuyển hoặc tay gắp. Xuất ứng viên chưa phê duyệt trong `calibration_v7/pick_place/review_candidates/` nếu hợp lệ.
- **Chạy gắp đặt thật** gọi `FixedPickPlaceCycle.execute()`, không gọi chu trình cũ và không phụ thuộc kết quả/nút/token kiểm tra trước đó. Dùng giao tiếp thiết bị và thuật toán có sẵn, không mở chủ phiên COM/RTDE thứ hai.
- D10 vẫn áp dụng: yêu cầu hồ sơ tuyến có tải đã xác minh, đúng chế độ fixed Z, trong `calibration_v7/pick_place/reviewed_routes/<nguồn>_<đích>_z575.json` và bằng chứng vật lý tương ứng. Đây là dữ liệu do người tích hợp xác minh thực tế, không phải file sinh tự động từ preview. Không có hồ sơ: báo lỗi trước khi phát lệnh. Không có hồ sơ như vậy trong gói. Điều kiện camera, xác nhận, phản hồi thiết bị và dừng khi lỗi vẫn giữ. Không tự thử lại/về Home sau lỗi.
- App vẫn giữ ranh giới nhận tác vụ `PhysicalTaskLock` để các callback cũ không xung đột; module mới chỉ có khóa nội bộ chống chạy trùng chu trình, không quản lý quyền sở hữu thiết bị. Hai driver chưa được viết lại. Chưa hoàn thành yêu cầu gỡ khóa toàn hệ thống.

## Kết quả và giới hạn

15/15 kiểm thử offline tập trung đạt, dùng adapter giả lập cho thiết bị, hồ sơ và tuyến. Không chạy UR3e/SUSGRIP thật, không nghiệm thu Windows/Gradio toàn ứng dụng. Terminal không phân giải DNS GitHub, các điểm sửa đã đối chiếu qua connector; preflight kiểm tra blob và biên dịch toàn file trên local. Development Assets đầy đủ khớp HEAD chưa có, supplement riêng không thay thế toàn bộ bộ test. Excel STALE. Chưa push/commit, chưa đánh dấu ổn định.

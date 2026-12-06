# T10.12 | Phân rã khóa toàn cục (candidate)

Nền duy nhất: GitHub main `5e1f5e2bf8c16720374233b8e6e53be07a106df9` (T10.11). Bản nghiệm thu toàn ticket gần nhất: T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`.

## Thay đổi

- Không còn biến/API `work_lock` trong các đường runtime đã rà soát. `ResourceManager` chỉ còn giữ bản ghi trạng thái SUSGRIP, không cấp khóa cho toàn ứng dụng; Game Bridge và HardwareCycle không phụ thuộc đối tượng này nữa.
- Camera thu ảnh và nhận dạng chẩn đoán theo `vision_lock`, không giữ khóa tác vụ vật lý suốt quá trình inference. Ảnh thu trước/khi có tác vụ không được công nhận như quan sát mới của game. Sau tác vụ, chuỗi bằng chứng board consensus bắt đầu lại. YOLO chạy ngoài khóa ngắn xác nhận thời điểm; nếu có tác vụ chen vào thì bỏ kết quả ảnh cũ, không phát lại. Không thay thuật toán nhận dạng, ánh xạ hoặc dữ liệu hiệu chuẩn.
- `SystemStatus` đọc ba provider độc lập, trả từng phần dữ liệu và BUSY/không xác minh được nếu cần; không chiếm khóa thực thi. Game Bridge không phát READY giả khi dữ liệu đang cập nhật. Các màn xem trạng thái và đăng ký bàn không cần khóa tác vụ.
- Gripper có khóa I/O riêng; metadata cache đọc được cả khi I/O bận. Đọc Modbus trực tiếp không cần giữ khóa toàn workcell, nhưng phải tôn trọng I/O đang bận. UR3e có khóa control riêng như trước. Cả hai giữ phản hồi thiết bị, trạng thái uncertain, dừng lỗi và không xếp hàng lệnh.
- `PhysicalTaskLock` **chỉ** bảo vệ tác vụ vật lý, các truy vấn RTDE Control và thay đổi hiệu chuẩn liên quan. Hai driver vẫn phối hợp qua phạm vi này khi thực hiện lệnh thật. Chu trình gắp–đặt đã nhận giữ khóa serial cục bộ trong giao dịch để lần đọc Modbus của dashboard không chen vào. Đây không phải bản cho phép hai chuyển động độc lập đồng thời. Không xóa kiểm tra stationary/STOPPED, tuyến đã xác minh, độ cao, TCP, phản hồi, lỗi hoặc dừng khẩn.

## Cập nhật

1. Dừng toàn bộ app/server và robot ở trạng thái an toàn theo quy trình vận hành hiện có.
2. Giải nén vào thư mục gốc repo (cùng cấp app.py).
3. `update.bat --check` để kiểm tra đúng HEAD, SHA blob của file thay đổi và caller liên quan, compile các file Python đã sửa, rà tất cả Python/JS runtime đã track để không sót `work_lock`. Không ghi mã nếu bất kỳ bước nào không đạt.
4. `update.bat` để áp dụng. Sao lưu tại `_update/backup_T10_12/`.
5. `update.bat --rollback` nếu cần hoàn tác, chỉ cho phép khi file chưa bị sửa tiếp. Không reset Git, không commit/push. Không sửa config hoặc dữ liệu hiệu chuẩn.

## Kiểm thử và giới hạn

51/51 kiểm thử offline tập trung đạt (22 hồi quy phản hồi/điều phối, 8 phân tách trạng thái/I/O, 5 khóa tác vụ/thời điểm quan sát, 9 helper camera/consensus, 1 Game Bridge, 6 updater). Năm module đầy đủ tái dựng và đối chiếu đúng SHA blob HEAD; các anchor của app.py và hardware_cycle.py đã rà trên GitHub, chưa compile toàn bộ hai file tại môi trường phát triển; compile ở --check trước khi ghi. Helper camera được kiểm thử riêng bằng dữ liệu giả, chưa xác nhận pipeline ONNX/YOLO/Gradio thật. Terminal không clone được do DNS, GitHub connector đã truy xuất đúng HEAD và mã. Không có bộ Development Assets toàn phần tương ứng HEAD; supplement chỉ là kiểm thử tập trung, không chạy lúc setup/start. Chưa nghiệm thu Windows, full runtime hoặc thiết bị thật. R01/T12 vẫn mở, game run chưa được tích hợp tuyến vật lý; Excel STALE. Không đánh dấu ổn định.

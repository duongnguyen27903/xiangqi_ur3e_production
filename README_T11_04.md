# T11.04 — YOLO tâm XY (candidate)

Nền duy nhất GitHub main `6a3da9eecc59dbcbb9ff796a8998ee1c34f5d956`. Mốc nghiệm thu toàn ticket T02 `27206b46c60dab9e6e8c384290ec768c32951b1a` (V8.1-T02-accepted). T11.03 đã có trên main, commit có subject t10_13. Gói này chỉ chứa delta T11.04, không áp dụng lại T11.03 và không xóa file nào. Updater dừng nếu khác nền hoặc có thay đổi tracked ngoài staging. Không tự reset hoặc ghi đè.

## Thay đổi
- Giữ nguyên việc xóa snapshot UI, chẩn đoán Z thấp, module precision_preview và kết quả cũ của T11.02/03; bỏ UI đo mặt trên trong công cụ hiệu chuẩn riêng, callback, top_matrix/top_report, 4 điểm mặt trên, 3 điểm kiểm chứng, ngưỡng 3 mm, yêu cầu piece_top_plane và báo cáo lỗi ánh xạ mặt trên. Không thay kiểm chứng mặt bàn/TCP.
- Bỏ height_mapper/SolvePnP, chiếu mặt trên, nhánh bù chiều cao, dữ liệu độ lệch của công cụ YOLO cũ; chỉ lấy center_uv của bbox qua YOLO và ánh xạ mặt bàn hiện có. map_piece_centers giữ reference_xyz_mm (Z tham chiếu danh định, không phải Z do camera đo) để không phá hợp đồng consumer. Giữ phân loại, gán ô, phát hiện trùng và dữ liệu ngoài lưới; không thêm thuật toán mới. Không sửa board_session, binding, bảng 90 điểm, thông số quân hoặc config.
- Bỏ đối chiếu YOLO-ONNX và trạng thái xác minh tương ứng, giữ ONNX nhận diện thế cờ và góc bàn. `yoloVerified=false` báo không có xác minh vật lý; không tạo PASS giả. Dashboard ghi rõ chưa có telemetry tâm từ server. YOLO chạy khi internal occupancy provider cần đọc dữ liệu; chưa thêm luồng tâm realtime độc lập.
- Giữ điều kiện vận hành phần cứng, quyền điều phối, độ mới ảnh, dữ liệu ô nguồn/đích và kiểm tra an toàn. Không cấp quyền chuyển động mới. Game hardware hiện chưa tích hợp executor và vẫn chặn; phép chiếu XY từ camera trên cao không tự chứng minh chính xác tâm vật lý. Không thay đổi độ cao/tham số robot.

## Cập nhật
Gói ZIP chỉ có script cập nhật và README; nếu muốn giữ staging cũ, sao lưu update.bat và _update/install_cleanup.py ở ngoài repo trước khi giải nén. Không ghi đè trực tiếp file vận hành.
Dừng toàn bộ runtime và công cụ hiệu chuẩn. Giải nén tại root của checkout sạch đúng commit nền. `update.bat --check`, sau đó `update.bat --apply`. Gói tự sao lưu file sửa vào `_update/t11_04_rebased_backup/`. `update.bat --rollback` nếu chưa chỉnh sửa các file đã áp dụng. Không tự commit/push. Không đưa `_update` hoặc backup vào production Git.

## Kiểm thử và giới hạn
12/12 test offline trên fixture theo cấu trúc nguồn và mock; kiểm tra compile Python installer. Không kiểm thử toàn repo, GUI, model thật, Windows hoặc robot. Nguồn đọc qua GitHub connector; so sánh diff giữa hai commit, xác minh blob của 15 file sửa và 5 caller giữ nguyên. Các test dùng fixture, không chạy installer trên full checkout. --check tại máy người dùng kiểm HEAD, blob, anchor, compile Python, Node syntax và audit mã thực thi đã track trước khi ghi. Không có full Development Assets đúng mốc; supplement riêng, Excel STALE. Không tuyên bố stable. R01/T12 còn chặn.

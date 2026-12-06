# T10.07 — Gắp–đặt hai ô, tuyến đã nghiệm thu (candidate)

Base: GitHub `main` `66774354d053d9f0c2de5effbe11f717217f2db9` (T10.05). Không áp dụng chồng lên T10.06 đã sửa local. Không tự commit/push. T02 là ticket nghiệm thu toàn bộ gần nhất được ghi trong repository.

## Thay đổi
- `app.py`: thay mục 2 và mô phỏng phụ thuộc ở tab gắp–đặt bằng nguồn, đích, một xác nhận giám sát hiện có, một nút chạy thật, kết quả và log. Các công cụ khảo sát/mô phỏng độc lập khác không đổi.
- `hardware_cycle.py`: điểm vào manual trực tiếp `_execute_reviewed()`. Game `run()` không được mở khóa. Không thay tốc độ, driver, config, ngưỡng, quyền sở hữu, hoặc logic dừng lỗi.
- `cycle_preflight.py`: reviewer cho tuyến native đã được nghiệm thu độc lập; đối chiếu cấu hình, context, hồ sơ gắp, trạng thái bàn cờ, điểm đầu/cuối và phản hồi SUSGRIP. Sau Home, phải đọc ảnh mới. Không kiểm tra quân đang giữ bằng camera.
- Cập nhật các tài liệu theo dõi và lịch sử; workbook STALE.

## Giới hạn quan trọng
Không có hồ sơ nghiệm thu vật lý toàn tuyến mang quân trong GitHub ở commit nền. Log P3 là chạy tay không; last_cycle_preflight là chẩn đoán hình học. Ba cờ cấu hình không thay thế nghiệm thu tuyến. Do đó bản cập nhật không tự mở gắp–đặt cho tuyến chưa nghiệm thu, và không cung cấp một bản ghi phê duyệt giả. **Chọn được 90 giao điểm, nhưng chỉ thực thi tuyến có hồ sơ vật lý tương ứng.** Đây không phải phiên bản nghiệm thu chạy thật giữa hai ô tùy ý. Không tự đánh dấu đã nghiệm thu hay biến log preview thành hồ sơ nghiệm thu.

## Hợp đồng nguồn dữ liệu nghiệm thu (không có dữ liệu giả đi kèm)
`calibration_v7/pick_place/reviewed_routes/<SRC>_<DST>.json` là đầu vào local do người tích hợp chịu trách nhiệm cung cấp từ kết quả nghiệm thu độc lập thực tế. Không tự tạo từ `last_preview.json`. Cùng thư mục có báo cáo vật lý tương ứng, bao gồm đầy đủ đường đi native khi có/không mang quân, đóng/mở tay gắp, dung sai trạng thái đầu và quỹ đạo, TCP/tải trọng, thiết bị thực, bố trí/vật cản, phạm vi bảo vệ và giám sát, tốc độ/gia tốc. Phần mềm chỉ kiểm tra liên kết dữ liệu; không thể chứng minh nội dung báo cáo thật từ hash hay cờ. Bảo vệ vật lý đã nghiệm thu và người vận hành phải bảo đảm môi trường trong lúc chuyển động; YOLO không phải hệ thống an toàn phát hiện xâm nhập.

Schema của hợp đồng: `schema` là `commissioned-pick-place-v1`; `route` chứa `source`, `destination`, `registration_id`, `taught_sha256`, `context`, `robot_config_sha256`, `home_q_rad`, `motion_settings`, `scene`, `legs`; `review` chứa tên người chịu trách nhiệm `reviewer`, `review_scope` (phạm vi nghiệm thu thực `physical_loaded_cycle_and_safeguarded_workcell`), `route_sha256`, `evidence_file` (tên báo cáo độc lập), `evidence_sha256`. Hash đối tượng dùng `calibration_identity.digest`; hash báo cáo dùng SHA-256 của bytes. `context` đúng dữ liệu `PickPlace.context()[1]`. `scene` là các quân/ô/vị trí đã được nghiệm thu thực, mỗi mục `cell`, `piece`, `reference_xyz_mm`. `legs` chứa bảy chặng đúng native contract, mỗi mục có `name`, `type`, `target_m_rad`, `target_q_rad`, `start_m_rad`, `start_q_rad`; các giá trị phải đúng báo cáo nghiệm thu thật. `motion_settings` chứa `linear_speed_m_s`, `joint_speed_rad_s`, `linear_accel_m_s2`, `joint_accel_rad_s2` tương ứng thông số hiện hữu của executor, không tự thay đổi. Không chia sẻ/commit các bản ghi local nhạy cảm.

## Áp dụng (chỉ nếu muốn ứng viên giao diện này)
Dừng ứng dụng. Giải nén vào root Git, chạy `update.bat --check`, rồi `update.bat`. Tool dừng nếu sai HEAD/blob hoặc đã chỉnh file liên quan; không reset thay đổi local. Sao lưu `_update/backup_T10_07`; `update.bat --rollback` hoàn tác nếu không có sửa đổi sau apply. Không tự chạy ứng dụng, không test robot khi update.

## Kiểm thử
26/26 offline (21 hợp đồng và 5 tích hợp/updater); dữ liệu tổng hợp, không kết nối robot. Các file pure từ GitHub được kiểm tra blob trước test; app/hardware_cycle kiểm tra 18 anchor chính xác một lần và biên dịch đầy đủ ở bước áp dụng local. Chưa test UI Gradio thực, Windows, camera/RTDE/Modbus, luồng hardware đầy đủ. Terminal không clone được vì DNS; truy xuất GitHub qua connector. Không có Development Assets đầy đủ đúng mốc; supplement chỉ bổ sung test tập trung, không thay toàn bộ bộ test. Chưa xác minh vật lý, R01/T12 mở.

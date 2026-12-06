# T11.02 — Bỏ YOLO snapshot thủ công

Nền duy nhất: main / 516f5580cca8ba1a65cde93987ed4725b5468022.
Mốc nghiệm thu toàn ticket gần nhất: T02 / 27206b46c60dab9e6e8c384290ec768c32951b1a.

1. Dừng Workbench, Game Server và mọi client thiết bị. Giải nén ZIP vào thư mục gốc repository (ghi đè update.bat và thêm script staging riêng).
2. `git switch -c cleanup/t11-02-yolo-snapshot` (nếu chưa ở nhánh phát triển riêng trên đúng commit nền).
3. `update.bat --check`.
4. Chỉ khi kiểm tra thành công: `update.bat --apply`.
5. `run_all.bat` rồi kiểm tra tab Camera, tab Gắp đặt và bảng giám sát game.
6. `update.bat --rollback` nếu cần, trước khi thay đổi các file vừa cập nhật.

Script từ chối HEAD khác nền, blob sai, thay đổi tracked ngoài staging, anchor không khớp, lỗi compile/AST hoặc tham chiếu cũ chưa biết. Sao lưu file sửa trong `_update/yolo_cleanup_backup/`; không tự commit/push. Không xóa file dữ liệu hiệu chuẩn, kể cả các file export lịch sử. Không chạy kiểm thử khi setup/startup.

Phạm vi: bỏ accordion YOLO snapshot / tâm quân, UI chọn ô nguồn/đích của accordion, ảnh vẽ/zoom, JSON output và callback; bỏ tùy chọn snapshot thủ công của chẩn đoán Z thấp. Chẩn đoán Z thấp còn lại không có dữ liệu vật cản xác minh và không cấp quyền chạy. Giữ nội bộ phần lấy occupancy mới từ camera cho các cycle; không xuất ảnh/JSON từ đường gọi này. Giữ ONNX/YOLO game, luồng snapshot, bảng monitor T11, thiết bị, tất cả guard và ứng dụng hiệu chuẩn riêng.

Kiểm thử offline tập trung: 11/11 đạt (fixture cấu trúc, mock dữ liệu occupancy); không mở camera hoặc robot. Không clone được GitHub qua terminal (DNS); đã đọc nguồn qua GitHub connector. Kiểm tra full workbench và toàn bộ tracked caller ở máy người dùng trước ghi. Chưa nghiệm thu thực tế; không đổi mốc stable. Bộ Development Assets đầy đủ chưa truy xuất được; test supplement độc lập.

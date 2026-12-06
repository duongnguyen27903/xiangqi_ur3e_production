# T11.03 – Dọn công cụ chẩn đoán quân cờ cũ

Nền GitHub main: `d4a1465e4198a0f2ee1ddb885fe987952c40173f` (T11.02 đã lên main). Mốc nghiệm thu toàn nhiệm vụ gần nhất: V8.1-T02-accepted (`27206b46c60dab9e6e8c384290ec768c32951b1a`).

Dừng ứng dụng, giải nén vào thư mục gốc repo, chạy `update.bat --check` rồi `update.bat --apply` nếu kiểm tra đạt. Không cần tạo nhánh mới. Có thể chạy `update.bat --rollback` trước khi thay đổi tiếp. Không tự commit/push; không xóa dữ liệu hiệu chuẩn đang dùng. Backup trong `_update/t11_03_backup` chỉ là bản hoàn tác, không đưa lên GitHub.

## Delta
- `ui/workbench.py`: xóa toàn bộ chẩn đoán Z thấp, callback, khởi tạo, imports, thao tác kiểm tra tay gắp riêng của callback đã xóa và các trường nhập kích thước.
- Xóa `motion/precision_preview.py`, bao gồm mọi điều kiện kiểm tra dành riêng cho chẩn đoán này.
- `tools/calibration/camera.py`: xóa phương thức không còn caller `piece_candidates()` cùng nhánh kiểm tra board/pixel/top-plane bên trong nó. Không bỏ điều kiện của luồng khác.
- `tools/calibration/app.py`: bỏ tham chiếu file xuất chẩn đoán, bỏ hướng dẫn mở công cụ đã xóa.
- `README.md`: bỏ hướng dẫn YOLO snapshot thủ công cũ.
- Xóa `calibration_v7/export/piece_preview.json.backup` đã track; nếu tồn tại, dọn thêm `calibration_v7/export/piece_preview.json`, `calibration_v7/pick_place/last_precision.json`, `calibration_v7/pick_place/last_precision.json.backup`. Chỉ xóa các tên chính xác; giữ bytes trong backup để rollback.
- Đồng bộ ghi chú candidate trong ROADMAP, PROJECT_STATE, ARCHITECTURE, SYSTEM_DESCRIPTION, CHANGELOG, decisions, development_assets. Excel STALE.

## Giới hạn phạm vi
Không đổi tính toán/thuật toán. Giữ piece_spec (36 x 10 mm), hiệu chuẩn camera/bàn, công cụ ghi mặt trên độc lập đang có caller thực, phép đối chiếu YOLO/ONNX của game, kiểm tra dữ liệu mới và ô nguồn/đích. Không sửa quyền motion, kiểm tra va chạm, stop, phản hồi thiết bị, driver, TCP, Home hoặc dữ liệu đo. Không đánh đồng kích thước quân với bằng chứng ánh xạ camera. R01/T12 còn chặn.

## Kiểm thử
13/13 test offline tập trung trên fixture cấu trúc và updater, không chạy thiết bị. Đối chiếu các anchor trong bốn file sửa với nguồn GitHub; thử biến đổi qua connector không còn token công cụ cũ trong bốn file đó. Terminal không clone được (DNS); không có full Development Assets đúng mốc trong Project, không chạy cả ứng dụng/Windows/phần cứng. Updater bắt buộc kiểm HEAD và blob, compile Python đã biến đổi, quét toàn bộ nguồn thực thi tracked (ngoại trừ staging lịch sử, docs và test) để từ chối caller còn sót. Không tự xác nhận ổn định. Test riêng không phải runtime dependency. Tài liệu lịch sử không được viết lại.

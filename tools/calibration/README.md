# Công cụ hiệu chuẩn độc lập

- Chạy `start_calibration.bat` ở thư mục gốc khi cần. Giao diện mặc định http://127.0.0.1:7861. Không chạy Game Server hoặc app.py, không có WebSocket game.
- Đóng hoàn toàn ứng dụng vận hành và các client điều khiển UR3e/SUSGRIP khác trước khi mở. Không mở song song hai ứng dụng. Đây là quy trình vận hành, không phải phụ thuộc mã giữa hai hệ thống.
- Chỉ kết nối thiết bị từ công cụ khi cần; mọi chuyển động giữ xác nhận và kiểm tra gốc. Khi hoàn tất, đóng công cụ rồi chạy `run_all.bat` như cũ.
- Dữ liệu chuẩn vẫn ở calibration_v7 và config; không sao chép, đổi tọa độ hoặc tạo nguồn dữ liệu cạnh tranh. `BaseRegistration.load()` đọc bảng đã xuất, không tự tạo bảng. Thiếu dữ liệu hoặc sai định danh thì báo lỗi, hiệu chuẩn riêng.
- Đọc bảng và dùng profile trong runtime không gọi `tools.calibration`. Thư mục này có thể bỏ khỏi bản phân phối chỉ dùng vận hành. Phần dùng chung chỉ gồm dữ liệu, driver, toán học và lớp đọc chuẩn; không có lời gọi ngược từ runtime.
- Công cụ CLI (chạy từ root bằng .venv): `python -m tools.calibration.board_reference --export --runtime-stopped`; `python -m tools.calibration.calibrate_intrinsics --help`; `python -m tools.calibration.calibrate_board --help`; `python -m tools.calibration.validate_board_geometry --help`. Hai CLI cuối là công cụ robot legacy, không tự động chạy hoặc cấp quyền motion; kiểm tra đúng file config trước khi sử dụng.
- Nếu hồ sơ gắp cũ chỉ có bằng chứng tái tạo từ camera backup, sử dụng chức năng dùng lại hồ sơ đã lưu trong công cụ (chỉ sau khi xác nhận bố trí thực tế không đổi). Runtime không tự tái tạo hình học lịch sử.

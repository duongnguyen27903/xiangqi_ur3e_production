# Công cụ hiệu chuẩn độc lập

- Chạy `start_calibration.bat` ở thư mục gốc khi cần. Giao diện mặc định http://127.0.0.1:7861. Không chạy Game Server hoặc app.py, không có WebSocket game.
- Đóng hoàn toàn ứng dụng vận hành và các client điều khiển UR3e/SUSGRIP khác trước khi mở. Không mở song song hai ứng dụng. Đây là quy trình vận hành, không phải phụ thuộc mã giữa hai hệ thống.
- Chỉ kết nối thiết bị từ công cụ khi cần; mọi chuyển động giữ xác nhận và kiểm tra gốc. Khi hoàn tất, đóng công cụ rồi chạy `run_all.bat` như cũ.
- Dữ liệu chuẩn vẫn ở calibration_v7 và config; không sao chép, đổi tọa độ hoặc tạo nguồn dữ liệu cạnh tranh. `BaseRegistration.load()` đọc bảng đã xuất, không tự tạo bảng. Thiếu dữ liệu hoặc sai định danh thì báo lỗi, hiệu chuẩn riêng.
- Đọc bảng và dùng profile trong runtime không gọi `tools.calibration`. Thư mục này có thể bỏ khỏi bản phân phối chỉ dùng vận hành. Phần dùng chung chỉ gồm dữ liệu, driver, toán học và lớp đọc chuẩn; không có lời gọi ngược từ runtime.
- Công cụ CLI (chạy từ root bằng .venv): `python -m tools.calibration.board_reference --export --runtime-stopped`; `python -m tools.calibration.calibrate_intrinsics --help`; `python -m tools.calibration.calibrate_board --help`; `python -m tools.calibration.validate_board_geometry --help`. Hai CLI cuối là công cụ robot legacy, không tự động chạy hoặc cấp quyền motion; kiểm tra đúng file config trước khi sử dụng.
- Nếu hồ sơ gắp cũ chỉ có bằng chứng tái tạo từ camera backup, sử dụng chức năng dùng lại hồ sơ đã lưu trong công cụ (chỉ sau khi xác nhận bố trí thực tế không đổi). Runtime không tự tái tạo hình học lịch sử.


## Component folders — structural candidate (06/12/2026)

Base: `main` / `e6b36beeb2ed7ceea7528c2917a6e2330223466b`. Last whole-ticket acceptance: T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`.
Scope: C01–C14, T11/T13 structural migration only; no new functional acceptance.
HF01: review the exact `vision/project_datum.py` resource path when moving to `board/project_datum.py`; both have the same depth. Keep the path, data, and reporting-only validation unchanged. Unknown `__file__` usage still blocks installation.
Canonical current source paths: [file move map](../../docs/tracking/component_folders/file_moves.csv). Earlier paths in historical sections remain historical.
UR3e/Gripper retain separate device state, existing physical task coordination, D10 guards, motion algorithms and configuration. Runtime does not import calibration tools. No hardware route, speed, Home, TCP, calibration, protocol or game permissions changed. Existing R01/T12 and hardware game blockers remain.
Start runtime via `run_all.bat`, or `python -m ui.workbench`; calibration separately via `start_calibration.bat` or `python -m tools.calibration.app`. Stop all device clients before updating or switching tools. Node server remains `npm start`. `robot_controller/.env.robot` remains an intentional data-path compatibility exception (not a Python package).
Offline candidate preflight: Python compile, static imports and Node syntax; not GUI/native library/hardware regression tests. No matching current Development Assets supplied. Excel STALE. No automatic commit/push or stable claim.

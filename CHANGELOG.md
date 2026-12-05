# CHANGELOG — V8

## 2026-12-05 — V8.1-T02-accepted
- T01: kiểm kê và tracking baseline (188 file, 23 test trọng tâm đạt).
- T02: tách 6 module, driver injection, bỏ phụ thuộc runtime vào test A0; phân phối dev/runtime; setup/startup không chạy test.
- Kết quả kiểm thử lịch sử 299/320 đạt, 21 lỗi có sẵn, 0 lỗi mới phát hiện theo ID. Người dùng nghiệm thu khởi động, nhận diện, khóa tọa độ, tay gắp, khảo sát.
- R13: 4 cảnh báo Gradio, chuyển T11. T03 sẵn sàng; T12 chưa nghiệm thu.
- Bàn giao GitHub: thêm tài liệu/tracker, bản đồ phụ thuộc lịch sử, báo cáo kiểm thử; tách bộ test phát triển sang ZIP riêng trong Project ChatGPT. Không thay đổi code vận hành, launcher, config hay dữ liệu đo; chưa push. Commit nền quan sát xem PROJECT_STATE.md.

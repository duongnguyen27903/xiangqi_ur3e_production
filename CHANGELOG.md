# CHANGELOG — V8

## 2026-12-05 — V8.1-T02-accepted
- T01: kiểm kê và tracking baseline (188 file, 23 test trọng tâm đạt).
- T02: tách 6 module, driver injection, bỏ phụ thuộc runtime vào test A0; phân phối dev/runtime; setup/startup không chạy test.
- Kết quả kiểm thử lịch sử 299/320 đạt, 21 lỗi có sẵn, 0 lỗi mới phát hiện theo ID. Người dùng nghiệm thu khởi động, nhận diện, khóa tọa độ, tay gắp, khảo sát.
- R13: 4 cảnh báo Gradio, chuyển T11. T03 sẵn sàng; T12 chưa nghiệm thu.
- Bàn giao GitHub: thêm tài liệu/tracker, bản đồ phụ thuộc lịch sử, báo cáo kiểm thử; tách bộ test phát triển sang ZIP riêng trong Project ChatGPT. Không thay đổi code vận hành, launcher, config hay dữ liệu đo; chưa push. Commit nền quan sát xem PROJECT_STATE.md.

## 2026-12-05 — T03 bước 1 (review)
- C03: thống nhất RLock app/gripper và chủ phiên; đưa config/uncertain sang ResourceManager. Giữ điều kiện blocks_arm, xác nhận, stationary, authority và thông số vật lý.
- 13/13 test mới đạt trong môi trường mock cô lập; chưa full suite, chưa chạy Windows hoặc thiết bị thật. Chưa nghiệm thu, chưa commit/push. Workbook T02 chưa cập nhật.

## 2026-12-05 — T03.02 (review)
- E11: T03.01 đã có trên GitHub main (66b6a37), người dùng báo các thành phần vẫn hoạt động ổn.
- C02/C03: thêm command_pending, không xóa uncertain bằng acknowledge không hợp lệ; giữ chặn khi cleanup/close/disconnect lỗi hoặc phản hồi sau lệnh không hợp lệ. Chỉ sửa hai module vận hành, không thay guard, thuật toán, driver, số đo hay giao diện.
- E12: 13/13 test nền, 23/23 mock candidate, AST đạt; chưa full suite, Windows hoặc phần cứng; chưa nghiệm thu, chưa commit/push. Tài liệu sống và tracking cập nhật cùng code; Excel STALE.

## 2026-12-05 — T03.03 review
T03.03: sáu callback native preview/khảo sát trong app.py kiểm tra game reserved dưới work_lock; SupervisedGameBridge từ chối ARM khi work_lock bận thay vì chờ trên luồng nhận WebSocket, kiểm tra socket hiện hành trước/sau blockers. Không đổi driver, chuyển động, xác nhận vật lý, authority, camera hay thông số. Không thêm checkbox. Khóa vẫn trong một process. E13/E14 xem tracking. Chưa nghiệm thu candidate, chưa full suite/Windows, Excel STALE.

E14: 35/35 test T03 đạt trên candidate (23 cũ + 12 mới); baseline có 10 failure assertions gồm 4 test ARM và 6 subtest callback. Bridge full module khớp blob; app chỉ kiểm thử 6 function trích từ GitHub, không phải full app. Không kết nối thiết bị.

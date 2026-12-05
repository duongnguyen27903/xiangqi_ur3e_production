# PROJECT_STATE — 05/12/2026

- Repository chính thức: https://github.com/duongnguyen27903/xiangqi_ur3e_production
- Nhánh quan sát: `main`; commit mới nhất tìm thấy: `27206b46c60dab9e6e8c384290ec768c32951b1a` (`init t02`).
- Mốc chức năng đã được người dùng nghiệm thu: `V8.1-T02-accepted` (tên mốc nội bộ, chưa xác minh tag Git).
- Mốc Git đối chiếu: commit trên. 12 file trọng tâm trùng với bản T02 phát triển/vận hành (2 script BAT trùng sau chuẩn hóa CRLF→LF). Xem [kiểm chứng](docs/tracking/T02_github_verification.csv). Chưa đối chiếu toàn bộ tree, file hiệu chuẩn hay lịch sử ngoài các commit đã truy xuất. Không coi cả commit đã được nghiệm thu phần cứng.
- T01, T02: Đạt trong phạm vi. T03: Sẵn sàng, chưa triển khai. T04–T11, T13–T14: chưa làm. T12: Chặn.
- T03.01 dựa trên V7 cũ không dùng làm nền.
- Tracking: ROADMAP.md, ARCHITECTURE.md, docs/tracking/ (Markdown là nguồn trạng thái đọc được bằng Git; Excel là bản trực quan cần đồng bộ).

## T02 — Bằng chứng nghiệm thu

Người dùng báo: phần mềm khởi động, nhận diện, khóa tọa độ, test tay gắp, test khảo sát hoạt động bình thường. Log: ONNX Detector ready, WebSocket 127.0.0.1:3000/ws kết nối, Gradio 127.0.0.1:7860 chạy. 4 DeprecationWarning (CSS trong Blocks và 3 api_name=False); R13/T11. Tiêu đề Dashboard V7.27 còn cũ.

Kết quả test lịch sử: 299/320 đạt; 5 failures, 16 errors đã tồn tại ở baseline; 0 ID lỗi mới phát hiện. Đây không phải kết quả test mới của commit GitHub hay gói bàn giao. T02 có 6 module tách: pose_math.py, ur3e_driver.py, motion_settings.py, cartesian_motion.py, hover_config.py, hover_route.py. 11→0 module vận hành import test_a0_motion. Setup/startup không chạy unit test; runtime không yêu cầu tests/fixtures.

## Blocker và việc tiếp theo

- R01: thiếu route authority cho gắp–đặt thật. Không nối preview vào executor hoặc ép nút interactive để vượt chặn.
- T03: tách C02/C03, quản lý quyền robot/tay gắp, phân loại blocks_arm, uncertain, work_lock, gripper.lock và trạng thái game. Giữ trạng thái lỗi chưa xác định fail-closed (chặn an toàn). Chưa sửa code T03.
- D09: setup chỉ cài/config; phát triển giữ unit test riêng, không chạy khi startup; công cụ khảo sát/hiệu chuẩn trên UI vẫn giữ.
- D10: loại điều kiện vô căn cứ sau rà soát, giữ yêu cầu thiết bị và đánh giá rủi ro ứng dụng. Không vô hiệu hóa bảo vệ chuyển động.
- T12 chưa nghiệm thu chu trình robot thật; chưa xác minh cài Windows sạch, chưa kiểm chứng toàn bộ phần cứng.

## Quy trình bàn giao

Sau mỗi nhiệm vụ ghi nhánh, commit nền, file/symbol đổi, kết quả kiểm thử, bằng chứng chạy thực tế và commit/tag nghiệm thu nếu có. Khi mở chat mới, truy xuất GitHub trước, không dựa vào ZIP cũ. Gói bổ sung tài liệu tracking hiện tại chưa được commit; khi người dùng đẩy lên, đọc lại commit mới và cập nhật trạng thái theo bằng chứng. Không tự đổi mốc accepted khi chỉ có commit docs.

## Lưu trữ tách biệt theo D09

GitHub chỉ nhận tài liệu tracking và source vận hành; không nhận bộ test phát triển. `T02_Development_Assets.zip` được lưu riêng trong Sources của Project KLTN_production. Xem [mốc bộ test](docs/tracking/development_assets.md). Hai ZIP được tách lại từ gói bàn giao trước; chưa upload/commit, chưa chạy lại test, không sửa source, không thay đổi nghiệm thu T02.

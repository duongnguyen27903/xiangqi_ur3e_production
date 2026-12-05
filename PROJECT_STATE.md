# PROJECT_STATE — 05/12/2026

- Repository chính thức: https://github.com/duongnguyen27903/xiangqi_ur3e_production
- Nhánh quan sát: `main`; HEAD GitHub `d80d341c792e64f118d9597febeae04964d43e16` (`update: t03_2`); commit T02 đã đối chiếu `27206b46c60dab9e6e8c384290ec768c32951b1a` (`init t02`).
- Mốc chức năng đã được người dùng nghiệm thu: `V8.1-T02-accepted` (tên mốc nội bộ, chưa xác minh tag Git).
- Mốc Git đối chiếu: commit trên. 12 file trọng tâm trùng với bản T02 phát triển/vận hành (2 script BAT trùng sau chuẩn hóa CRLF→LF). Xem [kiểm chứng](docs/tracking/T02_github_verification.csv). Chưa đối chiếu toàn bộ tree, file hiệu chuẩn hay lịch sử ngoài các commit đã truy xuất. Không coi cả commit đã được nghiệm thu phần cứng.
- T01, T02: Đạt trong phạm vi. T03: Đang làm; bước 1 đã có trên main và người dùng báo các thành phần vẫn hoạt động ổn; bước 2 đã có trên main, người dùng báo phần mềm vẫn chạy bình thường; bước 3 candidate. T04–T11, T13–T14: chưa làm. T12: Chặn.
- Bản thử T03 trên V7 cũ đã loại bỏ; T03.01 hiện hành trên main đúng nền T02.
- Tracking: ROADMAP.md, ARCHITECTURE.md, docs/tracking/ (Markdown là nguồn trạng thái đọc được bằng Git; Excel là bản trực quan cần đồng bộ).

## T02 — Bằng chứng nghiệm thu

Người dùng báo: phần mềm khởi động, nhận diện, khóa tọa độ, test tay gắp, test khảo sát hoạt động bình thường. Log: ONNX Detector ready, WebSocket 127.0.0.1:3000/ws kết nối, Gradio 127.0.0.1:7860 chạy. 4 DeprecationWarning (CSS trong Blocks và 3 api_name=False); R13/T11. Tiêu đề Dashboard V7.27 còn cũ.

Kết quả test lịch sử: 299/320 đạt; 5 failures, 16 errors đã tồn tại ở baseline; 0 ID lỗi mới phát hiện. Đây không phải kết quả test mới của commit GitHub hay gói bàn giao. T02 có 6 module tách: pose_math.py, ur3e_driver.py, motion_settings.py, cartesian_motion.py, hover_config.py, hover_route.py. 11→0 module vận hành import test_a0_motion. Setup/startup không chạy unit test; runtime không yêu cầu tests/fixtures.

## Blocker và việc tiếp theo

- R01: thiếu route authority cho gắp–đặt thật. Không nối preview vào executor hoặc ép nút interactive để vượt chặn.
- T03: tách C02/C03, quản lý quyền robot/tay gắp, phân loại blocks_arm, uncertain, work_lock, gripper.lock và trạng thái game. Giữ trạng thái lỗi chưa xác định fail-closed (chặn an toàn). Đã có candidate bước 1: C03 tập trung khóa và trạng thái phiên; B02/B05 vẫn giữ nguyên.
- D09: setup chỉ cài/config; phát triển giữ unit test riêng, không chạy khi startup; công cụ khảo sát/hiệu chuẩn trên UI vẫn giữ.
- D10: loại điều kiện vô căn cứ sau rà soát, giữ yêu cầu thiết bị và đánh giá rủi ro ứng dụng. Không vô hiệu hóa bảo vệ chuyển động.
- T12 chưa nghiệm thu chu trình robot thật; chưa xác minh cài Windows sạch, chưa kiểm chứng toàn bộ phần cứng.

## Quy trình bàn giao

Sau mỗi nhiệm vụ ghi nhánh, commit nền, file/symbol đổi, kết quả kiểm thử, bằng chứng chạy thực tế và commit/tag nghiệm thu nếu có. Khi mở chat mới, truy xuất GitHub trước, không dựa vào ZIP cũ. Gói bổ sung tài liệu tracking hiện tại chưa được commit; khi người dùng đẩy lên, đọc lại commit mới và cập nhật trạng thái theo bằng chứng. Không tự đổi mốc accepted khi chỉ có commit docs.

## Lưu trữ tách biệt theo D09

GitHub chỉ nhận tài liệu tracking và source vận hành; không nhận bộ test phát triển. `T02_Development_Assets.zip` được lưu riêng trong Sources của Project KLTN_production. Xem [mốc bộ test](docs/tracking/development_assets.md). Hai ZIP được tách lại từ gói bàn giao trước; chưa upload/commit, chưa chạy lại test, không sửa source, không thay đổi nghiệm thu T02.

## T03 bước 1 — lịch sử bàn giao và nghiệm thu chức năng

- Nền phát triển: `f7d664c3e05416d3c671acf6eda7d930f81634d9` (main, add guide). Mốc T02 accepted không đổi.
- Cập nhật local trực tiếp, không tự tạo nhánh, commit/push. Sao lưu file bị thay đổi ngoài thư mục project.
- `app.py`, `robot_controller/gripper_session.py`, `robot_controller/resource_manager.py`: cùng RLock, một chủ phiên, trạng thái config/uncertain tập trung. Giữ blocks_arm, xác nhận, stationary và authority.
- E10: 13/13 test mới dùng fake driver, chỉ chạy trên hai module candidate với stub import SUSGRIP; chưa full suite, Windows hay phần cứng. T03 chưa đạt; T12 vẫn chặn.
- R04/R05 còn mở. Camera vẫn dùng work_lock; chưa gỡ chặn preview hoặc tách game.
- Workbook T02 accepted là snapshot cũ (STALE đối với tiến độ T03); chưa đồng bộ Excel.

## T03.02 — lịch sử candidate, E13 đã báo chạy bình thường

- E11: người dùng báo “các thành phần vẫn hoạt động ổn” trên T03.01. Giữ mốc chức năng T02; chưa nghiệm thu toàn T03 hay motion thật.
- Nền `66b6a373dafc6247b1a390ce7bb6113866b199cc`, main. Hai file vận hành sửa: `robot_controller/resource_manager.py`, `robot_controller/gripper_session.py`. Theo dõi command_pending; lỗi kết nối/ngắt/close hoặc phản hồi không hợp lệ giữ uncertain, không tự retry; không thay driver, cấu hình, dữ liệu đo hay caller.
- E12: AST hai module đạt; 13/13 test bước 1 chạy lại trên nền, 23/23 trên candidate (fake driver, stub import SUSGRIP). ZIP dev trước đã đối chiếu SHA-256/manifest. Không clone được toàn tree qua terminal; chưa full suite, Windows, WebSocket/Gradio integration hoặc phần cứng. Xem history/T03_02/.
- B02/B05 giữ nguyên guard. R04/R05 vẫn mở; G04 chưa đạt toàn bộ. T12 vẫn chặn. Trạng thái uncertain chỉ trong tiến trình, không xuyên restart; không khởi động lại nhằm bỏ chặn. Excel T02 STALE, chưa đồng bộ.
- Gói này không tự tạo nhánh, commit/push; không đưa _update/ lên GitHub. Chỉ chốt candidate sau nghiệm thu.

## T03.03 — candidate

E13: người dùng báo “phần mềm vẫn chạy bình thường” sau T03.02; mốc chức năng T03.02, GitHub main `d80d341c792e64f118d9597febeae04964d43e16`. Không đồng nghĩa nghiệm thu toàn T03/T12.

T03.03: sáu callback native preview/khảo sát trong app.py kiểm tra game reserved dưới work_lock; SupervisedGameBridge từ chối ARM khi work_lock bận thay vì chờ trên luồng nhận WebSocket, kiểm tra socket hiện hành trước/sau blockers. Không đổi driver, chuyển động, xác nhận vật lý, authority, camera hay thông số. Không thêm checkbox. Khóa vẫn trong một process.

E14: xem history/T03_03/README.md và test_result.log. Không clone được toàn tree; chưa full suite, Windows hay thiết bị. G04/R04/R05/B02/B05 chưa đóng; workbook T02 STALE. Không tự commit/push.

E14: 35/35 test T03 đạt trên candidate (23 cũ + 12 mới); baseline có 10 failure assertions gồm 4 test ARM và 6 subtest callback. Bridge full module khớp blob; app chỉ kiểm thử 6 function trích từ GitHub, không phải full app. Không kết nối thiết bị.

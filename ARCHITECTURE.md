# ARCHITECTURE — C01–C14

Bảng trách nhiệm từ tracker T02 accepted. Các đường dẫn đích là đề xuất, không phải code đã triển khai. T02 tách 6 module nhưng chưa tách toàn bộ test, camera, cấu hình và lập tuyến.

| ID | Thành phần | Đích đề xuất | Trách nhiệm | Ranh giới | Ticket |
| --- | --- | --- | --- | --- | --- |
| C01 | Điều khiển UR3e | Hiện tại: robot_controller/ur3e_driver.py; đích: robot/ur3e_driver.py | Kết nối, trạng thái, TCP, Dashboard | Không lập tuyến hoặc gọi UI | T02 |
| C02 | Tay gắp | robot/gripper_driver.py | Kết nối, lệnh và phản hồi SUSGRIP | Không tự quyết định nước đi | T03 |
| C03 | Tài nguyên và trạng thái | robot/resource_manager.py | Quyền tác vụ, khóa, lỗi, hủy | Không thay thế interlock phần cứng | T03 |
| C04 | Hiệu chuẩn và cấu hình | calibration/ | Registration, Home, TCP, mẫu gắp, nguồn dữ liệu | Không thực thi motion khi nạp dữ liệu | T04 |
| C05 | Hình học và động học | planning/geometry.py; kinematics.py | Pose, IK, mô hình robot/quân | Không cấp quyền motion | T05 |
| C06 | Lập tuyến | planning/planner.py | RoutePlan và thuật toán lựa chọn tuyến | Preview không có quyền thực thi | T06 |
| C07 | Thực thi motion | Hiện tại: robot_controller/cartesian_motion.py; motion_cycle.py; đích: robot/motion_executor.py | Thực thi từng Leg, kiểm tra đến đích, dừng | Không tự cấp quyền hoặc đổi tuyến | T02; T06 |
| C08 | An toàn và cấp tuyến | safety/; planning/route_authority.py | Preflight, route authority, kiểm tra môi trường | Không tự nghiệm thu; thiếu bằng chứng thì chặn | T07; T12 |
| C09 | Nhận dạng/camera | vision/service.py | Ảnh, nhận dạng, snapshot có thời gian | Không nắm khóa điều khiển suốt chu trình | T08 |
| C10 | Gắp–đặt | pick_place/service.py; cycle.py | Điều phối request, xác minh gắp/đặt, kết quả | Không phụ thuộc game, UI, test | T09 |
| C11 | Game và giao thức | game/; server/ | Nước đi, phiên game, revision và kết quả | Không trực tiếp điều khiển driver | T10 |
| C12 | Giao diện/khởi động | ui/; main.py | Hiển thị, gửi request, composition root | Không chứa thuật toán hay cấp quyền motion | T11 |
| C13 | Kiểm thử/nghiệm thu | tests/; tools/ | Kiểm thử lõi, mô phỏng, hiệu chuẩn hỗ trợ | Không là phụ thuộc runtime | T02; T13 |
| C14 | Dữ liệu và tài nguyên | config/; data/; models/; onnx/ | Cấu hình, dữ liệu đo, model và cache | Không dùng báo cáo cũ như dữ liệu hiện hành | T04; T13 |

## Chiều phụ thuộc mục tiêu

UI/Game → PickPlaceService → planning, safety, geometry, vision, resource manager → driver/data. Kiểm thử sử dụng lõi; lõi không import test hoặc UI. C03 điều phối quyền, C01/C02 chỉ giao tiếp thiết bị. T03 không thay đổi thuật toán lập quỹ đạo hoặc thông số vật lý.

## Luồng gọi

| ID | Luồng | Chuỗi gọi | Vị trí source | Vấn đề | Ticket |
| --- | --- | --- | --- | --- | --- |
| L01 | Manual gắp–đặt | app → HardwareCycle.run → authority.prepare → motion_cycle.execute / grip.move; PickPlace.driver → UR3eDriver | app.py:1018–1038; hardware_cycle.py:33–155 | Chặn nếu authority=None | T07; T09 |
| L02 | Game thật | SupervisedGameBridge.execute → self.cycle.run; game_cycle.py xử lý request | supervised_game.py:207–248; game_cycle.py:61 | Chung HardwareCycle nhưng còn kiểm tra riêng | T10 |
| L03 | Preview | PickPlace.preview → NativePlanner / ProxyModel / AlternativePlanner | pick_place.py:106+; imports:12–16 | Chỉ truy vấn, không phải quyền chạy | T06 |
| L04 | Camera | detect_frame → work_lock → nhận dạng/cập nhật | app.py:310–312 | Chờ khóa trong hardware cycle | T08 |
| L05 | Test/hiệu chuẩn | RegistrationHover → UR3eDriver / hover_config / hover_route / cartesian_motion; A0 CLI dùng chung lõi | robot_controller/registration_hover.py; test_a0_motion.py; ur3e_driver.py | Lõi tách khỏi A0; công cụ hiệu chuẩn vẫn giữ workflow riêng | T02; T04 |
| L06 | Startup | setup_once cài môi trường/config; run_all kiểm tài nguyên → app và server | setup_once.bat; run_all.bat | Không đòi fixture hoặc chạy test từ T02; tách UI/entrypoint còn ở T11 | T02; T11 |

## T03 bước 1 (đã có trên main; E11)
C03 hiện thực tại `robot_controller/resource_manager.py`; `app.py` tạo một instance và truyền vào GripperSession. `work_lock` và `gripper.lock` trỏ cùng RLock. C02 vẫn dùng `susgrip_control` hiện tại, không thay đổi driver/register. Camera, game và HardwareCycle giữ caller cũ; khóa lồng nhau cùng thread được giữ. Đây không phải ownership giữa nhiều process hoặc route authority. C04–C14 chưa chuyển thư mục.

## T03 bước 2 (đã có trên main, E13)
C03 ResourceManager thêm trạng thái command_pending, chỉ acknowledge lệnh đang chờ, giữ uncertain khi lỗi hoặc unverified close. C02 GripperSession giữ driver hiện hành, kiểm phản hồi trước acknowledge và không tự retry khi lỗi. L01–L05 caller và khóa app/game/HardwareCycle không đổi; B02/B05 giữ nguyên, camera vẫn work_lock; không có ownership đa process hay safety-rated interlock. E11/E12 xem PROJECT_STATE và history/T03_02. T03 chưa đạt toàn bộ.

## T03.03 (candidate)
T03.03: sáu callback native preview/khảo sát trong app.py kiểm tra game reserved dưới work_lock; SupervisedGameBridge từ chối ARM khi work_lock bận thay vì chờ trên luồng nhận WebSocket, kiểm tra socket hiện hành trước/sau blockers. Không đổi driver, chuyển động, xác nhận vật lý, authority, camera hay thông số. Không thêm checkbox. Khóa vẫn trong một process. C03/L02/L03/L05: game reservation được kiểm trước native planning; thứ tự work_lock rồi bridge.lock; ARM không đợi work_lock. C09 chưa tách khóa.

## HF01 — C04/C14: định danh độc lập
HF01/R16: thêm `calibration_identity.py` (stdlib thuần, không import UI/driver/planner). Tập trung digest/fingerprint, camera profile và lock ID, registration ID legacy, scoped IDs và kiểm tra hồ sơ. BaseRegistration vẫn tạo registration_id cũ, thêm calibration_ids vào bảng và trả cho cell/move/piece_preview. App và hover_config dùng cùng camera_profile_id; FixedCamera dùng new_camera_lock_id; AdaptiveCornerTest/RegistrationHover gọi digest từ module chung; cycle_preview giữ alias digest tương thích. PickPlace.load vẫn strict đối với chu trình thật; load_preview dùng định danh scoped hoặc backup binding + bảng 90 ô cùng nguồn, không ghi lại taught.json. Mẫu dạy mới lưu calibration_ids. Preview, review và simulation cùng dùng view tạm, có provenance và cảnh báo; audit ràng buộc digest/marker; dữ liệu tạm bị từ chối khi lưu ngược vào taught.json. Không đổi logic lập tuyến/chuyển động, thông số, config, dữ liệu đo, quyền game, guards hoặc authority. Các consumer survey, board/corner test, offline/native planner, snapshot, hardware/game, live evidence giữ kiểm tra registration_id legacy; việc chuyển từng consumer sang scope phù hợp tiếp tục ở T04/T06/T08/T09. Không coi hotfix đã chuyển toàn bộ hệ thống.

Luồng: FixedCamera + BaseRegistration -> calibration_identity (pure data); PickPlace -> calibration_identity; cycle_preview/preflight và UI nhận view chỉ đọc. Các caller còn lại tiếp tục nhận registration_id từ BaseRegistration. Không tạo phụ thuộc ngược từ module định danh đến ứng dụng. Định danh scoped không phải chứng minh vật lý.

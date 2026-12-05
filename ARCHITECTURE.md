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

## T03.04 — C02/C03/C10/C11
T03.04 trên nền `44db6325ba346a685d3f7ea495364de27bb3c3e2`: `resource_manager.py` thêm GameState immutable và token local; game admission under work_lock, revoke/finish dùng khóa trạng thái ngắn. `supervised_game.py` đọc armed/active từ manager, bỏ stale socket, cleanup pending khi mất gửi, giữ active khi hủy, đảm bảo cleanup khi reset_vision lỗi. `app.py` truyền cùng manager cho GripperSession/HardwareCycle/Bridge. `hardware_cycle.py` kiểm tra quyền trước preflight và mỗi phase, chuyển token nội bộ xuống `gripper_session.py`; connect/disconnect/move thủ công từ chối khi game reserved. Không đổi route, driver, cấu hình/hiệu chuẩn, HF01 strict load hoặc điều kiện motion. `server/game_manager.js` kết thúc ván hardware thông thường dùng DISARM handshake, giữ FINISHED khi ACK/readiness/ARM đến muộn; không gửi motion. Chưa hoàn tất G04, R04/R05/B02/B05; camera vẫn work_lock, chưa nghiệm thu phần cứng hoặc tích hợp full server/UI.

## D13 — Quyền điều phối theo phiên game (T03.04)
Game Server chỉ quản lý luật/lượt/match và yêu cầu gắp–đặt, không sở hữu driver RTDE/Modbus hoặc route authority. Match hardware xin quyền độc quyền cặp UR3e + SUSGRIP qua ARM/ACK hiện có; match simulation không xin quyền thiết bị thật. Python ResourceManager là nguồn trạng thái game armed/active; mỗi bridge có một token nội bộ, không gửi qua mạng. Kết nối vật lý, quyền game và quyền thực thi tuyến là ba trách nhiệm riêng. Một cycle được xác nhận cục bộ, task/revision/snapshot hợp lệ và có authority độc lập mới được thực thi. Kết thúc match thông thường yêu cầu DISARM và chờ ACK; cancel/mất WS thu hồi quyền cấp task mới nhưng không nhả reservation khi cycle còn đang thực thi. Không coi ACK là robot dừng an toàn, không tự ngắt gripper, retry hoặc Home. Guard gripper.uncertain/blocks_arm, stationary, TCP, confirmed/publishing và authority vẫn giữ. Đọc trạng thái vẫn được phép theo khóa hiện có. Camera lock tách riêng tại T08; B02 (chặn arm độc lập khi kết nối gripper thật) chưa thay, cần đánh giá tại T06/T07/T09. In-process only; không kiểm soát process ngoài hoặc Pendant. Chưa có recovery latch tổng quát xuyên process, không tuyên bố trạng thái vật lý an toàn chỉ vì software reservation đã nhả. D12 vẫn ưu tiên chu trình gắp–đặt độc lập.


## T04.02 + T04.03 — candidate (05/12/2026)
Nền GitHub main `230e251d6705fb0305354ec055d88cebc21a55b8`; mốc nghiệm thu T02 không đổi, T03.04 chưa nghiệm thu đầy đủ. T04.01 audit trong `docs/tracking/history/T04_01/`.
C04/C14: `project_config.py` đọc YAML mapping, Home joint rad, board settings mm, planning settings mm, robot/camera YAML và camera intrinsics. Giữ file `config/board_test.yaml` hiện có, không chuyển/ghi cấu hình, không thay thông số. `BoardTest.home_q`, `AdaptiveBoardTest.settings`, `BaseRegistration.board_settings` là adapter tương thích. PickPlace preview, HardwareCycle (kiểm Home trước/và trong cycle), Reachability, PrecisionPreview, app offline preview/coverage dùng trực tiếp nguồn Home. A0 candidate Home giữ riêng. `motion_cycle.HOME_DEG` và offline default giữ tương thích. Direct TCP mặc định, A0 envelope, các safety guards, quyền game và route authority không đổi. `PickPlace.board.planning_context` vẫn tồn tại cho survey/route; R03 giảm nhưng chưa đóng toàn bộ. Robot client CLI override, datum, calibration store và ID migration để bước sau. Không dùng preview cấp authority. R01/T12 vẫn chặn.
Kiểm tra: xem `docs/tracking/history/T04_02_03/README.md` và `test_result.log`. Terminal DNS không clone được; connector đọc nguồn và blob, patch kiểm blob tại máy người dùng; chưa full regression/Windows/robot. Bộ dev T03.04/HF01 chưa truy xuất được; chỉ bàn giao test bổ sung độc lập, không thay thế bộ dev hiện hành. Excel T02 STALE. Không tự commit/push, chỉ candidate chờ nghiệm thu.


## T04.04–05 — kho hiệu chuẩn candidate (05/12/2026)
Nền GitHub main `3aa78d9cc8c00b2c030fe37faa3dcbefb8a1ba17`; mốc nghiệm thu toàn nhiệm vụ gần nhất vẫn T02. E19: người dùng báo T04.02–03 preview E4→E5→Home `preview_ready`, 7 chặng, không lệnh; Home `[0,-pi/2,0,-pi/2,0,0]` khớp. Chỉ xác nhận phạm vi log, không suy ra camera occupancy, chuyển động thật, toàn T03/T04 hoặc tất cả kết nối đã đạt.
C04/C14, R07/R16, D03/D12: `calibration_store.py` là tầng lưu trữ JSON thuần, không UI/driver/planner/test. Kiểm schema/kiểu/finite của hồ sơ gắp, ghi atomically, lưu nguyên bytes hồ sơ trước mỗi lần dạy thay thế, kể cả registration mismatch. BaseRegistration lưu cặp binding/table hợp lệ theo registration_id trước bind/invalidate, giữ đường dẫn và .backup cũ; PickPlace lấy cặp lịch sử theo ID, vẫn qua HF01 verifier; không ghi lại taught.json khi đọc, không promote preview. Cặp sai ID/pose/scoped metadata bị từ chối. Không thay số đo, config, phép tính ID, route, safety, camera freshness hay authority. R03 planning_context chuyển T06, survey/snapshot/route/game dùng legacy ID đến ticket đúng phạm vi. Không tự xác nhận physical.
E20: xem `docs/tracking/history/T04_04_05/test_result.log`. Clone terminal bị DNS; nguồn kiểm qua GitHub connector, blob check trên máy người dùng, chưa kiểm toàn cây mã/Windows/full integration. Bộ dev HF01/T03.04 chưa có, chỉ bổ sung kiểm thử độc lập. Excel STALE; G03/T04 vẫn candidate chờ nghiệm thu và các caller theo phạm vi; R01/T12 chặn. Không commit/push tự động.

## T05+T06 — candidate (05/12/2026)
Nền GitHub main `f34c764704753cbfd4ce2757c507b34136f74756` (T04.04–05). Mốc nghiệm thu toàn ticket gần nhất: T02, không suy diễn nghiệm thu vật lý mới. C05/C06/C07: tách DH/FK/IK danh định, hình học đoạn và lấy mẫu vào `nominal_kinematics.py`, mô hình capsule chẩn đoán vào `proxy_geometry.py`, truy vấn IK/giới hạn controller và sàng lọc Cartesian vào `kinematics.py`. Giữ thuật toán và đơn vị gốc (m/rad; cấu hình chiều cao mm). `planning_context.py` quản lý đọc survey và ngữ cảnh registration/board; PickPlace và AdaptiveBoardTest gọi trực tiếp, không gọi PickPlace → BoardTest. Tương thích các tên import và tham số constructor cũ; app không còn truyền BoardTest cho PickPlace/PrecisionPreview/ReachabilitySurvey. `transit_planner.py` lập tuyến transit, probe khảo sát chuyển vào kinematics. `route_plan.py` sở hữu Leg/RoutePlan và thứ tự chu trình; adapter native/offline giữ cấu trúc JSON cũ. Executor chặn loại chặng preview không thực thi trước khi đọc thiết bị/phát lệnh; vẫn giữ điều kiện authority, review và các guard hiện tại. Không cấp authority mới; không thay calibration/config/tốc độ/driver; không chạy test khi startup. R03/R06 giảm, chưa đóng toàn bộ; B02/R05 và R01/T12 còn chặn.
E21: đối chiếu 60 anchor mã nguồn/tài liệu trên GitHub đều khớp; 12/12 test hợp đồng tuyến cô lập (Leg trích nguồn, pose_math khớp blob); kiểm thử updater trên thư mục giả lập đạt kiểm blob CRLF, từ chối blob sai, apply và rollback, từ chối rollback nếu file đã sửa. Chưa clone toàn tree do DNS terminal; preflight tại máy người dùng mới thực hiện compile toàn bộ file được biến đổi. Chưa full suite, Windows, app/robot thật. Bộ test bổ sung T05/T06 riêng, không thay ZIP dev hiện hành. Excel STALE. Không tự commit/push. Xem `docs/tracking/history/T05_06/README.md`.

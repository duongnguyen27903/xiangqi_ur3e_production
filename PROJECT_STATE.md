# PROJECT_STATE — 05/12/2026

- Repository chính thức: https://github.com/duongnguyen27903/xiangqi_ur3e_production
- Nhánh quan sát: `main`; HEAD GitHub nền `ba291735c61245dbf085c785028a13cd2ef2a6ee` (T07–T09 partial trên main); commit T02 đã đối chiếu `27206b46c60dab9e6e8c384290ec768c32951b1a` (`init t02`).
- Mốc chức năng đã được người dùng nghiệm thu: `V8.1-T02-accepted` (tên mốc nội bộ, chưa xác minh tag Git).
- Mốc Git đối chiếu: commit trên. 12 file trọng tâm trùng với bản T02 phát triển/vận hành (2 script BAT trùng sau chuẩn hóa CRLF→LF). Xem [kiểm chứng](docs/tracking/T02_github_verification.csv). Chưa đối chiếu toàn bộ tree, file hiệu chuẩn hay lịch sử ngoài các commit đã truy xuất. Không coi cả commit đã được nghiệm thu phần cứng.
- T01, T02: Đạt trong phạm vi. T03: Đang làm; bước 1 đã có trên main và người dùng báo các thành phần vẫn hoạt động ổn; bước 2 đã có trên main, người dùng báo phần mềm vẫn chạy bình thường; bước 3 có trên main, chưa nghiệm thu đầy đủ; HF01 đã nghiệm thu xem trước (E17); T03.04 candidate. T04 bắt đầu phạm vi định danh; T05–T06: candidate; T07–T09: partial candidate; T10–T11, T13–T14: chưa làm. T12: Chặn.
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

## HF01 — định danh hiệu chuẩn (T04 một phần, candidate)
Nền `58f9265e4b7cf7885e24a1f165d72edca5ccbd9b`. Mốc đã báo vận hành bình thường: T03.02 trên `d80d341c792e64f118d9597febeae04964d43e16`; T03.03 chưa nghiệm thu đầy đủ vì R16.

HF01/R16: thêm `calibration_identity.py` (stdlib thuần, không import UI/driver/planner). Tập trung digest/fingerprint, camera profile và lock ID, registration ID legacy, scoped IDs và kiểm tra hồ sơ. BaseRegistration vẫn tạo registration_id cũ, thêm calibration_ids vào bảng và trả cho cell/move/piece_preview. App và hover_config dùng cùng camera_profile_id; FixedCamera dùng new_camera_lock_id; AdaptiveCornerTest/RegistrationHover gọi digest từ module chung; cycle_preview giữ alias digest tương thích. PickPlace.load vẫn strict đối với chu trình thật; load_preview dùng định danh scoped hoặc backup binding + bảng 90 ô cùng nguồn, không ghi lại taught.json. Mẫu dạy mới lưu calibration_ids. Preview, review và simulation cùng dùng view tạm, có provenance và cảnh báo; audit ràng buộc digest/marker; dữ liệu tạm bị từ chối khi lưu ngược vào taught.json. Không đổi logic lập tuyến/chuyển động, thông số, config, dữ liệu đo, quyền game, guards hoặc authority. Các consumer survey, board/corner test, offline/native planner, snapshot, hardware/game, live evidence giữ kiểm tra registration_id legacy; việc chuyển từng consumer sang scope phù hợp tiếp tục ở T04/T06/T08/T09. Không coi hotfix đã chuyển toàn bộ hệ thống.

E15: GitHub tại 58f9265, taught.json có ID 71b8d5eb..., hai mẫu E4; bảng hiện tại 94b8b42a...; bảng backup và binding backup có đúng ID gốc, 90/90 TCP và các trường vật lý (mapping, measured poses, grid transform, settings, orientation, measured contact, project datum) trùng. Hai ID tái tạo chính xác bằng công thức legacy từ binding cũ/mới. Khác lock_id và một góc ảnh. IP/TCP cấu hình khớp trên GitHub. R16 có từ T02; không chứng minh bố trí vật lý hiện tại.
E16: 30/30 test cô lập (18 tương thích lịch sử, 12 scope) trên module mới thật và các hàm PickPlace.load/load_preview, cycle_preview.audit, cycle_preflight.review trích từ GitHub. Dùng fake/mock, không import app đầy đủ hoặc chạy planner/robot. 30 test đều đạt. Rà soát từ khóa ID/hash trên 66 file Python/JavaScript, xác minh anchor trên 9 file Python và 3 tài liệu sửa nội dung. Test updater trên thư mục giả lập: preflight/apply/rollback/từ chối file đổi đều đạt; BAT khớp GitHub sau CRLF→LF, chưa chạy trên Windows. Chưa full suite, chưa kiểm chứng full app, Windows hoặc phần cứng. Terminal GitHub DNS không truy cập clone; connector đọc được nguồn và kiểm anchor/hash. Workbook T02 STALE. Không tự commit/push; T03.03/HF01 chờ nghiệm thu; T12 vẫn chặn.

## D12 — Định danh hiệu chuẩn và ưu tiên tích hợp
Theo yêu cầu người dùng 05/12/2026: kiến trúc hóa module theo trách nhiệm; ưu tiên cao nhất là chu trình gắp–đặt thật độc lập, chưa cần hoàn thiện toàn game/UI trước. Ghi mọi lỗi vào tracking; lỗi chặn đường tới chu trình thật ưu tiên P0 và có thể hotfix phần nhỏ của ticket sau, còn lại theo roadmap. Không bỏ qua xác minh thiết bị và ứng dụng.
- Một module độc lập `calibration_identity.py` quản lý mọi thuật toán định danh hiệu chuẩn đã rà soát. Dùng SHA-256 JSON chuẩn hóa, namespace/version theo phạm vi. Giữ thuật toán legacy tương thích cho dữ liệu cũ (compact digest; camera intrinsics dùng encoding cũ có khoảng trắng); UUID lock chỉ là phiên, không là hình học.
- Phân tách board_id (mapping, nguồn đo, 90 TCP, mặt tiếp xúc, datum), camera_id (phiên khóa và góc ảnh), camera_profile_id/camera_context_id (intrinsics, kích thước và nguồn ảnh), robot_id (endpoint cấu hình, không phải serial thật), tool_id (TCP cấu hình), grasp_id (board, robot, TCP, profile device, mẫu). Các ID chỉ biểu thị dữ liệu, không xác minh vật lý.
- Consumer phải chọn scope đúng; không tự hash lại ở UI/driver. Migrate theo từng consumer và schema; giữ ID kết hợp legacy đối với ảnh, snapshot, tuyến đã review, khảo sát, game và thực thi thật đến khi xác minh hợp đồng thay thế. Không dùng board_id để bỏ kiểm freshness hoặc biến preview thành authority. Hồ sơ cũ chỉ tái sử dụng cho preview với đầy đủ bằng chứng; không sửa file gốc hay tự cấp phép chạy thật.

## T03.04 — candidate
T03.04 trên nền `44db6325ba346a685d3f7ea495364de27bb3c3e2`: `resource_manager.py` thêm GameState immutable và token local; game admission under work_lock, revoke/finish dùng khóa trạng thái ngắn. `supervised_game.py` đọc armed/active từ manager, bỏ stale socket, cleanup pending khi mất gửi, giữ active khi hủy, đảm bảo cleanup khi reset_vision lỗi. `app.py` truyền cùng manager cho GripperSession/HardwareCycle/Bridge. `hardware_cycle.py` kiểm tra quyền trước preflight và mỗi phase, chuyển token nội bộ xuống `gripper_session.py`; connect/disconnect/move thủ công từ chối khi game reserved. Không đổi route, driver, cấu hình/hiệu chuẩn, HF01 strict load hoặc điều kiện motion. `server/game_manager.js` kết thúc ván hardware thông thường dùng DISARM handshake, giữ FINISHED khi ACK/readiness/ARM đến muộn; không gửi motion. Chưa hoàn tất G04, R04/R05/B02/B05; camera vẫn work_lock, chưa nghiệm thu phần cứng hoặc tích hợp full server/UI.

E17: người dùng gửi log HF01 `preview_ready` E4→E5→Home, 7 chặng, historical_geometry_preview_only, không có motion/gripper command. HF01 đạt chức năng xem trước với dữ liệu hiện tại; không nghiệm thu T03.03 toàn bộ, G03/T04 hoặc T12. R16 giải quyết trong phạm vi preview; strict profile và route authority vẫn là blocker thật.
E18: 53/53 Python T03 cô lập (35 cũ + 18 mới), 8/8 Node trên 3 method finishGame/disarmHardware/handleRobotDisarmed trích từ GitHub. 4 module Python đầy đủ khớp blob nền, sửa bằng anchor; 6 callback app trích nguồn HEAD chạy test cũ. Test không gọi thiết bị; phụ thuộc được stub/fake, Node không chạy server thật. Terminal GitHub DNS không clone được, connector đọc được; chưa full regression, full JS/UI/app integration, Windows hoặc robot. Workbook T02 STALE. Không tự commit/push.

## D13 — Quyền điều phối theo phiên game (T03.04)
Game Server chỉ quản lý luật/lượt/match và yêu cầu gắp–đặt, không sở hữu driver RTDE/Modbus hoặc route authority. Match hardware xin quyền độc quyền cặp UR3e + SUSGRIP qua ARM/ACK hiện có; match simulation không xin quyền thiết bị thật. Python ResourceManager là nguồn trạng thái game armed/active; mỗi bridge có một token nội bộ, không gửi qua mạng. Kết nối vật lý, quyền game và quyền thực thi tuyến là ba trách nhiệm riêng. Một cycle được xác nhận cục bộ, task/revision/snapshot hợp lệ và có authority độc lập mới được thực thi. Kết thúc match thông thường yêu cầu DISARM và chờ ACK; cancel/mất WS thu hồi quyền cấp task mới nhưng không nhả reservation khi cycle còn đang thực thi. Không coi ACK là robot dừng an toàn, không tự ngắt gripper, retry hoặc Home. Guard gripper.uncertain/blocks_arm, stationary, TCP, confirmed/publishing và authority vẫn giữ. Đọc trạng thái vẫn được phép theo khóa hiện có. Camera lock tách riêng tại T08; B02 (chặn arm độc lập khi kết nối gripper thật) chưa thay, cần đánh giá tại T06/T07/T09. In-process only; không kiểm soát process ngoài hoặc Pendant. Chưa có recovery latch tổng quát xuyên process, không tuyên bố trạng thái vật lý an toàn chỉ vì software reservation đã nhả. D12 vẫn ưu tiên chu trình gắp–đặt độc lập.


## T04.02 + T04.03 — candidate (05/12/2026)
Nền GitHub main `230e251d6705fb0305354ec055d88cebc21a55b8`; mốc nghiệm thu T02 không đổi, T03.04 chưa nghiệm thu đầy đủ. T04.01 audit trong `docs/tracking/history/T04_01/`.
C04/C14: `project_config.py` đọc YAML mapping, Home joint rad, board settings mm, planning settings mm, robot/camera YAML và camera intrinsics. Giữ file `config/board_test.yaml` hiện có, không chuyển/ghi cấu hình, không thay thông số. `BoardTest.home_q`, `AdaptiveBoardTest.settings`, `BaseRegistration.board_settings` là adapter tương thích. PickPlace preview, HardwareCycle (kiểm Home trước/và trong cycle), Reachability, PrecisionPreview, app offline preview/coverage dùng trực tiếp nguồn Home. A0 candidate Home giữ riêng. `motion_cycle.HOME_DEG` và offline default giữ tương thích. Direct TCP mặc định, A0 envelope, các safety guards, quyền game và route authority không đổi. `PickPlace.board.planning_context` vẫn tồn tại cho survey/route; R03 giảm nhưng chưa đóng toàn bộ. Robot client CLI override, datum, calibration store và ID migration để bước sau. Không dùng preview cấp authority. R01/T12 vẫn chặn.
Kiểm tra: xem `docs/tracking/history/T04_02_03/README.md` và `test_result.log`. Terminal DNS không clone được; connector đọc nguồn và blob, patch kiểm blob tại máy người dùng; chưa full regression/Windows/robot. Bộ dev T03.04/HF01 chưa truy xuất được; chỉ bàn giao test bổ sung độc lập, không thay thế bộ dev hiện hành. Excel T02 STALE. Không tự commit/push, chỉ candidate chờ nghiệm thu.

## Sửa lỗi đóng gói T04.02+03 (checksum)
- Người dùng gặp STOP trước ghi file: base_blob motion_settings.py thiếu hai ký tự `ce`. HEAD main vẫn `230e251d6705fb0305354ec055d88cebc21a55b8`.
- Đối chiếu 25/25 base_blob với cây GitHub; chỉ một SHA sai, đã sửa đúng. Cập nhật manifest và changed_files.json; không thay đổi patch source, updater, số đo hoặc điều kiện an toàn.
- Kiểm thử cô lập trên nội dung motion_settings.py truy xuất từ GitHub, xác minh Git blob SHA, tái hiện STOP cũ; preflight/apply/rollback với entry đúng, CRLF và từ chối chỉnh sửa local đều đạt. Kiểm tra checksum các payload đóng gói. Chưa chạy full preflight trên toàn tree hoặc Windows/phần cứng. Không commit/push, không đổi mốc nghiệm thu.


## T04.04–05 — kho hiệu chuẩn candidate (05/12/2026)
Nền GitHub main `3aa78d9cc8c00b2c030fe37faa3dcbefb8a1ba17`; mốc nghiệm thu toàn nhiệm vụ gần nhất vẫn T02. E19: người dùng báo T04.02–03 preview E4→E5→Home `preview_ready`, 7 chặng, không lệnh; Home `[0,-pi/2,0,-pi/2,0,0]` khớp. Chỉ xác nhận phạm vi log, không suy ra camera occupancy, chuyển động thật, toàn T03/T04 hoặc tất cả kết nối đã đạt.
C04/C14, R07/R16, D03/D12: `calibration_store.py` là tầng lưu trữ JSON thuần, không UI/driver/planner/test. Kiểm schema/kiểu/finite của hồ sơ gắp, ghi atomically, lưu nguyên bytes hồ sơ trước mỗi lần dạy thay thế, kể cả registration mismatch. BaseRegistration lưu cặp binding/table hợp lệ theo registration_id trước bind/invalidate, giữ đường dẫn và .backup cũ; PickPlace lấy cặp lịch sử theo ID, vẫn qua HF01 verifier; không ghi lại taught.json khi đọc, không promote preview. Cặp sai ID/pose/scoped metadata bị từ chối. Không thay số đo, config, phép tính ID, route, safety, camera freshness hay authority. R03 planning_context chuyển T06, survey/snapshot/route/game dùng legacy ID đến ticket đúng phạm vi. Không tự xác nhận physical.
E20: xem `docs/tracking/history/T04_04_05/test_result.log`. Clone terminal bị DNS; nguồn kiểm qua GitHub connector, blob check trên máy người dùng, chưa kiểm toàn cây mã/Windows/full integration. Bộ dev HF01/T03.04 chưa có, chỉ bổ sung kiểm thử độc lập. Excel STALE; G03/T04 vẫn candidate chờ nghiệm thu và các caller theo phạm vi; R01/T12 chặn. Không commit/push tự động.

## T05+T06 — candidate (05/12/2026)
Nền GitHub main `f34c764704753cbfd4ce2757c507b34136f74756` (T04.04–05). Mốc nghiệm thu toàn ticket gần nhất: T02, không suy diễn nghiệm thu vật lý mới. C05/C06/C07: tách DH/FK/IK danh định, hình học đoạn và lấy mẫu vào `nominal_kinematics.py`, mô hình capsule chẩn đoán vào `proxy_geometry.py`, truy vấn IK/giới hạn controller và sàng lọc Cartesian vào `kinematics.py`. Giữ thuật toán và đơn vị gốc (m/rad; cấu hình chiều cao mm). `planning_context.py` quản lý đọc survey và ngữ cảnh registration/board; PickPlace và AdaptiveBoardTest gọi trực tiếp, không gọi PickPlace → BoardTest. Tương thích các tên import và tham số constructor cũ; app không còn truyền BoardTest cho PickPlace/PrecisionPreview/ReachabilitySurvey. `transit_planner.py` lập tuyến transit, probe khảo sát chuyển vào kinematics. `route_plan.py` sở hữu Leg/RoutePlan và thứ tự chu trình; adapter native/offline giữ cấu trúc JSON cũ. Executor chặn loại chặng preview không thực thi trước khi đọc thiết bị/phát lệnh; vẫn giữ điều kiện authority, review và các guard hiện tại. Không cấp authority mới; không thay calibration/config/tốc độ/driver; không chạy test khi startup. R03/R06 giảm, chưa đóng toàn bộ; B02/R05 và R01/T12 còn chặn.
E21: đối chiếu 60 anchor mã nguồn/tài liệu trên GitHub đều khớp; 12/12 test hợp đồng tuyến cô lập (Leg trích nguồn, pose_math khớp blob); kiểm thử updater trên thư mục giả lập đạt kiểm blob CRLF, từ chối blob sai, apply và rollback, từ chối rollback nếu file đã sửa. Chưa clone toàn tree do DNS terminal; preflight tại máy người dùng mới thực hiện compile toàn bộ file được biến đổi. Chưa full suite, Windows, app/robot thật. Bộ test bổ sung T05/T06 riêng, không thay ZIP dev hiện hành. Excel STALE. Không tự commit/push. Xem `docs/tracking/history/T05_06/README.md`.

## T07–T09 — partial candidate (05/12/2026)
Base GitHub main `c0db1168cfca4cc80408ac518d00e08deea17351` (T05+T06); last full accepted T02.
- T07: `robot_controller/safety_service.py` owns admission, device profile and reviewed-route structural/endpoints contract. Existing route provider remains required; no provider supplied, no promotion of preview. No guard removed.
- T08: `vision/service.py` stores raw camera frames independently of robot work_lock, copy-on-read and monotonic freshness. Busy path returns raw-only preview and suppresses game publishing; registered inference/calibration remain serialized. Not full independent registered recognition; G04/R04 remain open.
- T09: `hardware_cycle.py` owns `PickPlaceService` (legacy alias `HardwareCycle`); service API has no UI/game/test imports. Storage uses calibration_store.write_mapping. Game bridge optional local invalidation callback replaces obsolete `pp.board.clear()` (T06 no longer injects BoardTest). No automatic retry/Home added. Existing runtime still blocked if independent reviewed route provider absent.
- Operator update: piece diameter 36 mm (was 37), height 10 mm, TCP 175 mm at fingertips, reference plane 5.75 mm. Diagnostic finger box tip aligned to TCP; existing capsule proxy retained, not a validated envelope or physical motion permission. No configuration, calibration files, or actual motion parameters rewritten. T12/R01 remain blocked.
- Verification: package has local Git blob checks, anchored transforms, Python compile before writes, backups and rollback. No clone/full regression/Windows/real devices. Additional isolated tests supplied separately; not startup dependencies. Excel STALE. No commit/push.

## T07–T09 HF02 — held cylinder geometry (05/12/2026, candidate)
- Base: GitHub main `ba291735c61245dbf085c785028a13cd2ef2a6ee`; last fully accepted T02. User log E22: E4→E5→Home preview_ready, 7 J/L legs, diameter 36 mm; no motion/gripper commands. This confirms preview only, not full T07–T09.
- Operator declared 175 mm flange-to-fingertip TCP, upright cylinder diameter 36 mm, height 10 mm, nominal piece center at local [0,0,-5] mm (tool +Z down). `precision_model.py` replaces the incorrect default center at TCP with -height/2 and uses the exact enclosing AABB of a rotated cylinder. Pair distances remain conservative AABB diagnostics. Existing arm/tool capsule proxy and detailed jaw/body box estimates remain; no claim of validated geometry. `pick_place.py` records nominal geometry, alternative support-plane hypothesis, phase metadata, and the difference between taught Z and measured P1–P4 plane at source/destination. No automatic contact allowance, no margin reduction, no clipping negative gaps, no alteration of planner search or execution guards.
- E22: legacy proxy plane at 15.75 mm explains roughly -10 mm on four low-Z legs. Old centered held model reported -5.149/-5.205 mm; alternate hypothesis -0.167/-0.223 mm. Model discrepancy is not proof of safe physical clearance. P1–P4 and declared 5.75 mm disagree; strict profile remains historical; no occupancy snapshot in E22.
- Physical motion remains blocked by missing independent reviewed route provider, unvalidated geometry/scene and strict profile. No actual motion target, speed, Home, calibration or data file changed. G04/G05/G06/T12 and R01 remain open. No auto retry/Home.
- Local update checks base HEAD and Git blobs; compile before changes, rollback. Offline tests in separate supplement; see history/T07_09_HF02/test_result.log after application. Terminal DNS prevents clone; no full regression/Windows/robot. Full matching Development Assets not available (only supplements and older assets); Excel STALE. No commit/push.

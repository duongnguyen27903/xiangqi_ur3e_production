# SYSTEM_DESCRIPTION — Hệ thống Xiangqi UR3e

## 0. Phạm vi và phiên bản

- Nguồn chuẩn: [xiangqi_ur3e_production](https://github.com/duongnguyen27903/xiangqi_ur3e_production).
- Nền quan sát: `main`, `44db6325ba346a685d3f7ea495364de27bb3c3e2` (HF01 trên main, 05/12/2026); T03.04 dựa trên commit này, không dùng ZIP V7. Commit T02 đối chiếu: `27206b46c60dab9e6e8c384290ec768c32951b1a`.
- Mốc nghiệm thu: V8.1-T02-accepted; T03.01 và T03.02 được người dùng báo hoạt động bình thường (E11/E13). T03.03 có trên main, chưa nghiệm thu toàn T03; HF01 đã nghiệm thu preview E17, T03.04 candidate; xem mục 15.
- Mục đích tài liệu: mô tả hiện trạng từ góc nhìn hệ thống, dữ liệu và luồng gọi. Đường dẫn đích tương lai xem ARCHITECTURE.md; lộ trình xem ROADMAP.md; bằng chứng và trạng thái xem PROJECT_STATE.md và docs/tracking/.
- Căn cứ: các tài liệu trên GitHub tại commit nền, README.md, README_GAME_V7_33.md, source app.py, gripper_session.py, hardware_cycle.py, pick_place.py, supervised_game.py, script setup/startup, inventory runtime T02. Inventory là snapshot lịch sử; chưa kiểm tra toàn bộ tree hoặc mọi symbol/caller động tại HEAD. Không xác nhận giá trị hiệu chuẩn đang có chỉ từ README lịch sử.

## 1. Mục tiêu và phạm vi vận hành

Hệ thống kết nối bàn cờ tướng vật lý 90 giao điểm, một camera cố định, máy tính Windows, robot UR3e và tay gắp SUSGRIP với phần mềm chơi cờ. Mục tiêu đích là quan sát bàn, xác định nước đi hợp lệ, chuyển quân và xác minh kết quả. Hiện đã có các công cụ hiệu chuẩn/khảo sát, điều khiển thử có giám sát, xem trước quỹ đạo, giao diện game mô phỏng và cầu nối game thật. Gắp–đặt tự động chưa nghiệm thu: thiếu bộ cấp tuyến mang quân đã kiểm chứng (route authority). Không đồng nhất khả năng kết nối với quyền chuyển động.

## 2. Kiến trúc triển khai hiện tại

```mermaid
flowchart TD
    Camera[Camera cố định] --> WB[Python Gradio app.py :7860]
    WB --> Vision[ONNX + YOLO + FixedCamera]
    Vision --> Reg[Base registration / dữ liệu đo]
    WB --> Manual[Hiệu chuẩn / khảo sát / preview]
    WB <--> |WebSocket localhost| Node[Node Game Manager :3000]
    Browser[Dashboard trình duyệt] <--> Node
    WB --> Bridge[SupervisedGameBridge]
    Bridge --> Cycle[HardwareCycle]
    WB --> Cycle
    Cycle --> Gate{Authority + xác nhận + kiểm tra}
    Gate -->|Chỉ khi đủ điều kiện| Arm[UR3eDriver / RTDE]
    Gate -->|Chỉ khi đủ điều kiện| Grip[GripperSession / SUSGRIP]
    Manual --> Arm
    WB --> Grip
    Arm --> UR[UR3e]
    Grip --> SG[Tay gắp]
```

Sơ đồ biểu diễn luồng dữ liệu/phụ thuộc; các nhánh điều khiển thủ công vẫn có guard riêng. Không phải sơ đồ an toàn phần cứng. Hai tiến trình chính: Node quản lý game, Python quản lý camera và tác vụ thiết bị. Browser hiển thị và gửi yêu cầu, không cấp quyền tuyến. Không chạy `robot_controller/robot_client.py` cũ đồng thời vì có thể tranh vai trò robot. Hệ thống local tin cậy; không phải thiết kế xác thực cho mạng công cộng.

## 3. Bản đồ chức năng và module hiện tại

| ID | Trách nhiệm | File / nhóm file hiện có | Ranh giới hiện trạng |
|---|---|---|---|
| C01 | UR3e | `robot_controller/ur3e_driver.py`, `live_telemetry.py`, `ur3e_rtde_adapter.py` | RTDE, đọc trạng thái, TCP và giao tiếp; adapter cũ cần kiểm caller trước khi dọn |
| C02 | SUSGRIP | `robot_controller/gripper_session.py`, `susgrip_control/controller.py`, `rtu.py` | Phiên kết nối, giao thức, phản hồi; chưa tách driver sang layout đích |
| C03 | Tài nguyên | `app.py`, `gripper_session.py`, `hardware_cycle.py`, `supervised_game.py` | T02 dùng work_lock và gripper.lock; T03 candidate tập trung khóa/trạng thái phiên |
| C04 | Hiệu chuẩn | `vision/base_registration.py`, `fixed_camera.py`, `contact_reference.py`, `project_datum.py`, `robot_controller/hover_config.py`, `board_test.py` | Tọa độ tham chiếu, TCP, Home, mẫu gắp; còn nhiều nguồn dữ liệu |
| C05 | Hình học | `robot_controller/pose_math.py`, `board_geometry.py`, `precision_model.py`, `piece_spec.py` | Pose, hình học, mô hình va chạm chẩn đoán; không cấp quyền tuyến |
| C06 | Lập tuyến | `adaptive_motion.py`, `alternative_preview.py`, `offline_planner.py`, `precision_preview.py`, `reachability.py` (trong robot_controller) | Native IK và mô hình xấp xỉ; kết quả preview/khảo sát không phải tuyến được cấp quyền |
| C07 | Thực thi | `robot_controller/cartesian_motion.py`, `motion_cycle.py`, `motion_settings.py` | Lệnh và kiểm tra trạng thái trong workflow có guard; không tự đổi thông số vật lý |
| C08 | Kiểm tra/quyền tuyến | `robot_controller/hardware_cycle.py`, `cycle_preflight.py`, `grasp_verification.py`, `live_grasp_evidence.py` | Kiểm tra trước/sau, phản hồi; authority chưa được cung cấp trong nền đã mô tả |
| C09 | Camera và nhận dạng | `core/`, `vision/fixed_camera.py`, `temporal_stabilizer.py`, `yolo_detector.py`, `dashboard_camera.py` | Ảnh, 4 góc, 90 ô, YOLO, snapshot; camera còn chia sẻ work_lock |
| C10 | Gắp–đặt | `robot_controller/pick_place.py`, `hardware_cycle.py`, `cycle_preview.py` | Dạy mẫu, xem trước, chu trình có guard; chưa là service độc lập hoàn chỉnh |
| C11 | Game | `server/game_manager.js`, `server/server.js`, `robot_controller/supervised_game.py`, `game_cycle.py` | Node sở hữu trạng thái/lượt/revision; bridge xác nhận task, không tự chạy từ mạng |
| C12 | UI/entrypoint | `app.py`, `public/index.html`, `public/js/`, `ui/`, `server.js`, các BAT | Hai giao diện, composition root; app.py còn nhiều callback/điều phối |
| C13 | Test/công cụ | Development Assets ZIP riêng; `registration_hover.py`, `adaptive_board_test.py`, `adaptive_corner_test.py` (công cụ runtime) | Unit test không thuộc runtime; công cụ khảo sát/hiệu chuẩn có caller UI vẫn giữ |
| C14 | Dữ liệu | `config/`, `calibration_v7/`, `models/`, `onnx/`, `planner_data/`, `resources/` | Phân biệt cấu hình, số đo, báo cáo, tài nguyên; dữ liệu cũ không tự biến thành bằng chứng hiện hành |

Một số đường dẫn nhóm C05–C14 dựa trên inventory và tài liệu kiến trúc; chưa xác minh tất cả caller. ID Cxx không đổi khi chuyển file. File ID lịch sử xem inventory, không tái sử dụng tùy tiện.

## 4. Luồng camera, nhận diện và tọa độ

Camera duy nhất được chọn trên Workbench. `app.py` nhận frame, nhận diện bốn góc ONNX và lưới, chỉnh phối cảnh, phân loại các ô. FixedCamera quản lý khóa, drift và dữ liệu đo. YOLO dùng cùng ảnh, không mở camera thứ hai; dùng phép ánh xạ mặt trên quân để đối chiếu nhận diện. Quy ước 10 hàng x 9 cột, A0..J8, game dùng (r,c) tương ứng; không đảo theo bên chơi. Cần phân biệt pixel, giao điểm bàn, tọa độ tham chiếu trong Base, pose TCP và pose gắp đã dạy; các đơn vị m/rad, mm và px không được trộn.

Khóa camera và registration liên hệ hệ tọa độ ảnh với robot. Công cụ đọc pose, ghép 90 điểm, ghi kiểm chứng mặt bàn/mặt trên và xuất dữ liệu phục vụ xem trước. Chất lượng nhận diện hoặc kiểm chứng tọa độ không chứng minh an toàn quỹ đạo. Sau thay đổi bố trí, dữ liệu phải được đối chiếu lại đúng quy trình. Frame cũ/che khuất và UNKNOWN phải bị xử lý theo điều kiện hiện tại, không tự coi là snapshot hợp lệ. T08 sẽ xem xét khóa riêng và độ mới dữ liệu; chưa thực hiện.

## 5. Luồng điều khiển và khảo sát thủ công

- L05: UI gọi RegistrationHover/corner/board workflows; driver UR3e, pose_math, cartesian_motion, hover_config, hover_route, motion_settings là lõi được tách ở T02. Công cụ có tên test vẫn có thể là tính năng kỹ thuật runtime.
- Khảo sát reachability dùng truy vấn IK, không đồng nghĩa đã chạy thử chuyển động ở mọi pose. Kết quả là báo cáo khảo sát, không là quyền vận hành.
- Corner/grid có kế hoạch và xác nhận riêng. `app.py` kiểm tra game reserved/publishing và `gripper.blocks_arm()` trước thực thi theo code hiện tại. Giữ nguyên tuyến, Home và giới hạn đang có.
- GripperSession kết nối/inspect, lệnh move được xác nhận và kiểm tra stationary đối với hardware; khi không rõ phản hồi không tự retry. Phiên thật đang kết nối hoặc uncertain chặn các thao tác arm độc lập. Ngắt phiên thật chỉ sau xác nhận rỗng, ready và stationary; không coi disconnect/process exit là dừng an toàn.
- L03: PickPlace.teach ghi mẫu gắp/đặt cùng registration, TCP, profile thiết bị; PickPlace.preview dùng planner native/proxy/alternate để xem trước. Preview không phát lệnh chuyển động và không được promote thành authority. Điều kiện preview hiện còn chặn khi phiên tay gắp thật kết nối; R05/T03/T06.

## 6. Chu trình gắp–đặt và game

L01: UI manual -> `HardwareCycle.run` -> kiểm tra xác nhận, publishing, authority, context, mẫu gắp, thiết bị, Home -> chỉ khi tất cả điều kiện hợp lệ mới gọi các bước thực thi. Route provider phải cấp tuyến độc lập đã kiểm chứng và xác minh môi trường/đầu cuối/phản hồi. Hiện thiếu provider này; không tạo thay bằng JSON xem trước hoặc cờ UI. Lỗi/hủy không tự Home, mở/đóng tay gắp hoặc chạy lại. Nhật ký chu trình lưu theo cycle_id.

L02: Camera -> ONNX đồng thuận + YOLO -> `BOARD_SNAPSHOT` -> Node Game Manager. Node quản lý luật cờ, AI, revision, beforeBoard/expectedBoard và taskId. Bridge local nhận task, hiển thị cho xác nhận cục bộ; kiểm tra state, taskId, bàn mới và quyền phiên rồi mới gọi cùng HardwareCycle. ARM chỉ là quyền phiên game, không phải lệnh chuyển động. Khi có ACK hoàn thành thật, Node vẫn cần ảnh sau ACK khớp toàn bàn trước commit nước đi. Không tự chạy từ WebSocket. Chế độ ăn quân hiện cần hỗ trợ lấy quân bị ăn; chưa có tuyến khay tự động được nghiệm thu. Mất kết nối/hủy/lỗi phải được xử lý bằng cơ chế hiện có; dừng phần mềm không phải E-stop.

## 7. Tài nguyên, trạng thái và dữ liệu lưu

| Nguồn | Vai trò | Lưu ý |
|---|---|---|
| `config/camera1_fixed.yaml` | Cấu hình camera, ngưỡng, intrinsics | Không tự đổi ngưỡng hay giả lập dữ liệu đo |
| `config/ur3e_real.yaml`, `board_test.yaml`, `a0_commissioning.yaml`, `project_datum.json` | Thông số robot/công cụ và workflow | Không thay TCP, tốc độ, Home, datum, cờ an toàn theo suy đoán |
| `config/grasp_profile_defaults.json`, `gripper_ui_presets.json`, `susgrip_firmware_2_4_6.json` | Profile/preset/tài liệu firmware | Không mặc định profile khớp thiết bị thực |
| `calibration_v7/board_session.json`, `base_registration/` | Camera lock, registration và bảng 90 điểm | Kiểm tra ID và bối cảnh hiện tại |
| `calibration_v7/board_test/`, `reachability/`, `pick_place/` | Kết quả kỹ thuật, mẫu dạy, preview, báo cáo | Phân biệt mẫu hiện hành, dữ liệu lịch sử và kết quả chẩn đoán |
| `models/`, `onnx/`, `models_manifest.json` | Model và SHA chuẩn | Setup chuẩn bị model, không dùng model thay thế tùy ý |
| `resources/simulation_examples/`, `planner_data/` | Ví dụ mô phỏng, dữ liệu tham chiếu | Không cấp quyền chuyển động |
| `.env`, `robot_controller/.env.robot` | Cấu hình kết nối local | Không sao chép secret vào tài liệu/commit; cần rà soát quyền repo |

Giữ nguyên dữ liệu người dùng. Không tự sửa ID để làm kiểm thử đạt. Trạng thái game giữ ở Node; dữ liệu nhận diện và trạng thái thiết bị nằm trong tiến trình Python. T02 có `work_lock` quanh nhiều tác vụ kể cả camera, thêm RLock riêng của gripper; game có khóa và cờ reserved/active/pending/cancel. Chưa chứng minh độc quyền nhiều process.

## 8. Setup, startup và bộ kiểm thử

Windows: `setup_once.bat` chuẩn bị Python 3.12 x64, dependencies Python, npm, model, cấu hình còn thiếu. `run_all.bat` chỉ kiểm tra tài nguyên khởi động rồi mở Node và Gradio; `start_all.bat` tên tương thích. `start_server.bat` / `start_vision.bat` là launcher riêng. Dashboard localhost:3000, Workbench localhost:7860. Không chạy unit test lúc setup/startup. D09: bộ test, mock/fixture/runner đặt trong Development Assets của Project, không đưa vào production. Không chạy test phần cứng từ quy trình phát triển.

## 9. Hiện trạng nghiệm thu và giới hạn

T01/T02 đạt phạm vi: người dùng xác nhận khởi động, nhận diện, khóa tọa độ, test tay gắp và khảo sát. T02 có 6 module tách; 11 -> 0 import A0 runtime theo báo cáo lịch sử. 299/320 test đạt, 21 lỗi đã có ở baseline (5 failures + 16 errors); không phải kết quả mới của HEAD. Cảnh báo Gradio và tiêu đề cũ chuyển T11. R01 (authority), R04 (khóa camera/robot), R05 (chặn phiên tay gắp), R07 (ID cấu hình), các vấn đề còn lại xem issues.md. T12 vẫn chặn; chưa có chứng cứ nghiệm thu toàn chu trình vật lý. Không diễn giải kết quả mock thành bảo đảm an toàn.

## 10. Delta T03 bước 1 (đã có trên main)

`app.py` tạo một ResourceManager và dùng `device_resources.work_lock` thay RLock riêng, truyền manager vào GripperSession. `robot_controller/resource_manager.py` mới giữ trạng thái config/uncertain, một chủ phiên và khóa RLock; GripperSession còn giữ driver, kiểm tra vật lý và lệnh. `work_lock` và `gripper.lock` dùng cùng một RLock; caller lồng cùng thread vẫn hoạt động về mặt cơ chế khóa. Không gỡ blocks_arm, stationary, confirmation, authority, game reservation; không tách camera; không cấp quyền độc lập nhiều process. Kiểm thử cô lập 13/13, chưa full suite/Windows/thiết bị. T03.01 đã có trên main tại 66b6a37; người dùng xác nhận các thành phần vẫn hoạt động ổn. T03 toàn bộ vẫn đang làm. Xem T03_01_REPORT.md trong gói hoặc `docs/tracking/history/T03_01/README.md` sau khi áp.

## 11. Quy tắc duy trì tài liệu sống

Mỗi nhiệm vụ đọc tài liệu này và GitHub source tại commit xác định, sau đó cập nhật cùng thay đổi code: phiên bản/commit nền, kiến trúc hiện trạng, nhóm module và đường dẫn, caller/callee, luồng dữ liệu, trạng thái/ownership, giao thức, cấu hình, quy trình chạy, điều kiện chặn, test và giới hạn. Nếu chức năng không đổi, ghi rõ đã rà soát và không đổi; không viết kiến trúc dự kiến như đã triển khai. Thay đổi lớn cần cập nhật sơ đồ và liên kết ID C/R/G/E tương ứng; tên file cũ phải được sửa khi di chuyển. Đối chiếu PROJECT_STATE, ROADMAP, ARCHITECTURE, CHANGELOG và tracker, không xóa lịch sử nghiệm thu. Nếu chưa kiểm chứng toàn bộ tree/caller hoặc chưa đồng bộ Excel, ghi rõ. Chỉ cập nhật trạng thái accepted khi có nghiệm thu; không tự commit/push, không theo dõi nền giữa các phiên chat.

## 12. Delta T03.02 (đã có trên main, E13)

C03: `GripperState` thêm `command_pending`, không thêm module. ResourceManager chỉ bắt đầu lệnh khi phiên hardware đã đăng ký và không uncertain; chỉ acknowledge khi có lệnh pending, và mark_uncertain kết thúc pending nhưng vẫn giữ chặn. `GripperSession` kết nối/đọc vẫn read-only; move giữ xác nhận/kiểm tra stationary/firmware/Normal/Ready, kiểm lại phản hồi và tạo report trước acknowledge. Nếu cleanup kết nối, disconnect hoặc close thất bại, hoặc không xác minh được phản hồi sau lệnh, giữ uncertain và không tự gửi lại lệnh. Close không xác minh phiên thật không cấp lại quyền arm trong cùng tiến trình. Ngắt có xác nhận theo workflow hiện hành mới trả quyền. Trạng thái là in-process (không xuyên restart), không phải safety-rated interlock hay kiểm chứng đang giữ quân. Khi không thể kiểm tra thiết bị, giữ chặn; không tự reset/khởi động lại để bỏ chặn.

C02 driver SUSGRIP, C01 UR3eDriver, C07 executor, C08 authority và C09 camera không đổi. `app.py`, `HardwareCycle`, `SupervisedGameBridge` giữ caller/lock và các điều kiện manual/game hiện có; R04/R05/B02/B05 chưa đóng. PickPlace.preview, PrecisionPreview.plan và Reachability.run đều mở RTDEControl để truy vấn, vì vậy chưa coi preview là RTDEReceive thuần túy; không gỡ guard khi chưa có chứng minh thay thế. Camera vẫn chia sẻ work_lock. Không đổi giao thức, cấu hình vật lý, mapping, setup/startup hoặc UI.

E11: người dùng báo T03.01 hoạt động ổn. E12: 13 test bước 1 chạy lại trên nền, 23/23 trên candidate bằng fake driver + stub import; chưa full suite/Windows/thiết bị, chưa đạt toàn bộ G04, T12 chặn. Báo cáo chi tiết `docs/tracking/history/T03_02/README.md`. Workbook T02 là snapshot STALE. Gói cập nhật dùng lại update.bat, _update/ tạm; GitHub chỉ nhận source/docs sau kiểm tra, không đưa _update/ hay bộ test riêng.

## 13. Delta T03.03 (candidate trên nền d80d341c792e64f118d9597febeae04964d43e16)

T03.02 đã có trên main; E13 người dùng báo phần mềm vẫn chạy bình thường. T03.03: sáu callback native preview/khảo sát trong app.py kiểm tra game reserved dưới work_lock; SupervisedGameBridge từ chối ARM khi work_lock bận thay vì chờ trên luồng nhận WebSocket, kiểm tra socket hiện hành trước/sau blockers. Không đổi driver, chuyển động, xác nhận vật lý, authority, camera hay thông số. Không thêm checkbox. Khóa vẫn trong một process. Các thao tác dữ liệu thuần túy vẫn giữ luồng hiện có; không thay xác nhận vì chưa đủ căn cứ vật lý. E14 xem history/T03_03/. Kiến trúc C01–C14, luồng camera, game, hiệu chuẩn và startup không đổi ngoài hai file trên. T03 chưa hoàn tất; T12 chặn; Excel STALE.

E14: 35/35 test T03 đạt trên candidate (23 cũ + 12 mới); baseline có 10 failure assertions gồm 4 test ARM và 6 subtest callback. Bridge full module khớp blob; app chỉ kiểm thử 6 function trích từ GitHub, không phải full app. Không kết nối thiết bị.

## 14. Delta HF01 (candidate trên 58f9265)
HF01/R16: thêm `calibration_identity.py` (stdlib thuần, không import UI/driver/planner). Tập trung digest/fingerprint, camera profile và lock ID, registration ID legacy, scoped IDs và kiểm tra hồ sơ. BaseRegistration vẫn tạo registration_id cũ, thêm calibration_ids vào bảng và trả cho cell/move/piece_preview. App và hover_config dùng cùng camera_profile_id; FixedCamera dùng new_camera_lock_id; AdaptiveCornerTest/RegistrationHover gọi digest từ module chung; cycle_preview giữ alias digest tương thích. PickPlace.load vẫn strict đối với chu trình thật; load_preview dùng định danh scoped hoặc backup binding + bảng 90 ô cùng nguồn, không ghi lại taught.json. Mẫu dạy mới lưu calibration_ids. Preview, review và simulation cùng dùng view tạm, có provenance và cảnh báo; audit ràng buộc digest/marker; dữ liệu tạm bị từ chối khi lưu ngược vào taught.json. Không đổi logic lập tuyến/chuyển động, thông số, config, dữ liệu đo, quyền game, guards hoặc authority. Các consumer survey, board/corner test, offline/native planner, snapshot, hardware/game, live evidence giữ kiểm tra registration_id legacy; việc chuyển từng consumer sang scope phù hợp tiếp tục ở T04/T06/T08/T09. Không coi hotfix đã chuyển toàn bộ hệ thống.

E15: GitHub tại 58f9265, taught.json có ID 71b8d5eb..., hai mẫu E4; bảng hiện tại 94b8b42a...; bảng backup và binding backup có đúng ID gốc, 90/90 TCP và các trường vật lý (mapping, measured poses, grid transform, settings, orientation, measured contact, project datum) trùng. Hai ID tái tạo chính xác bằng công thức legacy từ binding cũ/mới. Khác lock_id và một góc ảnh. IP/TCP cấu hình khớp trên GitHub. R16 có từ T02; không chứng minh bố trí vật lý hiện tại.
E16: 30/30 test cô lập (18 tương thích lịch sử, 12 scope) trên module mới thật và các hàm PickPlace.load/load_preview, cycle_preview.audit, cycle_preflight.review trích từ GitHub. Dùng fake/mock, không import app đầy đủ hoặc chạy planner/robot. 30 test đều đạt. Rà soát từ khóa ID/hash trên 66 file Python/JavaScript, xác minh anchor trên 9 file Python và 3 tài liệu sửa nội dung. Test updater trên thư mục giả lập: preflight/apply/rollback/từ chối file đổi đều đạt; BAT khớp GitHub sau CRLF→LF, chưa chạy trên Windows. Chưa full suite, chưa kiểm chứng full app, Windows hoặc phần cứng. Terminal GitHub DNS không truy cập clone; connector đọc được nguồn và kiểm anchor/hash. Workbook T02 STALE. Không tự commit/push; T03.03/HF01 chờ nghiệm thu; T12 vẫn chặn.

## D12 — Định danh hiệu chuẩn và ưu tiên tích hợp
Theo yêu cầu người dùng 05/12/2026: kiến trúc hóa module theo trách nhiệm; ưu tiên cao nhất là chu trình gắp–đặt thật độc lập, chưa cần hoàn thiện toàn game/UI trước. Ghi mọi lỗi vào tracking; lỗi chặn đường tới chu trình thật ưu tiên P0 và có thể hotfix phần nhỏ của ticket sau, còn lại theo roadmap. Không bỏ qua xác minh thiết bị và ứng dụng.
- Một module độc lập `calibration_identity.py` quản lý mọi thuật toán định danh hiệu chuẩn đã rà soát. Dùng SHA-256 JSON chuẩn hóa, namespace/version theo phạm vi. Giữ thuật toán legacy tương thích cho dữ liệu cũ (compact digest; camera intrinsics dùng encoding cũ có khoảng trắng); UUID lock chỉ là phiên, không là hình học.
- Phân tách board_id (mapping, nguồn đo, 90 TCP, mặt tiếp xúc, datum), camera_id (phiên khóa và góc ảnh), camera_profile_id/camera_context_id (intrinsics, kích thước và nguồn ảnh), robot_id (endpoint cấu hình, không phải serial thật), tool_id (TCP cấu hình), grasp_id (board, robot, TCP, profile device, mẫu). Các ID chỉ biểu thị dữ liệu, không xác minh vật lý.
- Consumer phải chọn scope đúng; không tự hash lại ở UI/driver. Migrate theo từng consumer và schema; giữ ID kết hợp legacy đối với ảnh, snapshot, tuyến đã review, khảo sát, game và thực thi thật đến khi xác minh hợp đồng thay thế. Không dùng board_id để bỏ kiểm freshness hoặc biến preview thành authority. Hồ sơ cũ chỉ tái sử dụng cho preview với đầy đủ bằng chứng; không sửa file gốc hay tự cấp phép chạy thật.

## 15. Delta T03.04 (candidate)
T03.04 trên nền `44db6325ba346a685d3f7ea495364de27bb3c3e2`: `resource_manager.py` thêm GameState immutable và token local; game admission under work_lock, revoke/finish dùng khóa trạng thái ngắn. `supervised_game.py` đọc armed/active từ manager, bỏ stale socket, cleanup pending khi mất gửi, giữ active khi hủy, đảm bảo cleanup khi reset_vision lỗi. `app.py` truyền cùng manager cho GripperSession/HardwareCycle/Bridge. `hardware_cycle.py` kiểm tra quyền trước preflight và mỗi phase, chuyển token nội bộ xuống `gripper_session.py`; connect/disconnect/move thủ công từ chối khi game reserved. Không đổi route, driver, cấu hình/hiệu chuẩn, HF01 strict load hoặc điều kiện motion. `server/game_manager.js` kết thúc ván hardware thông thường dùng DISARM handshake, giữ FINISHED khi ACK/readiness/ARM đến muộn; không gửi motion. Chưa hoàn tất G04, R04/R05/B02/B05; camera vẫn work_lock, chưa nghiệm thu phần cứng hoặc tích hợp full server/UI.

## D13 — Quyền điều phối theo phiên game (T03.04)
Game Server chỉ quản lý luật/lượt/match và yêu cầu gắp–đặt, không sở hữu driver RTDE/Modbus hoặc route authority. Match hardware xin quyền độc quyền cặp UR3e + SUSGRIP qua ARM/ACK hiện có; match simulation không xin quyền thiết bị thật. Python ResourceManager là nguồn trạng thái game armed/active; mỗi bridge có một token nội bộ, không gửi qua mạng. Kết nối vật lý, quyền game và quyền thực thi tuyến là ba trách nhiệm riêng. Một cycle được xác nhận cục bộ, task/revision/snapshot hợp lệ và có authority độc lập mới được thực thi. Kết thúc match thông thường yêu cầu DISARM và chờ ACK; cancel/mất WS thu hồi quyền cấp task mới nhưng không nhả reservation khi cycle còn đang thực thi. Không coi ACK là robot dừng an toàn, không tự ngắt gripper, retry hoặc Home. Guard gripper.uncertain/blocks_arm, stationary, TCP, confirmed/publishing và authority vẫn giữ. Đọc trạng thái vẫn được phép theo khóa hiện có. Camera lock tách riêng tại T08; B02 (chặn arm độc lập khi kết nối gripper thật) chưa thay, cần đánh giá tại T06/T07/T09. In-process only; không kiểm soát process ngoài hoặc Pendant. Chưa có recovery latch tổng quát xuyên process, không tuyên bố trạng thái vật lý an toàn chỉ vì software reservation đã nhả. D12 vẫn ưu tiên chu trình gắp–đặt độc lập.

Luồng: server ARM -> bridge blockers + work_lock -> ResourceManager.arm_game -> ROBOT_ARMED; local xác nhận task -> begin_game_cycle -> HardwareCycle -> driver/gripper; FINISHED -> DISARM -> revoke_game (active vẫn giữ nếu đang chạy) -> ACK khi không còn lời gọi cycle. Manual cycle dùng game_owner=None và không được vào nếu reserved; read-only status vẫn đọc theo khóa hiện tại. Không thay đổi setup/startup, hình học, dữ liệu đo, calibration identity hoặc WebSocket schema.

E17: người dùng gửi log HF01 `preview_ready` E4→E5→Home, 7 chặng, historical_geometry_preview_only, không có motion/gripper command. HF01 đạt chức năng xem trước với dữ liệu hiện tại; không nghiệm thu T03.03 toàn bộ, G03/T04 hoặc T12. R16 giải quyết trong phạm vi preview; strict profile và route authority vẫn là blocker thật.
E18: 53/53 Python T03 cô lập (35 cũ + 18 mới), 8/8 Node trên 3 method finishGame/disarmHardware/handleRobotDisarmed trích từ GitHub. 4 module Python đầy đủ khớp blob nền, sửa bằng anchor; 6 callback app trích nguồn HEAD chạy test cũ. Test không gọi thiết bị; phụ thuộc được stub/fake, Node không chạy server thật. Terminal GitHub DNS không clone được, connector đọc được; chưa full regression, full JS/UI/app integration, Windows hoặc robot. Workbook T02 STALE. Không tự commit/push.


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

## HF03 — phase diagnostics and native candidate handoff (05/12/2026, partial candidate)
- Base GitHub main `20b9d62524c9519d4af7b9fd384467cbb9e8746b` (HF02); last fully accepted T02 (`27206b46c60dab9e6e8c384290ec768c32951b1a`). HF02 user preview: 7 J/L, lift/place gaps -0.137/-0.187 mm vs -5.149/-5.205 mm before HF02. No commands. Nominal 5.75 mm vs taught P1–P4 differences -0.741/-0.746 mm at work endpoints remain unresolved.
- C05/C08: `PrecisionModel.diagnose` logs minimum sample, contact endpoint sample, other-sample minimum and nonpositive indices; no sample exempted, no change to existing margin or planner geometry/pose. `PickPlace` passes phase endpoint to diagnostics. Existing UI audit still blocks low-Z and missing evidence; this is localization, not physical clearance validation.
- C06/C08/C10: `RouteCandidate` in `route_plan.py` stores immutable native targets and source/destination/registration/taught/snapshot identities. `PickPlace.plan_candidate` shares native planner with preview, requires strict current profile and supplied scene, returns candidate+diagnostic log, rejects preview-only alternate paths. Snapshot identity is not freshness. `SafetyService.prepare_route` supports independent reviewer `prepare_candidate` and exact target comparison; legacy `prepare` remains. `PickPlaceService.run(candidate=...)` is an internal optional handoff, not wired into UI/game. Callback explicit rejection now blocks/stops. No bundled physical reviewer, no bypass of confirmed/publishing/gripper guard, no auto-retry/Home; no motion or calibration config changed.
- Remaining: actual physical contact/scene/tool review, strict teaching, provider implementation and registered vision independence. T07–T09 partial candidate; T12/R01 remain blocked. No full runtime regression/Windows/robot test, no commit/push. Separate focused tests; full matching Development Assets unavailable (only supplements/older assets). Excel STALE. See history/T07_09_HF03/test_result.log.

- Installer correction: the original HF03 manifest contained a truncated supervised_game.py SHA-1 (36 characters). Corrected to the exact 40-character GitHub blob; validation remains strict. No runtime source delta from HF03. Installer regression checks are offline only.

## HF04 — independent work-height and phase geometry (05/12/2026, partial candidate)
- Base main `f572dad1dd85a26a69ee50b14ea56e92c0e8e55f` (HF03); last fully accepted T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`.
- Operator clarified 5.75 mm is a chosen working TCP reference; P1–P4 are approach observations with clearance, not verified physical surface. Operator reported 4.8 mm without alarm and requested it as minimum application TCP Z. No claim that absence of alarm proves clearance. Physical surface remains unknown. Existing persisted datum/calibration/config/poses and IDs unchanged to preserve compatibility; new work_height.py defines interpretation and height-only checks.
- C05/C08: independent phase_geometry.py uses existing PrecisionModel for actual jaw state and held/placed obstacles, compares nominal work-plane and hypothetical support at 4.8 mm (not validated); checks open fingers against source without exemption, logs alternate grasp offset and release opening. Legacy transit proxy retained as reference, no reduction of execution checks. Nominal FK samples and Cartesian endpoints reported separately; not continuous clearance proof. No jaw sweep validation.
- C06/C08/C10: strict native candidate checks TCP target/sample floor; PickPlaceService checks taught and reviewed Cartesian endpoints and initial actual pose; optional pose_check in motion_cycle.execute monitors feedback during existing supervised cycle. Default callers unchanged; existing stop-on-fault, independent reviewer, device and resource checks retained. Software sampling is not a safety-rated limit, can overshoot before stop. No automatic retry/Home or enabling motion from preview. UI audit reports height separately, does not grant permission. External commissioned provider still absent; T12/R01 and strict profile/scene validation remain blocked.
- E24: focused offline tests and replay, see history/T07_09_HF04/test_result.log. No full matching Development Assets, full runtime/Windows or real hardware validation. Excel STALE. No commit/push.

## HF05 — upright supported piece and zero-contact diagnostics (05/12/2026, partial candidate)
- Base main `1916dd7fe161c01c9b7a7db6d9f95327836efc56` (HF04); last fully accepted T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`. User clarified resting piece is upright, support contact at zero is expected. HF04 log: all 7 height checks passed, 173 samples, lowest nominal TCP 5.681176 mm; no motion.
- C05/C08: preserve upright source cylinder by transforming center AND orientation into the grasp frame. Compare commanded endpoint against nominal FK independently. Only exact zero within floating-point roundoff of held/table at lift start or placement end is expected support contact, not a positive-margin requirement. Negative values and every other pair remain visible; no blanket endpoint exemption or penetration tolerance. 4.8 mm remains a hypothetical support plane and application TCP minimum, not measured physical surface. Working-plane comparisons remain reference only; the incorrect TCP-aligned carried model is no longer evaluated in the active pick/place or phase path. Legacy API remains for other consumers. C06/C10: preview passes source joint solution, UI separates diagnostic findings from readiness, combined blockers retained for existing consumers. No runtime authority or device/route guard changed; no calibration, target, TCP, speed or Home changed. T12/R01, scene, strict profile and actual geometry/provider remain open.
- E25: focused offline geometry tests and HF04 log replay; see history/T07_09_HF05/test_result.log. Full matching Development Assets not available; no full regression, Windows or robot validation. Excel STALE. No commit/push.

## HF06 — explicit release height and cycle positioning tolerance (05/12/2026, partial candidate)
- Base main `2ffd97b6c6e05bbc6ef696a1c2166bb053de190b` (HF05); last fully accepted T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`.
- Operator requested +1 mm release height and 1 mm positioning tolerance. `work_height.py` owns explicit release offset, position tolerance and presentation-only near-zero formatting. `PickPlace.targets()` is shared by preview, native candidate and PickPlaceService; applies +1 mm once to destination Z, leaves taught poses, pick Z, orientation, XY, transit, TCP and Home unchanged. Actual drop height depends on grasp and physical surface; not claimed to be measured 1 mm. Existing provider must review the new endpoints; stale routes remain rejected.
- `motion_cycle.execute` gains optional arrival predicate, used only by supervised PickPlaceService (1 mm Euclidean position tolerance; existing 1 degree orientation). Default consumers retain 2 mm. Keep 4.8 mm TCP minimum, controller interlocks, exact route/candidate and device/ownership guards, independent grasp/release/board verification, stop/no retry. Positive 0–1 mm displays near zero; for the intended held/table endpoint only, positive gaps up to 1 mm are treated as near support, with raw values retained. All other pair thresholds and negative diagnostics remain unchanged. No validated provider, no new authority, no bypass of historical profile or missing scene. T12/R01 still blocked. The requested complete independent physical execution is not delivered in this patch.
- E26: focused offline tests only, no new native IK results, no Windows/robot/full runtime regression. Matching complete Development Assets unavailable (HF05 supplement available only); Excel STALE. No commit/push. See history/T07_09_HF06/test_result.log.

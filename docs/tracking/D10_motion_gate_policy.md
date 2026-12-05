# D10 — Quy tắc rà soát điều kiện chặn vận hành

Ngày: 2026-12-05 | Liên quan: T03, T04, T06, T07, T08, T09, T12 | Trạng thái: ghi nhận yêu cầu, chờ rà soát/triển khai.

Yêu cầu A Đông: loại bỏ điều kiện chặn tự đặt không có căn cứ từ thiết bị hoặc nhà sản xuất. Setup chỉ cài đặt/cấu hình; test do bên phát triển quản lý riêng (D09).

Nguyên tắc triển khai: giữ chức năng an toàn của thiết bị, các điều kiện có căn cứ từ đánh giá rủi ro ứng dụng, và tính hợp lệ của tác vụ; bỏ điều kiện chỉ phục vụ kiểm thử, báo cáo, trạng thái UI hoặc quy trình cũ khi không còn cần thiết. Không coi cờ phần mềm là chức năng an toàn được chứng nhận. Không tự động cấp phép chuyển động chỉ vì robot READY. Điều kiện chưa rõ căn cứ giữ nguyên cho đến khi được đánh giá.

| ID | Vị trí | Xử lý dự kiến | Ticket |
|---|---|---|---|
| B01 | setup_once.bat, run_all.bat | Không chạy test/đòi fixture; đã tách trong T02 | T02/D09 |
| B02 | gripper_session.py:blocks_arm; pick_place.py:preview | Tách kết nối khỏi quyền sở hữu thiết bị; thay khóa blanket bằng cơ chế điều phối có xác minh; chưa sửa | T03 |
| B03 | supervised_game.py:blockers; config/ur3e_real.yaml | Rà soát cờ enable_motion, tcp_payload_verified, collision_review_verified; thay kiểm tra trùng lặp bằng dữ liệu và kiểm tra có căn cứ, không bỏ xác minh vật lý | T04/T07 |
| B04 | hardware_cycle.py:run; supervised_game.py:blockers | Loại khung nhà cung cấp chưa triển khai; giữ các kiểm tra và yêu cầu tuyến thực được xác minh. Không nối preview trực tiếp sang executor | T06/T07/T12 |
| B05 | hardware_cycle.py:run; gripper_session.py:move | Rà soát confirmed/publishing để phân tách quyền tác vụ khỏi trạng thái UI/game, giữ xác nhận cần thiết và loại trừ lệnh đồng thời | T03/T09 |
| B06 | supervised_game.py:blockers | Rà soát live_camera_check, top_check_complete, ngưỡng 3 mm và các điểm kiểm tra; dùng dữ liệu hiệu chuẩn hiện hành và yêu cầu chính xác phù hợp tác vụ, không đòi chạy test UI trước mỗi lần | T04/T08 |
| B07 | hardware_cycle.py:device_check, ur3e_driver.py, motion_cycle.py | Giữ kiểm tra trạng thái thiết bị, stop/fault, điều kiện quỹ đạo, xác minh đầu cuối và phản hồi tay gắp; kiểm tra căn cứ từng ngưỡng | T07/T12 |
| B08 | hardware_cycle.py:run | Home là tiền điều kiện của tuyến hiện tại. Chỉ thay nếu có chiến lược xuất phát khác đã được xác minh; không bỏ kiểm tra hiện trạng | T06/T07 |

Nguồn nhà sản xuất: https://www.universal-robots.com/insights/faq/ ; https://www.universal-robots.com/manuals/EN/HTML/SW5_20/Content/prod-joint_replace/e-series/intended_use.htm ; https://www.universal-robots.com/manuals/EN/HTML/SW5_25_1/Content/prod-usr-man/complianceUR12e/H_g5_sections/safety_g5/risk_assessment.htm (hướng dẫn chung về trách nhiệm tích hợp; chưa đối chiếu đầy đủ phiên bản firmware thực tế của UR3e/SUSGRIP).

D10 là phụ lục tracking, chưa đồng bộ vào workbook. Không thay đổi code điều khiển chuyển động theo D10 trong bản T02. Gói runtime chưa vận hành được gắp–đặt thật vì thiếu route authority. Chưa nghiệm thu phần cứng.

## Rà soát T03.02 (66b6a37)
B02: `PickPlace.preview`, `PrecisionPreview.plan` và `Reachability.run` mở RTDEControl, không chỉ RTDEReceive. Chưa đủ căn cứ để gỡ điều kiện chặn phiên thật hoặc chuẩn hóa mọi trường hợp; giữ guard, tiếp tục T03/T06/T07. B05: quyền game/manual vẫn dùng reserved, publishing và work_lock; camera dùng cùng khóa. Không bỏ xác nhận. T03.02 chỉ xử lý lỗi phiên và acknowledgement, không mở rộng quyền chuyển động. E12 kiểm thử mock, không phải chứng nhận an toàn.

## D10 — làm rõ căn cứ điều kiện chặn (T03.03)
Theo yêu cầu người dùng 05/12/2026, không tự đặt điều kiện thủ tục hoặc trình bày điều kiện dự án như yêu cầu hãng. Phân loại từng guard: (1) yêu cầu thiết bị/nhà sản xuất, ghi model, firmware, tài liệu và mục; (2) yêu cầu đánh giá rủi ro ứng dụng do người tích hợp xác minh; (3) bất biến phần mềm (quyền sở hữu, tính nhất quán, không lệnh đồng thời), ghi caller và test; (4) thủ tục UI, bỏ/gộp khi chứng minh không ảnh hưởng 1–3. Chưa rõ căn cứ: đánh dấu chưa xác minh, không gỡ bảo vệ có thể ảnh hưởng chuyển động khi chưa có đánh giá. Không thêm điều kiện nghiệm thu vô căn cứ. Universal Robots yêu cầu trách nhiệm đánh giá rủi ro hệ tích hợp: https://www.universal-robots.com/manuals/EN/HTML/SW10_10/Content/prod-usr-man/complianceUR3e/H_g5_sections/safety_g5/integrat_valid.htm ; https://www.universal-robots.com/articles/ur/safety/safety-faq/ . Chưa xác minh phiên bản PolyScope/SUSGRIP tại lab. Không dùng tài liệu chung để suy diễn ngưỡng cụ thể.

B05: native planning mở RTDEControl; kiểm game reservation là bất biến software, không phải yêu cầu firmware. Không loại bỏ xác nhận vật lý hoặc authority. B02 chưa giải quyết.

## HF01 — R16
Kiểm tra ID là bất biến dữ liệu phần mềm, không phải yêu cầu firmware. Tách scope và cho phép view lịch sử chỉ xem trước với bằng chứng đầy đủ. Giữ strict load cho HardwareCycle, SupervisedGameBridge, live_grasp_evidence và feedback thật. Không mở rộng motion authority hoặc gỡ B02/B05.

## T03.04
D13: quyền sở hữu game/active là bất biến phần mềm, không phải yêu cầu firmware hay interlock. Giữ xác nhận vật lý, blocks_arm, uncertain, stationary, publishing và authority; không thay ngưỡng. Không thêm cờ UI. B02 chưa giải quyết, T08 camera lock còn mở.

## T09.02 HF01 — explicit calibration reuse (candidate; base ea67c9f654fa8063182cda1b71ea7101704ac1f2)
- C04/C10/R16: user reports strict registration_id mismatch and states physical board unchanged. Separate exact historical identity verification from preview construction. Explicit operator reuse action in teaching panel requires confirmed unchanged physical setup and valid existing pick/place samples; scoped ID or original archived pair must establish identical physical geometry and existing robot/TCP/camera context. No manual ID editing or automatic preview promotion. Preserve all stored pose/device values and original bytes in history; link new registration, record provenance, invalidate prepared candidate. If evidence missing/different, refuse, leave original unchanged. Strict load and execution guards remain; reviewer absent, R01/T12 blocked. No physical validation inferred from hashes. No motion, configuration, calibration measurement, speed, Home, or release offset change.
- Offline focused verification only; full matching Development Assets unavailable, Excel STALE; no Windows/full runtime/robot test. See history/T09_02_HF01. Last accepted whole ticket T02; no commit/push.

## T09.03.01 — diagnostic scope and planner boundary (candidate; base 431802036ec88268ec88e8989ffc9f8ca512ab98)
- Separate preview scope notes from calculated findings; stop inferring runtime coordinator status inside offline audit. Dashboard reads actual reviewer capability separately; capability is not route approval. Preserve diagnostic geometry/TCP findings, read-only markers and all existing physical admission, resource, snapshot, device and callback guards.
- Move duplicated confirmation argument out of private PickPlace._plan into existing public entry points without relaxing admission; no physical motion authority added, no changes to calibration, geometry, TCP, Home, speed or grip parameters. Legacy adapter/game status cleanup deferred pending manufacturer/app evidence and caller audit.
- Partial static/isolated checks only; no complete matching Development Assets or full runtime/Windows/physical test. Excel STALE. Last accepted whole ticket T02; HF01 reuse/prepare observed by user. R01/T12 remain blocked. No commit/push. See docs/tracking/history/T09_03_01/.

## T10.01 — actual connection reporting and independent Dijkstra demo (candidate; base 6195ad1d39badcc3339787b70f044d8df8fad6a4)
- User priorities: direct game/device integration, then one-button independent basic pick/place simulation using an existing algorithm. Game bridge reports actual RTDE Receive and Dashboard query results and real SUSGRIP inspect response separately from physical cycle admission. RTDE polling does not hold work_lock; WELCOME does not perform device network I/O. Preserve existing ARM/ACK, task, camera, reviewed-route and physical guards; no new motion authority, no automatic task start. R01/T12 remain blocked. Device faults still reported; connected is not execution permission.
- Extract the existing Dijkstra graph search from offline_planner.Planner.transfer into robot_controller/path_search.py; preserve the legacy graph, edge checks and costs. New tools/pick_place_demo.py uses a separate illustrative 90-cell grid, unit edge costs and one illustrative obstacle E5. One new tab, two cell selectors and one run button; no imports of old geometry/IK, calibration, camera, game, or hardware drivers in the demo. No hardware commands, no production data writes. Shortest path only for the illustrative graph, not globally optimal physical UR3e motion.
- Existing manual calibration and research UI retained. No change to TCP, Home, speed, physical dimensions, firmware or safety settings. Focused offline checks only; full matching Development Assets unavailable, full Windows/runtime/hardware and game execution not verified. Excel STALE; last accepted whole ticket T02. See docs/tracking/history/T10_01/. No commit/push.

## T10.03 — Dọn khung nhà cung cấp tuyến chưa triển khai (candidate)
- Base `459ccc584aedb6676ec8a9f1f30922821e02b81b` (main/T10.02 HF01); accepted whole ticket T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`. User requested removing the unused authority abstraction. Remove both unused Protocol declarations, stored provider, dynamic capability discovery and disabled execution UI. No substitute provider/module, no fake approval.
- C08/C10, D04/D10, B04/R01: real route verification is still missing. The active product prepares candidates only. Current `PickPlaceService.run()` reports unavailable without device I/O. Preserve the existing executor's implemented sequence in `_execute_reviewed`, with explicit mandatory real review operation at invocation; no caller in UI/game; no default approval or new permission. Preserve candidate/observation binding, resource, device, context, feedback, environment, endpoint and stop-on-fault checks. No changes to physical settings, driver commands, calibration files, game rules, or manual survey/teaching/preview.
- R01 now tracks missing physically verified execution integration, not a missing Python file. T07/T09 partial, T12/R01 open; G05 requires negative verification. Historic entries retained as evidence; this note supersedes their current architecture descriptions. Excel STALE. Terminal GitHub DNS unavailable; source retrieved through GitHub connector; pinned blob preflight and offline checks only. No full Windows/runtime/hardware acceptance; no automatic commit/push. See `docs/tracking/history/T10_03/README.md` and separate development supplement.

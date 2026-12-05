# Quyet_dinh — T02 accepted

Trích từ tracker đã nghiệm thu 05/12/2026. Xem PROJECT_STATE.md để biết mốc hiện hành.

| ID | Trạng thái | Quyết định | Ticket | Ghi chú |
| --- | --- | --- | --- | --- |
| D01 | Đề xuất | Gắp–đặt là service độc lập; game/UI là adapter | T09; T10; T11 | Không thay thuật toán chỉ vì đổi kiến trúc |
| D02 | Áp dụng T02 | Kiểm thử phụ thuộc lõi, không ngược lại | T02 | Giữ shim tạm, xóa sau khi caller đã chuyển |
| D03 | Đề xuất | Một nguồn cấu hình; dữ liệu đo không tự đổi | T04 | ID/hash/đơn vị phải rõ |
| D04 | Bắt buộc | Giữ fail-closed và nghiệm thu độc lập; không lấy preview làm authority | T07; T12 | Không bypass interlock, không tự chứng nhận an toàn |
| D05 | Bước 1–2 hoạt động bình thường; bước 3 review | Một tác vụ ghi thiết bị; camera dùng khóa riêng | T03; T08 | Không gỡ khóa trước khi có kiểm chứng thay thế |
| D06 | Đề xuất | Archive trước, xóa sau khi kiểm caller | T13 | Giữ lịch sử hiệu chuẩn và đường rollback |
| D07 | Đề xuất | Mỗi phiên sửa một ticket; workbook là trạng thái chính | T01 | ID không tái sử dụng; log theo phiên bản |
| D08 | Áp dụng T02 | Giữ layout robot_controller/ ở bước đầu; di chuyển chức năng trước, thư mục sau | T02; T13 | 6 module mới; giữ A0 CLI; không đổi tham số và quy tắc motion; chưa hợp nhất planner |
| D09 | Bắt buộc | Setup chỉ cài đặt/cấu hình; startup chỉ khởi động; test giữ riêng | T02; T11; T13 | Kiểm tra tương thích Python và SHA model là chuẩn bị môi trường; không chạy suite hoặc lệnh robot |
| D10 | Áp dụng khi rà soát | Mỗi điều kiện chặn phải có căn cứ; giữ bảo vệ nhà sản xuất và rủi ro ứng dụng, bỏ chặn dư thừa | T03; T04; T07; T09 | Theo D10_motion_gate_policy.md; không bỏ interlock hoặc kiểm tra vật lý thiết yếu |

D11 (bắt buộc theo yêu cầu người dùng): bàn giao ZIP cập nhật local với tên cố định update.bat và _update/; không tạo BAT theo ticket; tự kiểm tra nền và sao lưu ngoài root, hoàn tác trước khi thay gói mới; không tự commit/push.

D05 bước 1: chia sẻ một RLock; vẫn giữ camera trên work_lock. B02/B05 chưa gỡ, T08 tiếp tục. Không thay thế interlock.

D05 bước 2: giữ trạng thái lỗi không xác định trong phiên hiện tại; chỉ acknowledge khi command_pending và phản hồi hợp lệ. Không tự retry, không thay interlock. D11 bổ sung: _update/ là staging tạm, không đưa lên GitHub; giữ update.bat duy nhất. Nếu _update/ đã được track, dọn có chủ đích khi đồng bộ, không tự xóa dữ liệu người dùng.

## D10 — làm rõ căn cứ điều kiện chặn (T03.03)
Theo yêu cầu người dùng 05/12/2026, không tự đặt điều kiện thủ tục hoặc trình bày điều kiện dự án như yêu cầu hãng. Phân loại từng guard: (1) yêu cầu thiết bị/nhà sản xuất, ghi model, firmware, tài liệu và mục; (2) yêu cầu đánh giá rủi ro ứng dụng do người tích hợp xác minh; (3) bất biến phần mềm (quyền sở hữu, tính nhất quán, không lệnh đồng thời), ghi caller và test; (4) thủ tục UI, bỏ/gộp khi chứng minh không ảnh hưởng 1–3. Chưa rõ căn cứ: đánh dấu chưa xác minh, không gỡ bảo vệ có thể ảnh hưởng chuyển động khi chưa có đánh giá. Không thêm điều kiện nghiệm thu vô căn cứ. Universal Robots yêu cầu trách nhiệm đánh giá rủi ro hệ tích hợp: https://www.universal-robots.com/manuals/EN/HTML/SW10_10/Content/prod-usr-man/complianceUR3e/H_g5_sections/safety_g5/integrat_valid.htm ; https://www.universal-robots.com/articles/ur/safety/safety-faq/ . Chưa xác minh phiên bản PolyScope/SUSGRIP tại lab. Không dùng tài liệu chung để suy diễn ngưỡng cụ thể.

D05 bước 3: dùng quyền game hiện có cho mọi callback mở RTDEControl đã rà soát, không tạo cờ mới. Không gỡ B02/B05.

## D12 — Định danh hiệu chuẩn và ưu tiên tích hợp
Theo yêu cầu người dùng 05/12/2026: kiến trúc hóa module theo trách nhiệm; ưu tiên cao nhất là chu trình gắp–đặt thật độc lập, chưa cần hoàn thiện toàn game/UI trước. Ghi mọi lỗi vào tracking; lỗi chặn đường tới chu trình thật ưu tiên P0 và có thể hotfix phần nhỏ của ticket sau, còn lại theo roadmap. Không bỏ qua xác minh thiết bị và ứng dụng.
- Một module độc lập `calibration_identity.py` quản lý mọi thuật toán định danh hiệu chuẩn đã rà soát. Dùng SHA-256 JSON chuẩn hóa, namespace/version theo phạm vi. Giữ thuật toán legacy tương thích cho dữ liệu cũ (compact digest; camera intrinsics dùng encoding cũ có khoảng trắng); UUID lock chỉ là phiên, không là hình học.
- Phân tách board_id (mapping, nguồn đo, 90 TCP, mặt tiếp xúc, datum), camera_id (phiên khóa và góc ảnh), camera_profile_id/camera_context_id (intrinsics, kích thước và nguồn ảnh), robot_id (endpoint cấu hình, không phải serial thật), tool_id (TCP cấu hình), grasp_id (board, robot, TCP, profile device, mẫu). Các ID chỉ biểu thị dữ liệu, không xác minh vật lý.
- Consumer phải chọn scope đúng; không tự hash lại ở UI/driver. Migrate theo từng consumer và schema; giữ ID kết hợp legacy đối với ảnh, snapshot, tuyến đã review, khảo sát, game và thực thi thật đến khi xác minh hợp đồng thay thế. Không dùng board_id để bỏ kiểm freshness hoặc biến preview thành authority. Hồ sơ cũ chỉ tái sử dụng cho preview với đầy đủ bằng chứng; không sửa file gốc hay tự cấp phép chạy thật.

## D13 — Quyền điều phối theo phiên game (T03.04)
Game Server chỉ quản lý luật/lượt/match và yêu cầu gắp–đặt, không sở hữu driver RTDE/Modbus hoặc route authority. Match hardware xin quyền độc quyền cặp UR3e + SUSGRIP qua ARM/ACK hiện có; match simulation không xin quyền thiết bị thật. Python ResourceManager là nguồn trạng thái game armed/active; mỗi bridge có một token nội bộ, không gửi qua mạng. Kết nối vật lý, quyền game và quyền thực thi tuyến là ba trách nhiệm riêng. Một cycle được xác nhận cục bộ, task/revision/snapshot hợp lệ và có authority độc lập mới được thực thi. Kết thúc match thông thường yêu cầu DISARM và chờ ACK; cancel/mất WS thu hồi quyền cấp task mới nhưng không nhả reservation khi cycle còn đang thực thi. Không coi ACK là robot dừng an toàn, không tự ngắt gripper, retry hoặc Home. Guard gripper.uncertain/blocks_arm, stationary, TCP, confirmed/publishing và authority vẫn giữ. Đọc trạng thái vẫn được phép theo khóa hiện có. Camera lock tách riêng tại T08; B02 (chặn arm độc lập khi kết nối gripper thật) chưa thay, cần đánh giá tại T06/T07/T09. In-process only; không kiểm soát process ngoài hoặc Pendant. Chưa có recovery latch tổng quát xuyên process, không tuyên bố trạng thái vật lý an toàn chỉ vì software reservation đã nhả. D12 vẫn ưu tiên chu trình gắp–đặt độc lập.


T04.02–03 candidate trên `230e251`: xem `history/T04_02_03/README.md`. G03/R03/R07 chưa đóng toàn bộ; R01/T12 chặn. Excel STALE.


## T04.04–05 — kho hiệu chuẩn candidate (05/12/2026)
Nền GitHub main `3aa78d9cc8c00b2c030fe37faa3dcbefb8a1ba17`; mốc nghiệm thu toàn nhiệm vụ gần nhất vẫn T02. E19: người dùng báo T04.02–03 preview E4→E5→Home `preview_ready`, 7 chặng, không lệnh; Home `[0,-pi/2,0,-pi/2,0,0]` khớp. Chỉ xác nhận phạm vi log, không suy ra camera occupancy, chuyển động thật, toàn T03/T04 hoặc tất cả kết nối đã đạt.
C04/C14, R07/R16, D03/D12: `calibration_store.py` là tầng lưu trữ JSON thuần, không UI/driver/planner/test. Kiểm schema/kiểu/finite của hồ sơ gắp, ghi atomically, lưu nguyên bytes hồ sơ trước mỗi lần dạy thay thế, kể cả registration mismatch. BaseRegistration lưu cặp binding/table hợp lệ theo registration_id trước bind/invalidate, giữ đường dẫn và .backup cũ; PickPlace lấy cặp lịch sử theo ID, vẫn qua HF01 verifier; không ghi lại taught.json khi đọc, không promote preview. Cặp sai ID/pose/scoped metadata bị từ chối. Không thay số đo, config, phép tính ID, route, safety, camera freshness hay authority. R03 planning_context chuyển T06, survey/snapshot/route/game dùng legacy ID đến ticket đúng phạm vi. Không tự xác nhận physical.
E20: xem `docs/tracking/history/T04_04_05/test_result.log`. Clone terminal bị DNS; nguồn kiểm qua GitHub connector, blob check trên máy người dùng, chưa kiểm toàn cây mã/Windows/full integration. Bộ dev HF01/T03.04 chưa có, chỉ bổ sung kiểm thử độc lập. Excel STALE; G03/T04 vẫn candidate chờ nghiệm thu và các caller theo phạm vi; R01/T12 chặn. Không commit/push tự động.

## T05+T06 — candidate (05/12/2026)
Nền GitHub main `f34c764704753cbfd4ce2757c507b34136f74756` (T04.04–05). Mốc nghiệm thu toàn ticket gần nhất: T02, không suy diễn nghiệm thu vật lý mới. C05/C06/C07: tách DH/FK/IK danh định, hình học đoạn và lấy mẫu vào `nominal_kinematics.py`, mô hình capsule chẩn đoán vào `proxy_geometry.py`, truy vấn IK/giới hạn controller và sàng lọc Cartesian vào `kinematics.py`. Giữ thuật toán và đơn vị gốc (m/rad; cấu hình chiều cao mm). `planning_context.py` quản lý đọc survey và ngữ cảnh registration/board; PickPlace và AdaptiveBoardTest gọi trực tiếp, không gọi PickPlace → BoardTest. Tương thích các tên import và tham số constructor cũ; app không còn truyền BoardTest cho PickPlace/PrecisionPreview/ReachabilitySurvey. `transit_planner.py` lập tuyến transit, probe khảo sát chuyển vào kinematics. `route_plan.py` sở hữu Leg/RoutePlan và thứ tự chu trình; adapter native/offline giữ cấu trúc JSON cũ. Executor chặn loại chặng preview không thực thi trước khi đọc thiết bị/phát lệnh; vẫn giữ điều kiện authority, review và các guard hiện tại. Không cấp authority mới; không thay calibration/config/tốc độ/driver; không chạy test khi startup. R03/R06 giảm, chưa đóng toàn bộ; B02/R05 và R01/T12 còn chặn.
E21: đối chiếu 60 anchor mã nguồn/tài liệu trên GitHub đều khớp; 12/12 test hợp đồng tuyến cô lập (Leg trích nguồn, pose_math khớp blob); kiểm thử updater trên thư mục giả lập đạt kiểm blob CRLF, từ chối blob sai, apply và rollback, từ chối rollback nếu file đã sửa. Chưa clone toàn tree do DNS terminal; preflight tại máy người dùng mới thực hiện compile toàn bộ file được biến đổi. Chưa full suite, Windows, app/robot thật. Bộ test bổ sung T05/T06 riêng, không thay ZIP dev hiện hành. Excel STALE. Không tự commit/push. Xem `docs/tracking/history/T05_06/README.md`.

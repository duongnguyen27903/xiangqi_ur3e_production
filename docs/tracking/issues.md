# Van_de — T02 accepted

Trích từ tracker đã nghiệm thu 05/12/2026. Xem PROJECT_STATE.md để biết mốc hiện hành.

| ID | Ưu tiên | Trạng thái | Vấn đề | Bằng chứng source | Ảnh hưởng | Ticket |
| --- | --- | --- | --- | --- | --- | --- |
| R01 | P0 | Mở | Thiếu production route authority | app.py:104–112; hardware_cycle.py:50–51 | Không có đường vận hành thật | T07; T12 |
| R02 | P0 | Đã xử lý | Runtime import test_a0_motion | E04: 11 → 0 caller ngoài tests; AST; 8 test mới | Đã tách import A0; T02 đạt | T02 |
| R03 | P0 | Mở | PickPlace lấy chức năng từ lớp test | E04: đã tách driver; PickPlace.board.home_q và cấu hình còn phụ thuộc BoardTest | Còn cấu hình và Home, xử lý T04/T09 | T04; T09 |
| R04 | P0 | Mở | Khóa lớn dùng chung camera và robot | app.py:310–312; hardware_cycle.py:45 | Camera bị chờ; rủi ro freshness/khóa chết chưa chứng minh | T03; T08 |
| R05 | P0 | Mở | Preview yêu cầu ngắt tay gắp thật | pick_place.py:106–108; hardware_cycle.py:59–60 | Quy tắc session không phù hợp mọi tác vụ | T03; T06 |
| R06 | P0 | Mở | Preview không tương thích quyền và kiểu route | hardware_cycle.py:73–83; alternative_preview.py | Không được promote preview thành route đã duyệt | T06; T07 |
| R07 | P0 | Mở | Dữ liệu hiệu chuẩn/báo cáo có thể khác ID | calibration_v7/; pick_place.py:29–35 | Dữ liệu cũ phải được đối chiếu, không tự tái sử dụng | T04 |
| R08 | P1 | Đã xử lý | Startup từng phụ thuộc fixtures và import/check | E08: setup/run_all không gọi test; demo ngoại tuyến chuyển resources; runtime ZIP không chứa tests | Startup Windows chạy theo báo cáo; chưa xác nhận cài mới setup | T02; T11 |
| R09 | P1 | Mở | Robot client cũ có thể tranh vai trò | README_GAME_V7_33.md; robot_controller/robot_client.py | Giữ ngoài luồng vận hành sau kiểm tra caller | T10; T13 |
| R10 | P0 | Mở | Chưa có nghiệm thu robot thật trong môi trường này | E02: mock tests; không có thiết bị | Không thể công bố READY thật | T12 |
| R11 | P1 | Mở | Test cũ lệch mốc Z và kỳ vọng transit | E05: 4 BoardTest + 1 Reachability fail trên cả hai bản | Không đổi số đo để làm test đạt; rà schema/fixtures | T04 |
| R12 | P1 | Mở | Test UI/vision thiếu biến giả lập | E05: 16 lỗi NameError (game_bridge, reset_game_vision, full_consensus) | Test harness lỗi ở baseline; rà tách UI/camera | T08; T11 |
| R13 | P2 | Mở | Gradio: 4 cảnh báo API deprecated; nhãn UI V7.27 | E09: app.py:1115, 1134, 1138, 1388; gradio>=4.44,<6 | Không chặn khởi động; nâng cấp API đồng bộ phiên bản | T11 |

T03 bước 1: R04/R05 vẫn mở. Tập trung quyền sở hữu khóa; chưa tách camera hoặc thay chính sách chặn phiên tay gắp. Không thay số đo hoặc route authority.

## T03.02 (review)
- R04/R05: vẫn mở; không gỡ blocks_arm/publishing/reserved; PickPlace.preview, PrecisionPreview.plan, Reachability.run đều dùng RTDEControl. Không suy diễn preview không motion thành an toàn khi mở control đồng thời.
- R14 (P0, candidate): trạng thái phiên có thể bị giải phóng trong cùng tiến trình qua close không xác minh, lỗi cleanup hoặc phản hồi chưa đủ; T03.02 giữ uncertain và kiểm command_pending. E12 mock 23/23; chưa nghiệm thu thực tế. Không coi giữ cờ phần mềm là interlock hoặc trạng thái xuyên restart.

## T03.03
R15 (candidate): native preview/khảo sát thiếu kiểm reserved; ARM chờ work_lock trên luồng nhận WebSocket. E14 kiểm thử nhánh logic; chưa tích hợp. R04/R05 còn mở.

## HF01
R16 (P0, candidate): registration_id gộp camera lock và hình học; mẫu gắp cũ bị từ chối dù 90 pose giống nhau. E15 có backup đúng ID gốc. HF01 tách ID và khôi phục preview có bằng chứng; chưa nghiệm thu thực tế. R01/R04/R05/G03/G04/T12 chưa đóng. Lỗi chặn đường tới chu trình thật ưu tiên P0, còn lại ghi tracking.

## HF01 và T03.04
R16: đạt preview E17; không tự migrate strict profile. R17 (P0, candidate): game reservation phân tán ở bridge, stale WS/pending, kết thúc match chưa tự yêu cầu DISARM. T03.04 chuyển reservation về ResourceManager và dùng handshake có sẵn; E18 mock. R04/R05/R01 còn mở.


T04.02–03 candidate trên `230e251`: xem `history/T04_02_03/README.md`. G03/R03/R07 chưa đóng toàn bộ; R01/T12 chặn. Excel STALE.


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

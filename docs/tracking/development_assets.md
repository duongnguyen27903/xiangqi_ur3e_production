# Mốc bộ test riêng — D09

- File: `T02_Development_Assets.zip`
- Nơi lưu dự kiến: Sources của ChatGPT Project `KLTN_production` (chưa xác nhận upload).
- SHA-256 ZIP: `1b01d29dd11642752a224e9ce2e5a026e020b3d2c2e94ef64060f4a0b5179d07`
- Mốc: V8.1-T02-accepted; commit đối chiếu 12 file `27206b46c60dab9e6e8c384290ec768c32951b1a`; chưa đối chiếu toàn bộ tree.
- Thành phần: tests/, fixtures, runner offline, A0 CLI/BAT lưu riêng (không chạy tự động), README và manifest.
- Kết quả lịch sử 299/320 đạt, 21 lỗi baseline; không chạy lại khi tách ZIP.
- Nếu không truy xuất được ZIP từ Project, yêu cầu đính kèm trực tiếp vào chat. Không dùng ZIP làm nguồn code vận hành.
- Khi phát triển, chỉ lấy source từ GitHub; sau mỗi nhiệm vụ cập nhật bộ test tương ứng và tracking, người dùng thay ZIP Project.

## Candidate T03 bước 1
- `T03_01_Development_Assets_review.zip`, SHA-256 `0aec6658d17dbcbe312214ad3423dabcc4243f5f5be1dbe2ebfbf7e1e33da140`; bộ T02 được giữ, thêm 13 test. Chưa đồng bộ Project tự động; chỉ thay bộ lưu riêng sau review. Không đưa test vào production.

## Candidate T03 bước 2
- `T03_02_Development_Assets_review.zip`, SHA-256 `3995cdb365b577297abd663e9aa4ce4a24d6304edfac205f42d6767859608ab6`; giữ bộ test T03.01, thêm 10 test. E12: 23/23 fake-driver tests; chưa full suite. Không đưa bộ này vào GitHub hoặc runtime.

## Candidate T03 bước 3
- `T03_03_Development_Assets_review.zip`, SHA-256 `6e8bd91bcfb55287531b6e15766fa93489204d4b39c02f2906470d9bcb667dd3`; giữ bộ test T03.02, bổ sung kiểm thử quyền game/manual. E14 xem báo cáo; chưa full suite. Không đưa bộ này vào GitHub hoặc runtime.

## Candidate HF01
- `HF01_Development_Assets_review.zip`, SHA-256 `ba750bc5499d6870c1f92e0412f794623e58059bd8a87c130d6badcff3a1a6fe`; giữ bộ T03.03 (manifest 49 file đối chiếu), thêm 30 test HF01. E16: harness cô lập; chưa full suite. Chỉ đưa ZIP vào Sources của Project, không GitHub/runtime.

## Candidate T03.04
- `T03_04_Development_Assets_review.zip`, SHA-256 `66e42727967bb968f399bb50fc16f3400ff57c626e6a2c719ffa434866bc0918`; giữ 51 file trong manifest HF01, bổ sung hai test file (Python + JS) và cập nhật README. E18 53 Python + 8 JS cô lập; không full suite. Không đưa test vào production.


T04.02–03 candidate trên `230e251`: xem `history/T04_02_03/README.md`. G03/R03/R07 chưa đóng toàn bộ; R01/T12 chặn. Excel STALE.

T04 test bổ sung: `T04_02_03_Development_Supplement.zip`, SHA-256 `a555a932e4411bdfb11e0406d972bf018a45de53f2c9cf82806a3852f578bb8d`. 29 config tests + 10 updater tests cô lập; không thay thế bộ T03.04/HF01 chưa truy xuất được. Không full regression. Không đưa ZIP vào production.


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

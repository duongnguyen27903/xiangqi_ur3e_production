# Nhat_ky — T02 accepted

Trích từ tracker đã nghiệm thu 05/12/2026. Xem PROJECT_STATE.md để biết mốc hiện hành.

| Evidence ID | Ngày | Ticket | Nội dung | Kết quả | Giới hạn |
| --- | --- | --- | --- | --- | --- |
| E01 | 2026-12-05 | T01 | Quét ZIP gốc, fingerprint và AST | 188 file; 93 Python; 199 cạnh import; 0 lỗi parse | Static, không resolve dynamic dispatch |
| E02 | 2026-12-05 | T01 | unittest: hardware_cycle, game_cycle, cycle_preflight | 9 + 8 + 6 = 23 đạt | Mock; không chứng minh an toàn phần cứng |
| E03 | 2026-12-05 | T01 | Thiết lập tracker V8.0-baseline | T02 sẵn sàng; T12 chặn | Chưa sửa code gốc; thiết kế đích là đề xuất |
| E04 | 2026-12-05 | T02 | Migration + static inventory + T02.patch | 11→0 caller A0; 17 file sửa; 7 thêm; 0 lỗi AST | Không phân giải dynamic call; còn BoardTest, UI và fixtures |
| E05 | 2026-12-05 | T02 | So sánh 312 test cũ trước/sau; offline guard | 291 đạt; 5 fail; 16 error trên cả hai; danh sách trùng | Không có robot thật; R11/R12 là lỗi cũ |
| E06 | 2026-12-05 | T02 | 8 test ranh giới và driver mới | 8/8 đạt; test_t02_core_boundaries.py | Mock; không chứng nhận an toàn phần cứng |
| E07 | 2026-12-05 | T02 | Đóng gói V8.1-T02-review và bảo toàn dữ liệu | SHA256 trong T02_summary.json; không đổi file phi Python | T02 chờ review; T12 vẫn chặn |
| E08 | 2026-12-05 | T02 | Tách setup/startup khỏi test; đóng dev và runtime | 320 test chạy riêng: 299 đạt, 21 lỗi gốc; 152 file runtime; AST và SHA model đạt | Chưa chạy batch Windows, chưa nghiệm thu robot; demo offline không cấp quyền motion |
| E09 | 2026-12-05 | T02 | Người dùng chạy runtime Windows; nhận diện, khóa tọa độ, test tay gắp và khảo sát bình thường | ONNX ready; WS connected; Gradio chạy local; 4 DeprecationWarning | Báo cáo người dùng + log; chưa xác nhận setup mới, gắp–đặt thật hoặc nghiệm thu toàn bộ thiết bị |

## E10 — T03 bước 1 (2026-12-05)
Nền `f7d664c3e05416d3c671acf6eda7d930f81634d9`; 13/13 test mới đạt trên hai module với fake driver và stub import SUSGRIP. Kiểm tra AST hai module. Đối chiếu blob GitHub cho gripper_session; 3 anchor app.py duy nhất trên HEAD. Chưa chạy full suite hay app; không có thiết bị thật. Xem `history/T03_01/`.

## E11 — T03.01 (2026-12-05)
Người dùng báo “các thành phần vẫn hoạt động ổn”; GitHub main `66b6a373dafc6247b1a390ce7bb6113866b199cc` có T03.01. Phạm vi là báo cáo chức năng, không suy diễn nghiệm thu robot mang quân.

## E12 — T03.02 (2026-12-05)
Nền 66b6a37. AST 2 module; 13/13 test T03.01 trên nền, 23/23 test trên candidate bằng fake driver/stub import. Đối chiếu blob nguồn và manifest ZIP dev. Rà soát app/HardwareCycle/game/preview từ GitHub, không chạy integration. Terminal không clone được toàn tree; chưa full suite/Windows/thiết bị. Xem history/T03_02/.

## E13 — T03.02
Người dùng báo phần mềm vẫn chạy bình thường; main d80d341c792e64f118d9597febeae04964d43e16.

## E14 — T03.03
Xem history/T03_03/README.md và test_result.log; kiểm thử cô lập, không có thiết bị.

E14: 35/35 test T03 đạt trên candidate (23 cũ + 12 mới); baseline có 10 failure assertions gồm 4 test ARM và 6 subtest callback. Bridge full module khớp blob; app chỉ kiểm thử 6 function trích từ GitHub, không phải full app. Không kết nối thiết bị.

## E15/E16 — HF01
E15: GitHub tại 58f9265, taught.json có ID 71b8d5eb..., hai mẫu E4; bảng hiện tại 94b8b42a...; bảng backup và binding backup có đúng ID gốc, 90/90 TCP và các trường vật lý (mapping, measured poses, grid transform, settings, orientation, measured contact, project datum) trùng. Hai ID tái tạo chính xác bằng công thức legacy từ binding cũ/mới. Khác lock_id và một góc ảnh. IP/TCP cấu hình khớp trên GitHub. R16 có từ T02; không chứng minh bố trí vật lý hiện tại.
E16: 30/30 test cô lập (18 tương thích lịch sử, 12 scope) trên module mới thật và các hàm PickPlace.load/load_preview, cycle_preview.audit, cycle_preflight.review trích từ GitHub. Dùng fake/mock, không import app đầy đủ hoặc chạy planner/robot. 30 test đều đạt. Rà soát từ khóa ID/hash trên 66 file Python/JavaScript, xác minh anchor trên 9 file Python và 3 tài liệu sửa nội dung. Test updater trên thư mục giả lập: preflight/apply/rollback/từ chối file đổi đều đạt; BAT khớp GitHub sau CRLF→LF, chưa chạy trên Windows. Chưa full suite, chưa kiểm chứng full app, Windows hoặc phần cứng. Terminal GitHub DNS không truy cập clone; connector đọc được nguồn và kiểm anchor/hash. Workbook T02 STALE. Không tự commit/push; T03.03/HF01 chờ nghiệm thu; T12 vẫn chặn.
Xem history/HF01/README.md và test_result.log.

## E17/E18 — HF01 và T03.04
E17: người dùng gửi log HF01 `preview_ready` E4→E5→Home, 7 chặng, historical_geometry_preview_only, không có motion/gripper command. HF01 đạt chức năng xem trước với dữ liệu hiện tại; không nghiệm thu T03.03 toàn bộ, G03/T04 hoặc T12. R16 giải quyết trong phạm vi preview; strict profile và route authority vẫn là blocker thật.
E18: 53/53 Python T03 cô lập (35 cũ + 18 mới), 8/8 Node trên 3 method finishGame/disarmHardware/handleRobotDisarmed trích từ GitHub. 4 module Python đầy đủ khớp blob nền, sửa bằng anchor; 6 callback app trích nguồn HEAD chạy test cũ. Test không gọi thiết bị; phụ thuộc được stub/fake, Node không chạy server thật. Terminal GitHub DNS không clone được, connector đọc được; chưa full regression, full JS/UI/app integration, Windows hoặc robot. Workbook T02 STALE. Không tự commit/push.
Xem history/T03_04/.


T04.02–03 candidate trên `230e251`: xem `history/T04_02_03/README.md`. G03/R03/R07 chưa đóng toàn bộ; R01/T12 chặn. Excel STALE.

## Sửa lỗi đóng gói T04.02+03 (checksum)
- Người dùng gặp STOP trước ghi file: base_blob motion_settings.py thiếu hai ký tự `ce`. HEAD main vẫn `230e251d6705fb0305354ec055d88cebc21a55b8`.
- Đối chiếu 25/25 base_blob với cây GitHub; chỉ một SHA sai, đã sửa đúng. Cập nhật manifest và changed_files.json; không thay đổi patch source, updater, số đo hoặc điều kiện an toàn.
- Kiểm thử cô lập trên nội dung motion_settings.py truy xuất từ GitHub, xác minh Git blob SHA, tái hiện STOP cũ; preflight/apply/rollback với entry đúng, CRLF và từ chối chỉnh sửa local đều đạt. Kiểm tra checksum các payload đóng gói. Chưa chạy full preflight trên toàn tree hoặc Windows/phần cứng. Không commit/push, không đổi mốc nghiệm thu.


## T04.04–05 — kho hiệu chuẩn candidate (05/12/2026)
Nền GitHub main `3aa78d9cc8c00b2c030fe37faa3dcbefb8a1ba17`; mốc nghiệm thu toàn nhiệm vụ gần nhất vẫn T02. E19: người dùng báo T04.02–03 preview E4→E5→Home `preview_ready`, 7 chặng, không lệnh; Home `[0,-pi/2,0,-pi/2,0,0]` khớp. Chỉ xác nhận phạm vi log, không suy ra camera occupancy, chuyển động thật, toàn T03/T04 hoặc tất cả kết nối đã đạt.
C04/C14, R07/R16, D03/D12: `calibration_store.py` là tầng lưu trữ JSON thuần, không UI/driver/planner/test. Kiểm schema/kiểu/finite của hồ sơ gắp, ghi atomically, lưu nguyên bytes hồ sơ trước mỗi lần dạy thay thế, kể cả registration mismatch. BaseRegistration lưu cặp binding/table hợp lệ theo registration_id trước bind/invalidate, giữ đường dẫn và .backup cũ; PickPlace lấy cặp lịch sử theo ID, vẫn qua HF01 verifier; không ghi lại taught.json khi đọc, không promote preview. Cặp sai ID/pose/scoped metadata bị từ chối. Không thay số đo, config, phép tính ID, route, safety, camera freshness hay authority. R03 planning_context chuyển T06, survey/snapshot/route/game dùng legacy ID đến ticket đúng phạm vi. Không tự xác nhận physical.
E20: xem `docs/tracking/history/T04_04_05/test_result.log`. Clone terminal bị DNS; nguồn kiểm qua GitHub connector, blob check trên máy người dùng, chưa kiểm toàn cây mã/Windows/full integration. Bộ dev HF01/T03.04 chưa có, chỉ bổ sung kiểm thử độc lập. Excel STALE; G03/T04 vẫn candidate chờ nghiệm thu và các caller theo phạm vi; R01/T12 chặn. Không commit/push tự động.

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

# Nghiem_thu — T02 accepted

Trích từ tracker đã nghiệm thu 05/12/2026. Xem PROJECT_STATE.md để biết mốc hiện hành.

| ID | Tiêu chí | Ticket | Trạng thái | Bằng chứng yêu cầu |
| --- | --- | --- | --- | --- |
| G01 | Kiểm kê baseline | T01 | Đạt | E01: SHA256, AST, inventory |
| G02 | Tách dependency test khỏi runtime | T02; T04; T09 | Chưa kiểm | E04: 11→0 import A0; E08: bỏ test khỏi setup/startup; vẫn còn BoardTest, G02 chưa đạt toàn bộ |
| G03 | Cấu hình/hiệu chuẩn nhất quán | T04 | Chưa kiểm | Schema + test mismatch ID |
| G04 | Độc quyền ghi robot và gripper; camera độc lập | T03; T08 | Chưa kiểm | Concurrency tests; freshness tests |
| G05 | Không authority thì không motion | T07 | Chưa kiểm | E05: test_no_authority_no_writes vẫn đạt; T07 kiểm chứng lại |
| G06 | Gắp–đặt chạy độc lập bằng mock | T09 | Chưa kiểm | Không UI/game/test runtime; chu trình & fault paths |
| G07 | Game/manual gọi chung service | T10; T11 | Chưa kiểm | Integration tests |
| G08 | Nghiệm thu phần cứng và tuyến thật | T12 | Chặn | Cần thiết bị thật và xác nhận có thẩm quyền |
| G09 | Dọn legacy không mất chức năng | T13 | Chưa kiểm | Import/caller review, manifest & regression |
| G10 | Release V8 | T14 | Chưa kiểm | G01–G09 đạt; release log |

G04: E10 kiểm thử 13/13 trên mock riêng hai module. Chưa kiểm chứng toàn bộ caller, camera độc lập và tích hợp; G04 vẫn chưa đạt. T12 vẫn chặn.

G04 update (E11/E12): T03.01 được người dùng báo hoạt động ổn, không đồng nghĩa G04 toàn bộ đạt. T03.02 23/23 fake-driver test, bao gồm tranh chấp lock và đường lỗi; chưa kiểm thử integration/full suite/camera độc lập/cross-process. G04 vẫn chưa đạt toàn bộ, T12 chặn.

G04: E13 xác nhận vận hành T03.02; E14 kiểm thử logic quyền game/manual. Chưa đạt đầy đủ; camera độc lập T08, chưa full suite/cross-process. T12 chặn.

E14: 35/35 test T03 đạt trên candidate (23 cũ + 12 mới); baseline có 10 failure assertions gồm 4 test ARM và 6 subtest callback. Bridge full module khớp blob; app chỉ kiểm thử 6 function trích từ GitHub, không phải full app. Không kết nối thiết bị.

G03/HF01: E15 xác định nguyên nhân, E16 30/30 test cô lập. Kiểm thử thực tế cần read_grasp + lập tuyến xem trước; profile strict cũ vẫn bị chặn khi ID khác, chỉ dùng thật sau xác minh/tạo hồ sơ hiện hành. Chưa nghiệm thu G03 toàn bộ, T03/T04/T12 vẫn mở/chặn.

G03/HF01: E17 preview đạt, chưa nghiệm thu G03/T04. G04/T03.04: E18 kiểm quyền game/manual qua manager, cancel khi active, stale socket và match end ACK. Chưa full integration/cross-process/camera độc lập; T12 chặn.


T04.02–03 candidate trên `230e251`: xem `history/T04_02_03/README.md`. G03/R03/R07 chưa đóng toàn bộ; R01/T12 chặn. Excel STALE.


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

# HF01 — Calibration Identity (review)

- Nền GitHub: main `58f9265e4b7cf7885e24a1f165d72edca5ccbd9b`; mốc T02 accepted `27206b46c60dab9e6e8c384290ec768c32951b1a`; T03.02 vận hành bình thường theo báo cáo E13; T03.03 chưa nghiệm thu đầy đủ.
- Phạm vi C04/C14, một phần T04, R16/G03, D12. P0 chu trình gắp–đặt thật độc lập.

HF01/R16: thêm `calibration_identity.py` (stdlib thuần, không import UI/driver/planner). Tập trung digest/fingerprint, camera profile và lock ID, registration ID legacy, scoped IDs và kiểm tra hồ sơ. BaseRegistration vẫn tạo registration_id cũ, thêm calibration_ids vào bảng và trả cho cell/move/piece_preview. App và hover_config dùng cùng camera_profile_id; FixedCamera dùng new_camera_lock_id; AdaptiveCornerTest/RegistrationHover gọi digest từ module chung; cycle_preview giữ alias digest tương thích. PickPlace.load vẫn strict đối với chu trình thật; load_preview dùng định danh scoped hoặc backup binding + bảng 90 ô cùng nguồn, không ghi lại taught.json. Mẫu dạy mới lưu calibration_ids. Preview, review và simulation cùng dùng view tạm, có provenance và cảnh báo; audit ràng buộc digest/marker; dữ liệu tạm bị từ chối khi lưu ngược vào taught.json. Không đổi logic lập tuyến/chuyển động, thông số, config, dữ liệu đo, quyền game, guards hoặc authority. Các consumer survey, board/corner test, offline/native planner, snapshot, hardware/game, live evidence giữ kiểm tra registration_id legacy; việc chuyển từng consumer sang scope phù hợp tiếp tục ở T04/T06/T08/T09. Không coi hotfix đã chuyển toàn bộ hệ thống.

## Bằng chứng
E15: GitHub tại 58f9265, taught.json có ID 71b8d5eb..., hai mẫu E4; bảng hiện tại 94b8b42a...; bảng backup và binding backup có đúng ID gốc, 90/90 TCP và các trường vật lý (mapping, measured poses, grid transform, settings, orientation, measured contact, project datum) trùng. Hai ID tái tạo chính xác bằng công thức legacy từ binding cũ/mới. Khác lock_id và một góc ảnh. IP/TCP cấu hình khớp trên GitHub. R16 có từ T02; không chứng minh bố trí vật lý hiện tại.
E16: 30/30 test cô lập (18 tương thích lịch sử, 12 scope) trên module mới thật và các hàm PickPlace.load/load_preview, cycle_preview.audit, cycle_preflight.review trích từ GitHub. Dùng fake/mock, không import app đầy đủ hoặc chạy planner/robot. 30 test đều đạt. Rà soát từ khóa ID/hash trên 66 file Python/JavaScript, xác minh anchor trên 9 file Python và 3 tài liệu sửa nội dung. Test updater trên thư mục giả lập: preflight/apply/rollback/từ chối file đổi đều đạt; BAT khớp GitHub sau CRLF→LF, chưa chạy trên Windows. Chưa full suite, chưa kiểm chứng full app, Windows hoặc phần cứng. Terminal GitHub DNS không truy cập clone; connector đọc được nguồn và kiểm anchor/hash. Workbook T02 STALE. Không tự commit/push; T03.03/HF01 chờ nghiệm thu; T12 vẫn chặn.

## File thay đổi
- `app.py`
- `vision/base_registration.py`
- `vision/fixed_camera.py`
- `robot_controller/hover_config.py`
- `robot_controller/adaptive_corner_test.py`
- `robot_controller/registration_hover.py`
- `robot_controller/pick_place.py`
- `robot_controller/cycle_preview.py`
- `robot_controller/cycle_preflight.py`
- `AGENTS.md`
- `ROADMAP.md`
- `PROJECT_STATE.md`
- `ARCHITECTURE.md`
- `SYSTEM_DESCRIPTION.md`
- `docs/tracking/decisions.md`
- `docs/tracking/D10_motion_gate_policy.md`
- `docs/tracking/development_assets.md`
- `docs/tracking/issues.md`
- `docs/tracking/acceptance.md`
- `docs/tracking/journal.md`
- `CHANGELOG.md`
- `docs/tracking/README.md`
- `calibration_identity.py` (mới)
- `docs/tracking/history/HF01/README.md`, `test_result.log` (mới)

## Nghiệm thu
- Dừng app/server và đảm bảo robot không đang thực hiện tác vụ trước cập nhật. Chạy update.bat như thường. Không setup lại. Không xóa hoặc đổi ID hiệu chuẩn.
- Đọc mẫu gắp: nếu dữ liệu GitHub tương ứng local và backup đúng thì UI hiển thị đủ 2 mẫu, cảnh báo lịch sử chỉ xem trước. Lập preview bằng workflow hiện có, không chạy tuyến thật. Kết quả có thể vẫn bị chặn bởi Home/TCP/phiên tay gắp/IK/scene hoặc lỗi thực sự khác.
- Sau khi kiểm tra, báo kết quả riêng của đọc mẫu và preview. Nếu báo thiếu bằng chứng, giữ JSON gốc và backup, không sửa ID tay. Cần xác minh hệ vật lý và hồ sơ hiện hành trước dùng thật.
- Khảo sát, game và các kiểm tra camera vẫn giữ ID legacy, không nới quyền. Legacy backup chỉ giữ lần trước theo code hiện tại; nếu backup bị ghi đè mất thì không thể khôi phục mẫu cũ bằng HF01. Hồ sơ dạy mới có scope nên preview có thể dùng lại sau relock tương thích.
- Rollback dùng cùng update.bat khi _update còn gói HF01; backup ngoài root. Không commit/push tự động.

## Test assets
SHA-256 ba750bc5499d6870c1f92e0412f794623e58059bd8a87c130d6badcff3a1a6fe

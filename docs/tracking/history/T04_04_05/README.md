# T04.04–05 candidate


## T04.04–05 — kho hiệu chuẩn candidate (05/12/2026)
Nền GitHub main `3aa78d9cc8c00b2c030fe37faa3dcbefb8a1ba17`; mốc nghiệm thu toàn nhiệm vụ gần nhất vẫn T02. E19: người dùng báo T04.02–03 preview E4→E5→Home `preview_ready`, 7 chặng, không lệnh; Home `[0,-pi/2,0,-pi/2,0,0]` khớp. Chỉ xác nhận phạm vi log, không suy ra camera occupancy, chuyển động thật, toàn T03/T04 hoặc tất cả kết nối đã đạt.
C04/C14, R07/R16, D03/D12: `calibration_store.py` là tầng lưu trữ JSON thuần, không UI/driver/planner/test. Kiểm schema/kiểu/finite của hồ sơ gắp, ghi atomically, lưu nguyên bytes hồ sơ trước mỗi lần dạy thay thế, kể cả registration mismatch. BaseRegistration lưu cặp binding/table hợp lệ theo registration_id trước bind/invalidate, giữ đường dẫn và .backup cũ; PickPlace lấy cặp lịch sử theo ID, vẫn qua HF01 verifier; không ghi lại taught.json khi đọc, không promote preview. Cặp sai ID/pose/scoped metadata bị từ chối. Không thay số đo, config, phép tính ID, route, safety, camera freshness hay authority. R03 planning_context chuyển T06, survey/snapshot/route/game dùng legacy ID đến ticket đúng phạm vi. Không tự xác nhận physical.
E20: xem `docs/tracking/history/T04_04_05/test_result.log`. Clone terminal bị DNS; nguồn kiểm qua GitHub connector, blob check trên máy người dùng, chưa kiểm toàn cây mã/Windows/full integration. Bộ dev HF01/T03.04 chưa có, chỉ bổ sung kiểm thử độc lập. Excel STALE; G03/T04 vẫn candidate chờ nghiệm thu và các caller theo phạm vi; R01/T12 chặn. Không commit/push tự động.

## Cách kiểm
1. Trước cập nhật chọn 3; chọn 1 khi PASS.
2. Khởi động, đọc mẫu đã lưu, preview E4→E5→Home giữ historical marker.
3. Không dạy lại nếu chỉ nghiệm thu regression. Khi thực sự xác minh và dạy mới qua UI hiện có, kiểm history/taught_<sha256>.json còn nguyên bản. Không tự chạy robot.
4. R01 authority chưa có; giữ chặn.

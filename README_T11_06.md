# T11.06 — Dọn hai thẻ giám sát dư thừa

Nền GitHub main: `bd9588a3b527f017727270d23dcef40c0bbfd0d1` (T11.05 đã lên main). Mốc nghiệm thu toàn nhiệm vụ gần nhất: V8.1-T02-accepted (`27206b46c60dab9e6e8c384290ec768c32951b1a`).

Dừng ứng dụng, giải nén vào gốc repo, chạy `update.bat --check`, rồi `update.bat --apply` nếu đạt. `update.bat --rollback` hoàn tác nếu chưa thay đổi tiếp. Không commit staging `_update/` hoặc backup. Không tự commit/push.

- `public/js/dashboard.js`: bỏ thẻ Xác minh tuyến và Gắp–đặt / game executor, bộ lọc, cập nhật trạng thái mới/cũ và log chuyển trạng thái của riêng hai thẻ. Chuyển sự kiện ROBOT/HARDWARE về nhóm game, không xóa sự kiện lỗi thực tế.
- `ui/workbench.py`: bỏ trường báo cáo `route_verification` và `cycle_execution` cùng các chuỗi mô tả chỉ phục vụ hai thẻ. Giữ lý do sẵn sàng thực tế, trạng thái hiệu chuẩn, thiết bị và cờ an toàn.
- Cập nhật ROADMAP, PROJECT_STATE, ARCHITECTURE, SYSTEM_DESCRIPTION, CHANGELOG, decisions, development_assets. Excel STALE.

Hai thẻ là báo cáo, không phải điều kiện điều khiển. Game bridge vẫn chưa có executor thật, tab 08 chưa tích hợp quan sát bàn thật và đánh giá tuyến mang quân. Không thay đổi admission, quyền ARM, luồng lệnh thiết bị, driver, tọa độ/hiệu chuẩn, tốc độ, Home, TCP hoặc thuật toán. Không tạo bằng chứng giả, không cấp quyền chuyển động. R01/T12 còn mở.

10/10 kiểm thử offline tập trung đạt trên fixture mô phỏng đoạn nguồn và updater. Đối chiếu các anchor với mã GitHub hiện tại, mỗi anchor có đúng một lần xuất hiện và các token báo cáo cũ không còn trong hai file sau biến đổi qua connector. Terminal clone GitHub không khả dụng do DNS. Local updater kiểm tra HEAD, blobs, Python compile, Node syntax toàn file và rà các tham chiếu trong mã thực thi tracked trước khi ghi. Chưa chạy toàn bộ browser/Gradio/Windows/runtime hoặc phần cứng. Chưa có full Development Assets tương ứng; bộ test riêng chỉ là supplement. Candidate, chưa ổn định.

# T11 — Dashboard giám sát kết nối (candidate)

Nền GitHub main: `5dfd82f01bc19655513ed3da6886274a8b262ba7`.
Mốc nghiệm thu toàn nhiệm vụ gần nhất theo PROJECT_STATE/AGENTS: T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`.

## Cập nhật trên Windows

1. Dừng Node server và Workbench; không cập nhật lúc hệ thống đang vận hành. Sao lưu staging cũ nếu còn cần. Kiểm tra `git status`, `git rev-parse HEAD`.
2. Trong thư mục gốc repository, tạo nhánh riêng: `git switch -c feature/t11-connection-monitor`.
3. Giải nén ZIP vào gốc repository (chứa `public`, `server`, `.git`), thay `update.bat` và thêm hai file trong `_update` (không xóa staging cũ).
4. Chạy `update.bat --check`. Nếu báo lỗi HEAD/blob/anchor/syntax, dừng và gửi log, không force/reset.
5. Chạy `update.bat --apply`; khởi động lại như cũ (`run_all.bat`), tải lại trình duyệt (Ctrl+F5). Không tự commit/push.
6. Nếu cần hoàn tác ngay khi chưa sửa các file đã áp dụng: dừng ứng dụng, `update.bat --rollback`.

## Phạm vi
- `public/index.html`: thay SVG robot 2D bằng 14 mục giám sát, giữ task/progress, bảng snapshot và lịch sử nước đi; bỏ hàng connection trùng lặp.
- `public/js/dashboard.js`: bỏ animation 2D, thêm theo dõi trạng thái, log theo thành phần và mức độ, giới hạn 300 dòng, xóa/lọc log. Không thay handler gửi lệnh game.
- `public/css/dashboard.css`: bố cục giám sát responsive theo giao diện tối hiện hữu.
- `server/game_manager.js`: thêm trường yoloVerified từ trạng thái đã có vào VISION_PREVIEW. Không thay luật/chuyển động/điều kiện thực thi.
- `ROADMAP.md`, `PROJECT_STATE.md`, `ARCHITECTURE.md`, `SYSTEM_DESCRIPTION.md`, `CHANGELOG.md`, `docs/tracking/decisions.md`: ghi candidate, kết quả kiểm thử và giới hạn; Excel STALE.

Nguồn thông tin: WELCOME, CLIENT_STATUS, ROBOT_READY (SystemStatus), VISION_PREVIEW, BOARD_STATE và sự kiện game hiện hữu. Sau mất kết nối dữ liệu thiết bị không còn được coi là live. Ngưỡng 15s health, 5s snapshot chỉ là nhãn freshness trên UI theo thời điểm trình duyệt nhận, không điều khiển robot. Log hiện tại là event/status tới dashboard, không phải toàn bộ console Python/Node hoặc log nội bộ từng hàm. Không có log quá khứ trước khi mở trang; không tự kết nối thêm thiết bị. Camera client online không xác minh USB/RealSense; snapshot chứng minh dữ liệu đã đến server, không phải health vật lý. Game executor vật lý chưa tích hợp theo mã nguồn nền; không cấp quyền hay loại bỏ guard.

## Kiểm thử
- Node --check đối với monitor mới: đạt.
- Python compile updater: đạt.
- 11/11 test logic monitor qua DOM giả lập: đạt (supplement riêng, không chép vào production).
- GitHub connector đọc thành công HEAD và nguồn/anchor. Terminal không clone được vì DNS; chưa chạy mã toàn file sau transform trên chính repo, --check tại máy người dùng kiểm chính xác HEAD/blob và Node syntax trước ghi. Chưa kiểm thử browser thật, Windows, thiết bị hoặc full runtime. Full Development Assets tương ứng không có sẵn; không thay bằng supplement. Chưa đánh dấu ổn định, không commit/push.

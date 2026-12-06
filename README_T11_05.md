# T11.05 – Loại bỏ chu trình gắp–đặt cũ và mô phỏng riêng

- Nguồn duy nhất: GitHub `duongnguyen27903/xiangqi_ur3e_production`, `main`, HEAD `754f17b6652883284d95c764ad0d5d18eade8398` (T11.04 đã áp dụng). Nghiệm thu toàn nhiệm vụ gần nhất T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`.
- Dừng mọi ứng dụng và phiên điều khiển thiết bị trước khi cập nhật. Giải nén ba file của ZIP vào gốc repository, chạy `update.bat --check`; nếu thành công chạy `update.bat --apply`. Không reset, không pull hay sửa commit tự động. `update.bat --rollback` hoàn tác các thay đổi của gói nếu các file chưa bị sửa tiếp. Không commit `_update/` hoặc thư mục backup.

## Xóa

- Tab 05 gắp–đặt cũ và tab 07 mô phỏng Dijkstra, cả navigation, callback và đối tượng runtime.
- `pick_place/hardware_cycle.py`, `pick_place/pick_place.py`, `pick_place/cycle_preflight.py`, `pick_place/cycle_preview.py`, `safety/safety_service.py` (chỉ có luồng executor cũ sử dụng), `simulation/pick_place_demo.py`.
- Không còn đọc hồ sơ tuyến `reviewed_routes` hoặc mẫu dạy riêng từ Workbench runtime, kể cả phân loại mẫu dạy sau lệnh tay gắp thủ công. Công cụ hiệu chuẩn độc lập vẫn có phần đo và phân loại riêng.

## Giữ lại / tách trách nhiệm

- Chuyển nguyên văn `_try_work` và `PhysicalTaskLock` từ file executor cũ vào `system/task_coordination.py`. Đây là cơ chế độc lập bảo vệ tác vụ và epoch quan sát camera, không phải chu trình gắp–đặt, không đưa vào driver. Game bridge nhận lock và provider báo cáo trạng thái thay vì đối tượng chu trình cũ; vẫn từ chối thực thi game thật khi chưa tích hợp.
- Tab 08, native path planner, camera/ONNX/YOLO XY, TCP/Z/Home, driver, phản hồi thiết bị và các công cụ hiệu chuẩn riêng giữ lại. `path_plan/path_search.py` là hàm tìm đường dùng chung, không phải mô phỏng; không xóa. Mô phỏng game phía Node và chế độ chẩn đoán riêng của tay gắp nằm ngoài hai tab được yêu cầu, không sửa. Giữ mọi file đo/log lịch sử và config.

## Vấn đề phát hiện riêng ở tab 08

Trong commit nền, `FixedPickPlaceCycle._scene()` trả về E4/B2 và timestamp viết cứng, không gọi snapshot_provider. Bộ đánh giá tuyến mang quân thật cũng chưa tích hợp. Không thể coi đó là cảnh thật. Gói xóa dữ liệu viết cứng và trả lỗi rõ ràng trước khi thực thi truy vấn hoặc phát lệnh thiết bị. Không thay bằng thuật toán, hồ sơ hoặc bằng chứng giả. Tab 08 vẫn có giao diện lập tuyến native chỉ đọc và mã chuỗi thao tác, nhưng nút chạy thật hiện phải báo blocked, không phải đã sửa xong. Không sử dụng chu trình thật trên bản cũ với dữ liệu giả. Giải quyết tích hợp scene thật và đánh giá tuyến là việc riêng, không hoàn thành trong đợt dọn code.

## Kiểm thử và giới hạn

13/13 test offline tập trung đạt, trên fixture cấu trúc, đoạn khóa tác vụ trích từ GitHub và dữ liệu giả không nối phần cứng. Các anchor thay đổi được kiểm tra số lần xuất hiện trên GitHub. Quét tham chiếu ở các module chính; updater bắt buộc kiểm tra HEAD, blob từng file đầu vào, compile toàn file Python đã biến đổi và rà mọi file thực thi được Git theo dõi ngoài staging/lịch sử/test trước khi ghi. DNS của terminal không clone được repo, full Development Assets đúng mốc không có trong Project; chưa chạy hồi quy toàn bộ, Windows/Gradio, UR3e, camera hay SUSGRIP thật. Excel STALE. Không commit/push hoặc tuyên bố ổn định. Bộ test phát hành riêng.

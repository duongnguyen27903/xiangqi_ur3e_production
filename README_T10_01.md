# T10.01 — kết nối trạng thái thật + mô phỏng gắp đặt độc lập

Bản candidate. Nền GitHub main: `6195ad1d39badcc3339787b70f044d8df8fad6a4`.

1. Dừng ứng dụng và các tiến trình game trước khi cập nhật.
2. Giải nén ZIP vào root repository đúng commit nền. Chạy `update.bat` chọn 3 để kiểm tra, sau đó 1 để áp dụng. Chọn 2 nếu cần hoàn tác trước khi thay gói staging. Không reset hoặc ghi đè các thay đổi nếu bộ cập nhật báo STOP.
3. Chạy ứng dụng như bình thường, kết nối UR3e và SUSGRIP bằng các công cụ hiện có. Game Server tự nhận WebSocket bridge. Dashboard game tách kết nối RTDE, kết nối SUSGRIP và khả năng gắp đặt. Nếu chưa có bộ xác minh tuyến vật lý, game vẫn không gửi lệnh chuyển động. Không mở khóa bằng cờ giả.
4. Tab `07 Mô phỏng gắp đặt` chọn nguồn và đích, bấm `Chạy mô phỏng` đúng một nút. Dijkstra đã có trong project được tách thành hàm đồ thị dùng chung. Demo có một vật cản minh họa E5, mặc định E4 → E6, không truy cập phần cứng hay dữ liệu hiệu chuẩn; đường ngắn nhất chỉ trong lưới mô phỏng.

21 kiểm thử tập trung, 9 kiểm thử updater, dựng tab cô lập Gradio 6.5.1 và kiểm tra cú pháp đoạn JS đều đạt. Chưa thử toàn bộ runtime hoặc robot thật. Xem docs/tracking/history/T10_01 sau khi cập nhật. Không đưa bộ test vào runtime. R01/T12 vẫn chặn chuyển động chưa được xác minh; không coi T10 đã hoàn tất.

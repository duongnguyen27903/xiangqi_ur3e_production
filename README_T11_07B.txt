T11.07B — XÓA HỆ THỐNG ĐỊNH DANH HIỆU CHUẨN CŨ (CANDIDATE)
Nguồn duy nhất: https://github.com/duongnguyen27903/xiangqi_ur3e_production
Nền main: fb4762809a333f68bd800703936d1aa27c58a485
Mốc nghiệm thu đầy đủ cuối cùng được ghi nhận: V8.1-T02 (27206b46c60dab9e6e8c384290ec768c32951b1a).

Đây là updater ứng viên, không phải bản đã nghiệm thu. Không ghi đè bằng ZIP cũ.
Dừng toàn bộ ứng dụng, tool hiệu chuẩn, robot client trước khi cập nhật. Giữ robot ở trạng thái dừng an toàn theo quy trình tại chỗ. Giải nén vào đúng thư mục gốc checkout. Có Git và Python với PyYAML (dùng môi trường .venv nếu có). Không chạy bất kỳ test hay thiết bị khi khởi động ứng dụng.

1. update.bat --check
2. Nếu CHECK OK: update.bat --apply
3. Kiểm tra thay đổi bằng git status / git diff. Chưa tự commit hoặc push.
4. Nếu cần hoàn tác: update.bat --rollback (từ chối nếu file đã thay đổi kể từ lúc áp dụng).

Phạm vi: xóa module calibration_data/identity.py, toàn bộ sinh/đối chiếu registration_id, calibration_ids, camera profile/lock IDs, tra cứu lịch sử theo ID, reuse/rebind và caller cũ; bỏ lớp RouteCandidate và scene_from_snapshot không có caller hiện hành, bỏ bộ cài tách calibration cũ có thể đưa ID trở lại. Không xây hệ thống ID mới. Giữ ID giao dịch, plan token một lần, cycle_id, Modbus ID và các định danh giao thức không thuộc hiệu chuẩn. Hash trong updater dùng kiểm tra bản nền và backup; không phải điều kiện runtime. Hash route chỉ còn để ghi log, không phải định danh hiệu chuẩn hoặc phép chạy.

Chuyển dữ liệu một lần: giữ nguyên số đo, pose, ma trận, các mẫu đã lưu nếu còn bằng chứng nguồn và offset phù hợp. Đọc các hash/profile cũ một lần để xác định đúng nguồn ảnh/dữ liệu gốc trước khi bỏ chúng khỏi file hiện hành; KHÔNG yêu cầu registration_id cũ trùng. Nếu hồ sơ grasp không đủ bằng chứng chuyển đổi, nguyên bản lưu trong backup và không được nhận là mẫu hiện hành. Không sửa lịch sử và log cũ; verified.json cũ không có geometry không được tự coi là bằng chứng mới. Ghi chú vật cản được giữ. Backup nguyên byte trong .git/t11_07b_backup/original (đường dẫn thực được in ra khi apply). Không tự xóa file khác.

Giữ các điều kiện thiết bị và kiểm tra tính hợp lệ dữ liệu hình học, TCP, Home, phản hồi và trạng thái ảnh. Không dùng ID giả, không cấp quyền motion. _scene() của FixedPickPlaceCycle vẫn báo chưa tích hợp dữ liệu thật và không chạy thiết bị; không phải nhiệm vụ này. Không tự chạy robot hay kết nối camera.

Giới hạn xác minh: đã truy xuất HEAD, cây mã GitHub, các file/symbol liên quan bằng connector. Terminal GitHub DNS không clone được; chưa thực thi biến đổi trên checkout toàn phần, chưa chạy Windows/Gradio/hardware, thiếu full Development Assets tương ứng. 14/14 kiểm tra cô lập trên dữ liệu tổng hợp/fixture đạt; chính updater compile tất cả Python được track và audit các tham chiếu ID trong source khi --check. Nếu anchor/blob/ref/dữ liệu không khớp, dừng trước khi ghi. Không được bỏ qua lỗi để ép chạy. Tài liệu lịch sử và staging _update cũ ngoài runtime không được audit như mã hiện hành. Excel tracker STALE. Xem supplement riêng nếu cần test development.

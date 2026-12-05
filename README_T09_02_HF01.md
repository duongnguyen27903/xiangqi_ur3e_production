# T09.02 HF01 — Dùng lại hai mẫu gắp–đặt đã lưu
Nền main `ea67c9f654fa8063182cda1b71ea7101704ac1f2` (t09_2), mốc nghiệm thu toàn ticket T02. Candidate, chưa nghiệm thu thực tế.

## Cài bản vá
Dừng ứng dụng; giải nén vào gốc checkout của commit nền, trên nhánh phát triển riêng. Chạy `update.bat`, chọn 3 kiểm tra SHA/anchor/compile, sau đó 1 apply. 2 rollback mã nguồn (không tự hoàn tác dữ liệu hiệu chuẩn được ghi sau khi cài). Backup trong `_update/backup_T09_02_HF01`. Không commit `_update/` hoặc bộ test. Không chạy lại setup. Không reset mã khi check báo khác.

## Sử dụng
Khởi động như trước. Dashboard → 1. Dạy pose gắp và đặt. Tắt gửi game, DISARM. Chỉ nếu bố trí vật lý và hai mẫu đã được kiểm chứng vẫn còn hiệu lực, chọn checkbox xác nhận bố trí không đổi rồi bấm **Dùng lại hai mẫu đã lưu (không chuyển động)**. Chương trình đối chiếu đủ ID phạm vi hoặc cặp bảng/binding lịch sử, giữ nguyên hai mẫu và thông số, lưu bản gốc vào history, liên kết hồ sơ vào registration hiện tại. Không phải dạy lại, không cần lặp thao tác nếu ID vẫn khớp. Nếu thiếu bằng chứng hoặc khác dữ liệu, giữ nguyên hồ sơ và báo lỗi. Không tự sửa ID trong JSON. Nếu thất bại, gửi JSON lỗi và đối chiếu hồ sơ gốc + binding/bảng 90 ô hiện tại/lịch sử (không cần gửi IP hoặc secret).

Thử nút Chuẩn bị tuyến nguồn → đích theo quy trình T09 hiện hành; kiểm tra `coordinator_stage=native_candidate_prepared` nếu mọi điều kiện khác đạt. Motion vẫn bị chặn do reviewer/authority chưa có. Không coi matching hash là kiểm chứng phần cứng. Không thay 175 mm TCP, 5.75 mm datum, 4.8 mm minimum, +1 mm release, 1 mm tolerance, cấu hình, driver hoặc safety gates.

## Phạm vi kiểm thử
9/9 anchor được kiểm trực tiếp trên GitHub; full calibration_identity.py khớp SHA-1 blob `40f30c0ddac2784ea9e27c47b3e651df2bf3b4af`, transform và compile thành công. 16/16 test dữ liệu tổng hợp; 8/8 test updater trên filesystem giả lập + 1/1 regression Git thật với staging đã track. Không chạy toàn app, không truy cập robot/camera/gripper; terminal không clone được vì DNS. Các file còn lại được xác minh blob và compile tại máy người dùng khi check. Development Assets đầy đủ khớp T09.02 không có trong Project, chỉ có supplement cũ; bản này chỉ cung cấp supplement mới. Excel STALE. Không commit/push.

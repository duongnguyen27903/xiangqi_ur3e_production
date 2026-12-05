# T10.02 — Cập nhật đồng bộ kết nối và hiệu chuẩn

**Candidate từng phần, không phải bản đã nghiệm thu chạy game thật.**

Nền GitHub `main` / `ab9526971e300b12a9b3df1161923eb3c70f01cc` (T10.01). Mốc nghiệm thu toàn ticket gần nhất T02 (`27206b46c60dab9e6e8c384290ec768c32951b1a`). Không dùng ZIP V7.

## Áp dụng một lần

1. Dừng cả server Node và tiến trình vision/Gradio, xác nhận không có chu trình chuyển động đang thực hiện. Không ngắt COM khi tay gắp đang giữ vật.
2. Giải nén `update.bat` và `_update/` vào **thư mục gốc repository đang dùng**. Chấp nhận thay bộ staging cập nhật cũ; không xóa các thư mục backup cũ.
3. Chạy `update.bat`, chọn `1` (Apply). Updater kiểm HEAD (nếu có `.git`), kiểm toàn bộ Git blob gốc được sửa, compile toàn bộ Python sẽ thay đổi trước khi ghi, lưu backup nguyên bytes. Nếu có xung đột, dừng và giữ file; không reset Git. Chọn `3` để chỉ kiểm tra; chọn `2` để hoàn tác T10.02 khi các file sau cập nhật chưa bị sửa.
4. Kiểm tra `config/susgrip_connection.yaml`: bản cập nhật dùng đúng mặc định trên GitHub `COM3`, slave `2`, `115200`, `auto_connect: true`. Nếu cổng thật khác, chỉnh cổng trước khi khởi động. Không cần cài lại môi trường. Chạy `run_all.bat` như cũ.
5. Startup thử mở SUSGRIP một lần bằng lệnh đọc Modbus, không đóng/mở ngón, không ghi firmware/offset/tốc độ, không xóa lỗi, không tự reconnect. Nếu COM bị chiếm, sai cổng hoặc lỗi đọc, xem `SUSGRIP startup` trên console hoặc tab 04. Có thể dùng nút Kết nối thủ công sau khi xác định lỗi. Không cần bấm Kết nối lại nếu phiên đã mở.
6. Trong Dashboard, mở khu vực Game thật và bấm **Đọc trạng thái chi tiết**. `status.arm`, `status.gripper`, `status.admission` là dữ liệu đọc và điều kiện ứng dụng riêng biệt. Không cần game WebSocket hoạt động để đọc bản báo cáo này.
7. Với `registration_id` lệch, vào **05 · Gắp đặt → 1. Dạy pose gắp và đặt → Xem mẫu đã lưu**. Xem `profile_status.reuse_evidence_available`. Nếu true, xác nhận thực tế rằng bàn, robot, TCP/ngón gắp, tay gắp, quân và các mẫu giữ/thả vẫn không đổi; tắt gửi game, DISARM, dùng nút **Dùng lại hai mẫu đã lưu (không chuyển động)** đã có. Hồ sơ cũ được lưu nguyên bytes, pose không đổi, chỉ liên kết lại ID có bằng chứng. Nếu false, xem `reuse_error`: không tự sửa ID, không dạy lại khi chưa xác định lý do.

## Phần khôi phục hiệu chuẩn

Đối chiếu GitHub đã tái tính đúng hai digest sau bằng các input thật:
- `board_session.json`: `94b8b42afee448f40271e68a1017d4a8471734489169795e8993c497b8040737`.
- `board_session_backup.json`: `71b8d5eb65b060654f6cab9d6047d7d216d89094ed0f8931f03be812bb2e40eb`.
- `binding.a0=P3`; cùng dataset SHA-256 `f17fb97357ae70da6697be33b99b193fc47c3d5b8dfe7584a49769ea3b49a5f6`, `geometry_version=rectangle_flat_contact_v2`, contact Z `5.75` mm, quân cao `10.0` mm.

T10.02 không tự tạo bảng lịch sử giả. Nếu thiếu cặp lưu trữ gốc, `BaseRegistration.historical_pair()` dùng đúng khóa ảnh backup trên máy, xác minh ID cũ bằng SHA-256, tái tính bảng 90 ô và scope vật lý từ dữ liệu đo, kiểm các offset gốc của hai mẫu, lưu provenance `reconstructed_camera_backup` khi người vận hành xác nhận tái sử dụng. Chỉ sai một đầu vào hoặc cặp lưu trữ nguyên gốc tồn tại nhưng không hợp lệ thì từ chối. Chưa biết file backup local của máy người dùng có trùng dữ liệu GitHub không.

## Phần chưa hoàn tất

- `authority=None` vẫn là blocker thật. `SafetyService.authority_status()` phân biệt thiếu provider và thiếu interface `prepare()`/`prepare_observed_candidate()`. Không có implementation xét duyệt tuyến vật lý độc lập trên commit nền; log pick/place `last_cycle_preflight.json` vẫn `motion_authorized=false`, `real_collision_validated=false`, `motion_command_attempted=false`. Không gán True, không sử dụng preview thay quyền thực thi, không thêm provider giả. Game thật chưa thể chạy cho đến khi provider thật và bằng chứng vật lý được cung cấp.
- B02 guard nguyên trạng: phiên hardware chặn các thao tác cánh tay độc lập, bao gồm native preview vốn mở RTDEControl. Auto-connect mặc định sẽ làm guard này có hiệu lực ngay; nếu làm việc theo luồng khảo sát độc lập, dùng quy trình trả quyền/ngắt phiên khi xác nhận tay gắp rỗng, robot đứng yên, hoặc đặt `auto_connect: false` trước khi mở ứng dụng. Không gỡ khóa tài nguyên hay giả trạng thái READY.
- Không tự xác nhận bố trí vật lý, không đổi dữ liệu hiệu chuẩn, TCP/Home, tốc độ, lệnh thiết bị, các ngưỡng, điều kiện thực thi, stop/recovery hoặc luật game. Không tự commit/push.

## Kiểm thử

30/30 kiểm tra tập trung offline: 25 test logic method/updater dùng fake, 5 test khôi phục ID và offset với input khóa ảnh/pose đo thật từ GitHub, thuật toán hình học trích và fixture nhất quán. Không phải full tree/runtime integration hoặc thử phần cứng. Terminal không resolve github.com, nguồn đọc qua GitHub connector. Updater sẽ compile toàn bộ file đã biến đổi trên bản local. Chưa full Development Assets khớp T10.01 (Project hiện chỉ có T02/T03), chưa Windows/Gradio/Node/UR3e/SUSGRIP thật. Excel STALE. Bộ test bổ sung riêng, không giải nén vào Production hoặc setup/startup.


### T10.02 HF01 — updater packaging correction
- Base unchanged: `ab9526971e300b12a9b3df1161923eb3c70f01cc`; last accepted whole ticket T02. Corrected the truncated 34-character Git blob pin for `robot_controller/gripper_session.py` to the full 40-character SHA-1 returned by GitHub. All 19 pinned paths cross-checked against GitHub Contents at the base commit. Added manifest format validation and expected/actual SHA diagnostics; no relaxed blob checks, no production Python changes relative to T10.02. No device/runtime execution, no new motion authority or physical acceptance. Excel STALE.

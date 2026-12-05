# T03.02 — Quản lý lỗi phiên tay gắp (review)

Nền: `main` commit `66b6a373dafc6247b1a390ce7bb6113866b199cc` (`start t03`), truy xuất qua GitHub connector. T02 accepted và T03.01 được người dùng báo các thành phần vẫn hoạt động ổn. Không coi T03 đã đạt toàn bộ. So sánh HEAD trước/sau T03.01 xác nhận ba file mã, tài liệu và một số dữ liệu đo/báo cáo đã được cập nhật trên GitHub; dữ liệu này không thuộc bản sửa T03.02.

## Phạm vi C02/C03; D04/D05/D10/D11; G04; E11/E12

- `robot_controller/resource_manager.py` (blob nền `1eb32c832fd231ce9170226e9ff2a7e7632771b9`): `GripperState.command_pending`, `ResourceManager.command_started`, `command_acknowledged`, `mark_uncertain`, `disconnected`. Xác nhận chỉ khi có lệnh đang chờ, giữ uncertain sau close không xác minh hoặc lỗi. Đây là trạng thái trong tiến trình, không phải chức năng an toàn phần cứng; không tồn tại xuyên restart.
- `robot_controller/gripper_session.py` (blob nền `e1dfe611d1fb982f67cfc3b06baefe805bb4e737`): `connect`, `move`, `disconnect`, `close`. Nếu cleanup kết nối thất bại hoặc disconnect/close thất bại, giữ chặn phần mềm; sau lệnh kiểm tra lại verified/normal_mode/ready, chỉ xác nhận khi report đã tạo. Không tự phát lại lệnh; không thêm ghi Modbus, không thay driver, TCP, Home, tốc độ, model hoặc calibration/config. Khi transport đã mất và không thể xác minh trạng thái, có thể không khôi phục bằng UI; cần kiểm tra thiết bị theo quy trình phòng lab, không tự reset để bỏ chặn. Không khởi động lại để xóa lỗi.
- Không đổi chính sách blocks_arm: phiên hardware hoặc uncertain vẫn chặn các thao tác cánh tay độc lập đã có guard. Không bỏ xác nhận, stationary, publishing/reserved hoặc route authority. Không tạo cơ chế safety-rated hay quyền đa tiến trình.

## Rà soát caller (source đọc từ GitHub, không chạy UI)

- app.py tạo ResourceManager và truyền chung RLock cho GripperSession/HardwareCycle; corner_execute, grid_execute kiểm tra publishing, reserved và blocks_arm. grip_action có work_lock, giữ game reservation cho thao tác không phải read. HardwareCycle.run lấy work_lock và grip.lock (cùng RLock trên app), chặn authority thiếu/uncertain. SupervisedGameBridge.execute/readiness/ARM giữ work_lock; STOP/cancel đi qua khóa phiên game. Không chỉnh các caller này.
- B02/R05: PickPlace.preview và PrecisionPreview.plan dùng RTDEControl, không phải chỉ RTDEReceive; Reachability.run cũng mở control. Việc một preview không phát lệnh motion không chứng minh mở control vô hại trong mọi trạng thái tay gắp. Các guard chưa đồng nhất; không tự gỡ blocks_arm hay thêm điều kiện không có căn cứ. Tiếp tục đối chiếu ở T03/T06/T07.
- B05: manual/game còn guard publishing và reserved. ARM của bridge có thể chờ work_lock, ảnh cũng dùng khóa này. Chưa chứng minh đáp ứng thời gian, tránh tháo khóa trước T08/T10. Không xác nhận mọi caller động, legacy, cross-process.
- R04/R05 vẫn mở, G04 chưa đạt toàn bộ, T12 vẫn chặn.

## Bằng chứng

- E11: báo cáo người dùng "các thành phần vẫn hoạt động ổn" ở T03.01, không suy diễn nghiệm thu toàn bộ motion.
- E12: hai blob nền đối chiếu byte chính xác với GitHub, bộ Development Assets T03.01 đối chiếu SHA-256 ZIP và 47 file manifest. AST hai module candidate đạt. 13/13 test T03.01 chạy trên baseline, 23/23 test T03.01 + T03.02 chạy trên candidate với fake driver, stub import SUSGRIP và validation integer tương đương. Xem test_result.log. Các test mới: unverified close, simulation, cleanup failure, disconnect/close failure, mất normal mode, report failure, ack không pending, pending sai mode và ack hợp lệ.
- Terminal không resolve được github.com; GitHub connector đọc file được nhưng chưa checkout toàn bộ tree. Không dùng ZIP V7. Không chạy full suite 320 test T02, integration UI/WebSocket, Windows, thiết bị thật. 299/320 và 21 lỗi cũ chỉ là lịch sử. Chưa cập nhật Excel, được đánh dấu STALE. Chưa commit/push.

## Bàn giao

Gói update dùng tên cố định `update.bat`, `_update/`; kiểm tra nền file/commit, sao lưu ngoài root, rollback; không tự tạo nhánh. Chỉ chạy sau khi đã dừng app/server và thiết bị ở trạng thái an toàn theo quy trình phòng lab. Trình cập nhật không điều khiển thiết bị hay chạy test. Không đưa `_update/` hoặc Development Assets lên production. Các file tài liệu sống/tracking cập nhật cùng mã.

- Trình cập nhật: kiểm 15 anchor trên GitHub (mỗi anchor đúng một lần); test fixture tổng hợp với 2 module nền khớp blob: plan 18 file, apply, rollback, từ chối áp lại/ghi đè source và caller đã đổi đều đạt. Không chạy BAT Windows hoặc áp trên toàn checkout thật.

# T10.20 — Game Server điều phối, bỏ xác nhận từng nhiệm vụ

**Trạng thái: candidate, chưa nghiệm thu.**

- Nguồn: https://github.com/duongnguyen27903/xiangqi_ur3e_production
- Nền: main `3d815fb77a9566c25a9a50040a5d21d85b39d9c8`.
- Mốc nghiệm thu toàn nhiệm vụ gần nhất: T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`.
- Nhánh local riêng khi áp dụng: `cleanup/t10-20-game-server-control`.

## Phạm vi

1. Bỏ công tắc gửi trạng thái vào game và toàn bộ khối Game thật / đọc task / đọc trạng thái chi tiết trong app.py. Không bỏ camera, RTDE telemetry hoặc trạng thái thiết bị độc lập.
2. Camera gửi snapshot hợp lệ tự động, giữ kiểm tra tuổi ảnh, khóa hình học, thời kỳ tác vụ và đối chiếu nhận diện. Game Server là nơi quyết định trạng thái trận đấu và lượt đi. Khi một phiên hardware đã được cấp quyền, công cụ điều khiển thủ công không chen lệnh.
3. Bỏ hàng chờ task cục bộ, API describe/execute cũ và hàm chuyển tiếp execute_game_move; không còn hướng dẫn sang Workbench xác nhận task. Giữ decode_move thuần.
4. Bỏ tham số publishing từ các callback/app và giao diện dịch vụ được rà soát. Giữ xác nhận dành riêng cho thao tác thủ công ngoài trận, kiểm tra thiết bị và tuyến vật lý; không dùng confirmed=True giả, không xóa interlock.
5. Game bridge v2 chưa có bộ thực thi game thật: gửi trạng thái pick_place=false và từ chối yêu cầu thật, không phát lệnh hoặc báo hoàn thành giả. HardwareCycle.run() trên nền hiện hành vẫn là hàm báo blocked; chu trình fixed-Z chưa được kết nối với game. Ăn quân tự động chưa triển khai; không yêu cầu người chơi lấy quân bị ăn giúp robot. Mô phỏng giữ nguyên.
6. Xác nhận cấp quyền lúc bắt đầu phiên vật lý và xác nhận phục hồi sau lỗi vẫn giữ; xác nhận tự động từ thiết bị/camera không phải thao tác người dùng. Bản này **không hoàn thành game thật tự động**.

## Cập nhật local

1. Dừng ứng dụng Python và Node; dừng robot bằng quy trình vận hành tại lab và xác nhận thực tế trước khi cập nhật phần mềm. Không thử cập nhật giữa một trận hoặc chu trình.
2. Giải nén gói vào thư mục repo (cùng cấp app.py). Có thể thay staging `_update/apply.py` và `update.bat` cũ. Không xóa dữ liệu hiệu chuẩn. Không dùng repo ZIP cũ làm nền.
3. Trong terminal Windows tại repo, chạy `update.bat --check`. Nếu báo sai HEAD/blob hoặc phát hiện caller chưa rà soát, dừng; không sửa pin cho qua.
4. Chạy `update.bat` hoặc `update.bat --apply`. Updater kiểm tra lại, tạo nhánh riêng nếu đang ở main, lưu backup, rồi sửa file. Không commit/push.
5. Kiểm tra `git diff` và chạy lại ứng dụng theo quy trình hiện có. Không dùng cập nhật này làm căn cứ cho phép robot chạy thật.
6. Hoàn tác: `update.bat --rollback` (chỉ khi các file đã sửa vẫn khớp bản updater tạo). Nhánh giữ nguyên. Nếu muốn áp dụng lại, sau khi rollback hãy lưu riêng thư mục `_update/backup_t10_20` rồi mới chạy lại.

## File thay đổi

9 mã runtime: `app.py`, `robot_controller/supervised_game.py`, `game_cycle.py`, `gripper_session.py`, `safety_service.py`, `hardware_cycle.py`, `fixed_pick_place_cycle.py` (6 file trên cùng thư mục robot_controller), `server/game_manager.js`, `public/js/dashboard.js`.

12 tài liệu: `AGENTS.md`, `ROADMAP.md`, `PROJECT_STATE.md`, `CHANGELOG.md`, `ARCHITECTURE.md`, `SYSTEM_DESCRIPTION.md`, `docs/tracking/D10_motion_gate_policy.md`, `decisions.md`, `issues.md`, `journal.md`, `acceptance.md`, `development_assets.md` (5 file cuối cùng trong docs/tracking). Cập nhật chú thích hiện trạng, không xóa lịch sử; workbook Excel chưa đồng bộ.

## Kiểm thử và giới hạn

- GitHub connector đọc HEAD, các tài liệu quản trị và mã nguồn ảnh hưởng; xác minh blob và số dòng của các vùng chỉnh sửa.
- Terminal không phân giải được github.com nên không tải toàn cây Git. Updater kiểm tra HEAD/blob cho 21 file; kiểm compile Python, Node --check và quét dấu vết runtime ở máy người dùng trước khi ghi. Chưa thực hiện các kiểm tra toàn cây đó tại đây.
- 15/15 kiểm thử ngoại tuyến đạt, gồm 9 kiểm thử cầu nối (đoạn dòng 1–205 chép từ GitHub, phần cuối bị thay thế hoàn toàn dùng dòng đệm) và 6 kiểm thử công cụ cập nhật. Thiết bị và WebSocket giả lập, không có lệnh thật. Bộ bổ sung test phân phối riêng, không đưa vào runtime.
- Chưa có Development Assets đầy đủ tương ứng HEAD; T02/T03.02 có sẵn nhưng cũ hơn. Chưa kiểm toàn Gradio/Windows/Node game integration hoặc robot, chưa nghiệm thu. R01/T12 còn mở. Không thay đổi Z, Home, tốc độ, TCP, dữ liệu hiệu chuẩn hay firmware.

## HF01 — sửa lỗi preflight

- Người dùng báo `STOP: Unreviewed runtime caller/token: app.py: publishing`. Nguồn GitHub đúng blob: `app.py` dòng 1192 còn `, publishing` có dấu cách, trong khi thay thế cũ chỉ xử lý `,publishing`. Sửa đúng chữ ký hàm bằng anchor dòng đã pin; giữ nguyên kiểm tra toàn cây.
- `update.bat` giữ cửa sổ khi lỗi hoặc khi chạy bằng nhấp đúp không đối số; giữ mã thoát. Audit báo thêm số dòng. Không sửa pin hoặc logic chuyển động.
- Gói HF01 thay thế gói T10.20 trước. Chạy `update.bat --check` trước; nếu STOP thì gửi log, không bỏ kiểm tra.
- Kiểm thử bổ sung dùng chữ ký và vùng chỉnh sửa đúng dòng từ GitHub, với fixture cô lập; không phải full runtime.
- Kết quả HF01: 16/16 test offline đạt (15 cũ + 1 regression chữ ký/callback); rà văn bản app.py chính xác từ GitHub không còn token publishing/publish_game sau chỉnh sửa. Chưa chạy toàn app/Windows/robot; chưa nghiệm thu.

## HF02 — lỗi Git status

- GitHub main được xác minh lại: `3d815fb77a9566c25a9a50040a5d21d85b39d9c8`; mốc T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`.
- Lỗi người dùng: `STOP: Tracked local changes: M _update/apply.py`. Git trả ` M _update/apply.py`; helper cũ strip() mất cột đầu, làm p[3:] thành `update/apply.py`. HF02 dùng porcelain v1 -z --no-renames, giữ cột trạng thái, kiểm cả hai phía đổi tên và chặn xung đột. --check và --apply đều kiểm tracked runtime sạch. Không đổi pin, biến đổi runtime, thiết bị, điều kiện an toàn hay update.bat HF01.
- 29/29 test offline đạt (16 HF01 + 13 kiểm thử trên repository Git tạm). Không kiểm Windows/robot hoặc toàn runtime; không commit/push; Excel STALE.
- Giải nén đè staging, chạy `update.bat --check` rồi `update.bat`. Không reset, stash, commit hoặc xóa local edits để vượt lỗi.

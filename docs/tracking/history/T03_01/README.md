# T03 bước 1 — Resource ownership (review)

- Repo: https://github.com/duongnguyen27903/xiangqi_ur3e_production
- Nền: `main`, `f7d664c3e05416d3c671acf6eda7d930f81634d9` (`add guide`). T02 accepted đối chiếu `27206b46c60dab9e6e8c384290ec768c32951b1a`. Compare: HEAD ahead 1; tài liệu/tracking thêm, hai báo cáo board_test thay đổi, không có Python vận hành thay đổi.
- Nhánh local dự kiến `refactor/t03-resource-ownership`, chưa tạo trên GitHub, chưa commit/push.
- Scope: T03/C02/C03, R04/R05, D05/D08/D09/D10, L01/L02/L04/L05, G04/E10. Chưa đối chiếu toàn bộ ID file F-xxx; chưa cập nhật workbook, đánh dấu stale.

## Code thay đổi
- `robot_controller/resource_manager.py` (mới): quản lý một phiên gripper, trạng thái immutable config/uncertain, RLock dùng chung.
- `robot_controller/gripper_session.py`: inject ResourceManager; giữ constructor cũ, config/uncertain đọc qua property; giao tiếp, lệnh và kiểm tra vật lý vẫn trong session. Blob gốc đối chiếu chính xác `e82d390fbf657c2c5d1fad42433c0b934dd273a4`.
- `app.py`: thay 3 anchor duy nhất đã kiểm tra qua GitHub blob `ce3d6b05c10759574865cb5a6f6a99e858eae750` để dùng một manager. Chưa áp vào full source ở môi trường này.
- Không sửa `hardware_cycle.py`, `pick_place.py`, `supervised_game.py`, driver SUSGRIP/UR3e, UI handlers, config, calibration, setup/startup. HardwareCycle lồng hai khóa cùng RLock vẫn reentrant. Các caller hiện hữu dùng work_lock không đổi. Không cấp quyền tuyến mới, không bỏ blocks_arm hay xác nhận. Camera vẫn chờ work_lock (T08); R04/R05 mở.

## Kiểm thử E10
- 13/13 test mới đạt trên hai module candidate, fake driver; dependency SUSGRIP thay bằng stub import từ chối factory thật, hàm integer chép theo source GitHub. Không chạy driver thật. Log đính kèm.
- AST hai module mới/sửa và test đạt. 3 anchor app.py đã xác minh duy nhất; toàn bộ AST app chỉ được chạy khi apply script đọc đúng checkout. Không clone được GitHub qua terminal (DNS). Không chạy full suite, chưa chứng minh toàn bộ caller, cross-process, camera, game, UI/Windows, phần cứng. Kết quả 299/320 lịch sử T02 không phải test mới. Không tự nghiệm thu T03/T12.
- Bộ test T02 ZIP SHA256 đúng manifest GitHub; từng file trong manifest được xác minh. ZIP review riêng giữ test T02, thêm test mới; không đưa test vào runtime hoặc commit production.

## Bước sau
- Trên bản clone phát triển cách ly thiết bị, áp candidate, chạy suite offline, rà callback/WS/JS và đối chiếu 21 lỗi baseline. Giữ R05/B02/B05 đến khi xác minh phương án thay thế. Chỉ nghiệm thu bước 1 sau khi người dùng xác nhận phần mềm, và tiếp tục T03 trước khi đóng ticket.

## Quy định tài liệu sống bổ sung
- Thêm `SYSTEM_DESCRIPTION.md`: mô tả hệ thống T02, luồng camera/game/thiết bị, dữ liệu, setup, hạn chế và delta candidate T03. Căn cứ source/tài liệu GitHub và inventory T02; chưa rà toàn bộ tree.
- Cập nhật `AGENTS.md` buộc đọc và cập nhật tài liệu cùng mỗi nhiệm vụ; `README.md` dẫn tới tài liệu. Chỉ áp khi chạy script trên checkout đúng commit. Chưa cập nhật GitHub trực tiếp.

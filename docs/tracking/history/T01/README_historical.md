# Xiangqi UR3e | V8 Core Refactor

Baseline: 2026-12-05. Source gốc: `xiangqi_ur3e.zip`. Chưa chỉnh source gốc. Bộ hồ sơ này dùng để theo dõi từng bước, không phải bản triển khai robot.

## Nguồn trạng thái chính

`V8_Project_Tracker.xlsx` là sổ theo dõi chính thức của phiên làm việc. Cập nhật trạng thái nhiệm vụ, file migration, vấn đề, quyết định, nghiệm thu và nhật ký trong cùng workbook. `inventory/` là ảnh chụp kỹ thuật sinh từ source; không dùng để nhập trạng thái thủ công. Giữ bản workbook cập nhật cùng source trong repository, ví dụ `docs/tracking/`. Khi tiếp tục ở chat mới, cung cấp workbook và source mới nhất; không giả định trợ lý tự đồng bộ file cục bộ hoặc nhớ toàn bộ trạng thái.

## Quy ước ID và trạng thái

- Cxx: thành phần; F-xxx: file baseline; Txx: nhiệm vụ; Rxx: vấn đề; Gxx: tiêu chí nghiệm thu; Dxx: quyết định; Lxx: luồng; Exx: bằng chứng.
- Chưa làm → Sẵn sàng → Đang làm → Chờ review → Đạt. Chặn có lý do rõ ràng, chỉ bỏ khi điều kiện tương ứng đã được đáp ứng. Không tự đóng nhiệm vụ phần cứng bằng mock.
- Giữ ID file khi đổi tên/di chuyển bằng cách cập nhật mapping cũ→mới có kiểm tra; scanner chỉ tự giữ ID theo path, path mới mặc định được cấp ID mới. Không tái sử dụng ID đã nghỉ.
- Phân loại xử lý file là đề xuất, không phải kết luận file có thể xóa. Kiểm caller, data consumer, config path, launcher, test và tài liệu trước khi archive/delete.

## Vòng lặp mỗi ticket

1. Chọn ticket sẵn sàng; kiểm dependency, blocker và các quyết định cần thống nhất.
2. Chốt phạm vi: file/symbol nguồn, trách nhiệm đích, hợp đồng input/output, những điều không được đổi; ghi hash/commit trước sửa.
3. Sửa một nhóm trách nhiệm, giữ compatibility shim nếu cần; ghi danh sách file đổi, lý do và các caller chuyển.
4. Chạy test offline đã được xác minh không phát lệnh thiết bị, quét AST/import và so sánh baseline; ghi lệnh, kết quả, lỗi còn lại. Không chạy script có thể điều khiển robot trong quá trình refactor offline.
5. Review kết quả, cập nhật ticket, issue, gate, file map và nhật ký; chỉ đánh dấu Đạt khi đủ bằng chứng. Lưu snapshot source/workbook cùng phiên bản, rollback bằng commit hoặc bản sao trước sửa.
6. Chọn ticket tiếp theo theo dependency. Không dùng phần trăm ticket để suy ra mức sẵn sàng robot thật.

## Dữ liệu kỹ thuật

| File | Nội dung |
|---|---|
| baseline.json | Hash ZIP, số lượng file, symbols, imports, calls |
| files.csv | ID, đường dẫn, kích thước, dòng, SHA-256 từng file |
| file_ids.json | Mapping ID ổn định theo path |
| symbols.csv | Class/hàm Python, scope, dòng đầu/cuối |
| imports.csv | Import Python theo vị trí, đích nội bộ hoặc external/stdlib |
| local_edges.csv | Cạnh import nội bộ đã gom theo cặp file |
| calls.csv | Biểu thức gọi Python kèm scope và dòng, chưa resolve runtime |
| ui_callbacks_candidates.csv | Candidate binding Gradio trong app.py, cần review |
| js_import_candidates.csv | Candidate import/require JS bằng regex |
| parse_errors.csv | Các lỗi parse Python |

Quét source ZIP có một thư mục gốc bằng Python 3.11+ (không import/chạy code dự án):

```sh
python build_inventory.py xiangqi_ur3e.zip inventory_next
```

Để giữ ID theo path, copy `inventory/file_ids.json` sang `inventory_next/file_ids.json` trước khi chạy. Giữ nguyên baseline để so sánh. Các file nhị phân/cache không có AST; bỏ 44 cache tự sinh khỏi inventory baseline. Scanner không phân giải DI, callback động, dynamic import, WebSocket, JS call graph, external subprocess hoặc side effects. Không dùng graph tĩnh như bằng chứng duy nhất rằng file không còn được dùng. File .env chỉ xuất metadata/hash; không sao chép giá trị bí mật. Workbook chứa hash file rút gọn, CSV chứa hash đầy đủ. Script tạo workbook ban đầu không nằm trong gói vì chạy lại sẽ reset trạng thái thủ công.

## Ticket tiếp theo: T02

- Phạm vi ban đầu: `robot_controller/test_a0_motion.py`, `registration_hover.py`, `motion_cycle.py` và các caller liên quan. Đọc `symbols.csv`, `imports.csv`, `calls.csv` để lập bản đồ symbol trước chỉnh code.
- Phân loại hàm: `vec`, `angle` là tiện ích hình học; `state`, `dashboard`, `receive`, `control`, `check_tcp` là chức năng thiết bị; `segment`, `execute`, `arrived` là kiểm tra/thực thi motion; `resolve_config`, `checked_bounds`, `registered` liên quan config/registration; `main` và flow A0 thuộc tools/commissioning. Đây là giả thuyết phân tách cần kiểm từng caller, không phải migration đã thực hiện.
- Giữ nguyên thông số vật lý, đơn vị, điều kiện kiểm tra, lỗi, cơ chế dừng và hành vi lệnh. Không gỡ guard, không đưa preview vào route authority, không di chuyển robot thật.
- Xong khi: có symbol map cũ→mới; caller runtime chuyển khỏi test module; các kiểm thử liên quan đạt hoặc có lỗi được ghi nhận; không tăng đường điều khiển thiết bị; review xác nhận tương đương hành vi. Tách thành sub-ticket nếu phạm vi quá lớn.

## Baseline kiểm thử

Các lệnh đã chạy trong bản giải nén, chỉ nhóm unittest mock/offline trọng tâm:

```sh
python -m unittest discover -s tests -p 'test_hardware_cycle.py' -q
python -m unittest discover -s tests -p 'test_game_cycle.py' -q
python -m unittest discover -s tests -p 'test_cycle_preflight.py' -q
```

Kết quả 9/9, 8/8, 6/6. Không phải toàn bộ test suite, không có robot/camera/gripper thực, không chứng nhận quỹ đạo. Chưa có `commissioned_authority.py`; không bỏ chặn để thử chạy. Nghiệm thu T12/G08 yêu cầu bằng chứng độc lập và người có thẩm quyền tại thiết bị.

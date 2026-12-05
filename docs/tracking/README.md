# Hướng dẫn tracking

Đọc PROJECT_STATE.md trước, ROADMAP.md (T01–T14), ARCHITECTURE.md (C01–C14), AGENTS.md. Markdown/CSV là nguồn tracking có thể diff bằng Git. Workbook V8_Project_Tracker_T02_accepted.xlsx giữ nguyên bản đã nghiệm thu; các file markdown được trích từ các sheet tương ứng. Cập nhật các bản cùng nhau; không duy trì hai trạng thái mâu thuẫn.

- `issues.md`, `decisions.md`, `acceptance.md`, `journal.md`: nội dung từ workbook. D10 có phụ lục đầy đủ.
- `history/T01/`, `history/T02/`: snapshot lịch sử, không phải trạng thái hiện tại; summary JSON và patch cũ có thể ghi Chờ review hoặc thuộc trước sửa setup. Không áp patch để xây lại T02. `inventory_*` là dữ liệu quét ZIP cũ, không phải tree Git mới.
- `T02_github_verification.csv`: đối chiếu Git blob SHA các file đã kiểm tra.
- `build_inventory.py`: quét ZIP có một thư mục gốc; chỉ AST/text, không import source. Để giữ file ID, copy file_ids.json từ snapshot gần nhất vào thư mục kết quả trước quét. Phân tích tĩnh chưa phân giải caller động, WebSocket, JS đầy đủ. Quét source sạch không chứa secret, cache, docs/tracking lịch sử nếu muốn so sánh số liệu runtime.

## Kiểm thử phát triển

Bộ test được lưu riêng trong `T02_Development_Assets.zip` tại Sources của Project KLTN_production, không nằm trong repository production. Xem development_assets.md để kiểm tra mốc và hash. Chỉ giải nén trên bản sao phát triển tạm thời từ GitHub và đọc README_DEVELOPMENT_ASSETS.md. Runner offline có trong ZIP riêng; không gọi từ setup/startup. Không chạy trên máy kết nối thiết bị thật.

Báo cáo/log kiểm thử lịch sử trong history/T02 chỉ để đối chiếu. 21 lỗi baseline vẫn tồn tại; lần tách ZIP này không chạy lại suite. Các snapshot có thể chứa tên file test vì là lịch sử phân tích, không phải mã test thực thi.

Khi tạo runtime, không đưa bộ test phát triển hoặc công cụ tracking vào bản phân phối. Giữ resources/simulation_examples (dữ liệu minh họa runtime, không phải authority), cấu hình/model/hiệu chuẩn hiện hành và các công cụ kỹ thuật UI. Không tự thay đổi số đo.

Quy trình bàn giao: ZIP cập nhật giải nén tại root, dùng lại update.bat và _update/ cho mọi phiên bản; xác minh blob nền, sao lưu ngoài root, không tự commit/push, không chạy thiết bị. Tài liệu và code cập nhật cùng nhau.

Workbook `V8_Project_Tracker_T02_accepted.xlsx` hiện là snapshot T02 accepted, STALE đối với T03. Markdown ghi nhận bước 1 hoạt động ổn theo E11, bước 2 candidate; chưa đồng bộ workbook.

T03.02: đọc SYSTEM_DESCRIPTION.md, PROJECT_STATE.md và history/T03_02/. _update/ là staging tạm, không thuộc GitHub Production; .gitignore bổ sung quy tắc. File đã track không tự biến mất khi thêm ignore, dọn riêng khi đồng bộ nếu cần. Giữ backup ngoài root. Bộ test riêng xem development_assets.md.

T03.03: T03.02 được báo vận hành bình thường; T03.03 candidate. Workbook T02 STALE. D10 phân loại nguồn guard; D11 giữ ZIP staging và update.bat duy nhất.

HF01: xem SYSTEM_DESCRIPTION.md mục 14, R16/E15/E16/D12. Bản ghi scope/hotfix chưa nghiệm thu; workbook T02 STALE. Giữ test riêng trong Project; _update/ staging tạm; không đưa vào runtime hay GitHub. Ưu tiên chu trình thật độc lập.

T03.04: dùng update.bat/_update duy nhất; HF01 preview đã được báo đạt, T03.04 chờ nghiệm thu. Workbook T02 STALE. Test Python và Node ở ZIP riêng, không chạy startup.

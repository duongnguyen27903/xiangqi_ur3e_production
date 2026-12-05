# AGENTS — Quy tắc phát triển Xiangqi UR3e

## Nguồn duy nhất

Repository: https://github.com/duongnguyen27903/xiangqi_ur3e_production. Trước mỗi nhiệm vụ đọc GitHub, xác định nhánh, HEAD, commit ổn định gần nhất và đọc AGENTS.md, ROADMAP.md, PROJECT_STATE.md, ARCHITECTURE.md, SYSTEM_DESCRIPTION.md, docs/tracking/decisions.md. Kiểm tra trạng thái Git sạch và commit thực tế; không mặc định HEAD là bản ổn định. Nếu không truy cập hoặc không xác định được mốc, báo rõ, không sửa dựa trên ZIP/lịch sử cũ.

## Cách triển khai

- Mỗi ticket Txx có phạm vi, điều kiện tiên quyết, trách nhiệm Cxx, file F-xxx, vấn đề Rxx, quyết định Dxx, luồng Lxx, tiêu chí Gxx, bằng chứng Exx. Ưu tiên gói cập nhật trực tiếp trên bản local đã dừng ứng dụng, kiểm tra commit hoặc blob nền, tự sao lưu và cho phép hoàn tác. Không bắt buộc tạo nhánh thủ công; nhánh riêng chỉ dùng khi cần hoặc khi người dùng yêu cầu. Dùng tên cố định update.bat và _update/; không tạo BAT theo ticket. Không force push, không ghi đè thay đổi người dùng. Nếu có xung đột, dừng để rà soát.
- Giữ hành vi đã nghiệm thu và thông số vật lý. Không thêm module/lớp chỉ để chuyển tiếp; giảm phụ thuộc sai; không xóa legacy khi chưa xác minh caller, cấu hình và data consumer. Giữ mapping ID khi di chuyển file.
- D09: setup chỉ cài môi trường, chuẩn bị model, tạo config thiếu. Startup chỉ khởi động và kiểm tra tài nguyên cần thiết. Không chạy test, đòi fixture hoặc import thử toàn bộ module. Bộ unit test, mock, fixture và runner được lưu riêng trong ZIP Development Assets của Project ChatGPT `KLTN_production`; không commit vào GitHub Production và không đưa vào runtime. Các công cụ khảo sát/hiệu chuẩn thực tế khác unit test.
- D10: xem docs/tracking/D10_motion_gate_policy.md; giữ điều kiện từ thiết bị/nhà sản xuất và các yêu cầu an toàn ứng dụng có căn cứ. Không vượt interlock, không coi READY là đủ cho tuyến an toàn; thiếu authority không phát lệnh. Không đổi tốc độ/TCP/Home/giới hạn hoặc thông số vật lý nếu chưa có căn cứ và nghiệm thu. Không tự chạy lại/về Home khi trạng thái gắp không xác định.
- Chỉ chạy kiểm thử offline (mock) trong môi trường không kết nối robot/camera/tay gắp thật; không chạy test_a0.bat hoặc CLI nghiệm thu phần cứng tự động. Xem docs/tracking/README.md và README_DEVELOPMENT_ASSETS.md trong ZIP riêng. Không thực thi thiết bị từ quá trình phát triển.
- Ghi kết quả test, lỗi có sẵn và lỗi mới; chưa test phải nói rõ. Kiểm chứng phụ thuộc bằng AST và rà soát runtime callbacks, WebSocket, JS. Cập nhật PROJECT_STATE.md, ROADMAP.md, các file tracking liên quan và CHANGELOG.md trong cùng thay đổi. Excel phải cùng trạng thái; nếu chưa cập nhật đánh dấu stale rõ ràng.
- Chỉ đánh dấu ổn định sau khi người dùng nghiệm thu thực tế. Phân biệt nghiệm thu phần mềm với nghiệm thu chuyển động thật; T12 còn chặn. Không tự commit/push nếu chưa được yêu cầu.
- Không đưa secret, token, .env thực hoặc thông tin kết nối nhạy cảm vào commit mới; không xóa hoặc thay đổi dữ liệu hiệu chuẩn người dùng đang dùng. Rà soát quyền truy cập repo và các file đã được track trước khi công khai.

## Tài nguyên kiểm thử riêng

- Trước kiểm thử, lấy ZIP Development Assets tương ứng với commit từ nguồn chung Project; đối chiếu manifest và mốc trong docs/tracking/development_assets.md. Nếu không truy xuất/giải nén được, báo rõ và yêu cầu đính kèm; không suy diễn kết quả test.
- Chỉ chép test vào bản sao phát triển tạm thời, không commit hoặc đưa vào bản phân phối. Không xóa các công cụ kỹ thuật đang được UI sử dụng chỉ vì tên có chữ test.
- Sau nhiệm vụ, xuất bộ test cập nhật tương ứng commit và báo cáo kết quả trong tracking; người dùng thay ZIP trong Project. Không tự nhận đã đồng bộ khi chưa thực hiện.

## Tài liệu sống bắt buộc

- Mỗi nhiệm vụ phải đọc và cập nhật `SYSTEM_DESCRIPTION.md` cùng thay đổi mã: hiện trạng kiến trúc, chức năng, module và caller, luồng dữ liệu/điều khiển, quyền tài nguyên, giao thức, cấu hình và điều kiện chặn, cách chạy, kiểm thử và giới hạn. Ghi commit nền và delta; phân biệt hiện trạng, candidate và kiến trúc đích. Nếu không đổi, ghi rõ phạm vi đã rà soát; không tự xác nhận khi chưa có bằng chứng. Đồng bộ với ARCHITECTURE, PROJECT_STATE, ROADMAP, CHANGELOG và tracking. Không theo dõi nền hoặc tự commit/push.

## Staging cập nhật (D11)
- `_update/` chỉ là staging tạm, không đưa lên GitHub Production hoặc inventory mã vận hành. Dùng duy nhất `update.bat`, không tạo BAT theo phiên bản. Nếu _update/ đã track từ bản cũ, ghi nhận và dọn có chủ đích khi đồng bộ; không tự xóa dữ liệu/code người dùng. Kiểm tra blob của mọi file đổi và caller liên quan trước khi cập nhật; nếu khác nền thì dừng, không reset hoặc ghi đè.

## D10 — làm rõ căn cứ điều kiện chặn (T03.03)
Theo yêu cầu người dùng 05/12/2026, không tự đặt điều kiện thủ tục hoặc trình bày điều kiện dự án như yêu cầu hãng. Phân loại từng guard: (1) yêu cầu thiết bị/nhà sản xuất, ghi model, firmware, tài liệu và mục; (2) yêu cầu đánh giá rủi ro ứng dụng do người tích hợp xác minh; (3) bất biến phần mềm (quyền sở hữu, tính nhất quán, không lệnh đồng thời), ghi caller và test; (4) thủ tục UI, bỏ/gộp khi chứng minh không ảnh hưởng 1–3. Chưa rõ căn cứ: đánh dấu chưa xác minh, không gỡ bảo vệ có thể ảnh hưởng chuyển động khi chưa có đánh giá. Không thêm điều kiện nghiệm thu vô căn cứ. Universal Robots yêu cầu trách nhiệm đánh giá rủi ro hệ tích hợp: https://www.universal-robots.com/manuals/EN/HTML/SW10_10/Content/prod-usr-man/complianceUR3e/H_g5_sections/safety_g5/integrat_valid.htm ; https://www.universal-robots.com/articles/ur/safety/safety-faq/ . Chưa xác minh phiên bản PolyScope/SUSGRIP tại lab. Không dùng tài liệu chung để suy diễn ngưỡng cụ thể.

## D12 — Định danh hiệu chuẩn và ưu tiên tích hợp
Theo yêu cầu người dùng 05/12/2026: kiến trúc hóa module theo trách nhiệm; ưu tiên cao nhất là chu trình gắp–đặt thật độc lập, chưa cần hoàn thiện toàn game/UI trước. Ghi mọi lỗi vào tracking; lỗi chặn đường tới chu trình thật ưu tiên P0 và có thể hotfix phần nhỏ của ticket sau, còn lại theo roadmap. Không bỏ qua xác minh thiết bị và ứng dụng.
- Một module độc lập `calibration_identity.py` quản lý mọi thuật toán định danh hiệu chuẩn đã rà soát. Dùng SHA-256 JSON chuẩn hóa, namespace/version theo phạm vi. Giữ thuật toán legacy tương thích cho dữ liệu cũ (compact digest; camera intrinsics dùng encoding cũ có khoảng trắng); UUID lock chỉ là phiên, không là hình học.
- Phân tách board_id (mapping, nguồn đo, 90 TCP, mặt tiếp xúc, datum), camera_id (phiên khóa và góc ảnh), camera_profile_id/camera_context_id (intrinsics, kích thước và nguồn ảnh), robot_id (endpoint cấu hình, không phải serial thật), tool_id (TCP cấu hình), grasp_id (board, robot, TCP, profile device, mẫu). Các ID chỉ biểu thị dữ liệu, không xác minh vật lý.
- Consumer phải chọn scope đúng; không tự hash lại ở UI/driver. Migrate theo từng consumer và schema; giữ ID kết hợp legacy đối với ảnh, snapshot, tuyến đã review, khảo sát, game và thực thi thật đến khi xác minh hợp đồng thay thế. Không dùng board_id để bỏ kiểm freshness hoặc biến preview thành authority. Hồ sơ cũ chỉ tái sử dụng cho preview với đầy đủ bằng chứng; không sửa file gốc hay tự cấp phép chạy thật.

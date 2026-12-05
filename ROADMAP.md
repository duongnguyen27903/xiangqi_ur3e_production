# ROADMAP — V8 Core Refactor

Mốc: T02 được nghiệm thu ngày 05/12/2026; T03.01 và T03.02 được người dùng báo hoạt động bình thường; T03.03 trên main, còn lỗi R16 chặn nghiệm thu; HF01 (phạm vi định danh T04) ưu tiên P0. Bảng lấy nguyên nội dung từ sheet `Nhiem_vu` của tracker T02 accepted. 2/14 nhiệm vụ đạt (14,3% số nhiệm vụ, không phải độ sẵn sàng robot). Khi cập nhật, ghi trạng thái tại PROJECT_STATE.md và bảng này, đồng bộ Excel.

| ID | Mốc | Ưu tiên | Trạng thái | Phụ thuộc | Component | Nhiệm vụ | Đầu ra | Tiêu chí đạt | Bằng chứng |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| T01 | M0 | P0 | Đạt | — | Tất cả | Chốt baseline và tracker | Inventory + SHA256 + test log | 188 file, AST không lỗi; 23 test mock đạt | E01; E02 |
| T02 | M1 | P0 | Đạt | T01 | C01; C07; C13 | Tách lõi khỏi test_a0_motion và RegistrationHover | 6 module lõi; driver injection; A0 CLI shim; patch; symbol map | Không import A0 từ runtime; không có regression mới; các chức năng đã thử hoạt động | E04–E09 |
| T03 | M1 | P0 | Đang làm (bước 3 review) | T02 | C02; C03 | Tách quản lý thiết bị và khóa | Resource ownership + gripper session | Không có 2 tác vụ ghi đồng thời; giữ fail-closed khi uncertain | E10–E14 (chưa đạt toàn T03) |
| T04 | M1 | P0 | Đang làm (HF01 định danh candidate) | T02 | C04; C14 | Chuẩn hóa cấu hình, Home và dữ liệu hiệu chuẩn | Schema, store, kiểm tra ID và migration | Không đổi số đo; dữ liệu sai ID bị từ chối; không cần board_test để lấy Home |  |
| T05 | M2 | P0 | Chưa làm | T04 | C05 | Tách mô hình hình học, pose và IK | Giao diện kinematics/geometry + test | Kết quả tính giữ tương đương baseline; đơn vị m/mm rõ ràng |  |
| T06 | M2 | P0 | Chưa làm | T02; T05 | C06; C07 | Hợp nhất hợp đồng quỹ đạo | RoutePlan, Leg, planner adapters | Preview và executor thống nhất kiểu dữ liệu; không tự cấp quyền |  |
| T07 | M2 | P0 | Chưa làm | T03; T04; T06 | C08 | Tách preflight/authority; xây hợp đồng fail-closed | SafetyService + authority interface, test âm | Thiếu provider hoặc bằng chứng thì không ghi lệnh; không dùng preview thay authority |  |
| T08 | M2 | P0 | Chưa làm | T03; T04 | C09 | Tách camera và snapshot khỏi khóa chuyển động | VisionService; khóa ngắn; freshness policy | Camera cập nhật độc lập; ảnh cũ/che khuất bị từ chối khi cần xác minh |  |
| T09 | M3 | P0 | Chưa làm | T03; T04; T06; T07; T08 | C10 | Lắp dịch vụ gắp–đặt độc lập | CLI/API nội bộ + PickPlaceService; mock integration | Không import test/UI/Node; kiểm tra trước chạy nội bộ; fault không tự retry/home |  |
| T10 | M4 | P1 | Chưa làm | T09 | C11 | Tích hợp game qua dịch vụ chung | Game adapter + revision/capture handling | Game và manual chung entrypoint; task idempotency; lỗi không commit nước đi |  |
| T11 | M4 | P1 | Chưa làm | T09 | C12 | Tách UI/entrypoint và script khởi động | Manual app riêng; full app; setup đã tách test tại T02 | Gắp–đặt khởi động không Node.js; UI phản ánh blocker thật | E08 (phần setup/startup đã xử lý) |
| T12 | M5 | P0 | Chặn | T07; T08; T09 | C08; C10 | Nghiệm thu thực tế bộ cấp tuyến và chu trình | Biên bản hình học, thiết bị, scene, grasp, stop và operator approval | Người có thẩm quyền xác nhận tại thiết bị; không có bằng chứng thì motion vẫn chặn |  |
| T13 | M5 | P1 | Chưa làm | T10; T11 | C13; C14 | Lưu trữ legacy và dọn bản phân phối | Danh sách migration, archive, manifest, regression | Không xóa khi còn caller; sạch phụ thuộc cũ và fixtures; rollback được |  |
| T14 | M5 | P1 | Chưa làm | T12; T13 | Tất cả | Đóng phiên bản V8 | Bản release + evidence + hướng dẫn | Mọi gate đạt; không còn blocker mở; có rollback |  |

## Ưu tiên thực hiện từ HF01
P0: một chu trình gắp–đặt thật độc lập, có kiểm chứng ứng dụng và thiết bị. HF01 xử lý R16 ở T04 một phần, không đóng T03/T04. Sau HF01 quay lại các phần T03/T04 bắt buộc cho C10, rồi T05/T06/T07/T08/T09 và nghiệm thu T12 phạm vi chu trình; không chờ hoàn thiện UI/game/legacy để nghiệm thu chu trình đầu tiên. T10/T11/T13/T14 tiếp tục theo phụ thuộc và phạm vi. R01 authority vẫn là blocker độc lập; không lấy preview thay thế.

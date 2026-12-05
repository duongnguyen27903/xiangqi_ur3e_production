# Nghiem_thu — T02 accepted

Trích từ tracker đã nghiệm thu 05/12/2026. Xem PROJECT_STATE.md để biết mốc hiện hành.

| ID | Tiêu chí | Ticket | Trạng thái | Bằng chứng yêu cầu |
| --- | --- | --- | --- | --- |
| G01 | Kiểm kê baseline | T01 | Đạt | E01: SHA256, AST, inventory |
| G02 | Tách dependency test khỏi runtime | T02; T04; T09 | Chưa kiểm | E04: 11→0 import A0; E08: bỏ test khỏi setup/startup; vẫn còn BoardTest, G02 chưa đạt toàn bộ |
| G03 | Cấu hình/hiệu chuẩn nhất quán | T04 | Chưa kiểm | Schema + test mismatch ID |
| G04 | Độc quyền ghi robot và gripper; camera độc lập | T03; T08 | Chưa kiểm | Concurrency tests; freshness tests |
| G05 | Không authority thì không motion | T07 | Chưa kiểm | E05: test_no_authority_no_writes vẫn đạt; T07 kiểm chứng lại |
| G06 | Gắp–đặt chạy độc lập bằng mock | T09 | Chưa kiểm | Không UI/game/test runtime; chu trình & fault paths |
| G07 | Game/manual gọi chung service | T10; T11 | Chưa kiểm | Integration tests |
| G08 | Nghiệm thu phần cứng và tuyến thật | T12 | Chặn | Cần thiết bị thật và xác nhận có thẩm quyền |
| G09 | Dọn legacy không mất chức năng | T13 | Chưa kiểm | Import/caller review, manifest & regression |
| G10 | Release V8 | T14 | Chưa kiểm | G01–G09 đạt; release log |

G04: E10 kiểm thử 13/13 trên mock riêng hai module. Chưa kiểm chứng toàn bộ caller, camera độc lập và tích hợp; G04 vẫn chưa đạt. T12 vẫn chặn.

G04 update (E11/E12): T03.01 được người dùng báo hoạt động ổn, không đồng nghĩa G04 toàn bộ đạt. T03.02 23/23 fake-driver test, bao gồm tranh chấp lock và đường lỗi; chưa kiểm thử integration/full suite/camera độc lập/cross-process. G04 vẫn chưa đạt toàn bộ, T12 chặn.

G04: E13 xác nhận vận hành T03.02; E14 kiểm thử logic quyền game/manual. Chưa đạt đầy đủ; camera độc lập T08, chưa full suite/cross-process. T12 chặn.

E14: 35/35 test T03 đạt trên candidate (23 cũ + 12 mới); baseline có 10 failure assertions gồm 4 test ARM và 6 subtest callback. Bridge full module khớp blob; app chỉ kiểm thử 6 function trích từ GitHub, không phải full app. Không kết nối thiết bị.

G03/HF01: E15 xác định nguyên nhân, E16 30/30 test cô lập. Kiểm thử thực tế cần read_grasp + lập tuyến xem trước; profile strict cũ vẫn bị chặn khi ID khác, chỉ dùng thật sau xác minh/tạo hồ sơ hiện hành. Chưa nghiệm thu G03 toàn bộ, T03/T04/T12 vẫn mở/chặn.

G03/HF01: E17 preview đạt, chưa nghiệm thu G03/T04. G04/T03.04: E18 kiểm quyền game/manual qua manager, cancel khi active, stale socket và match end ACK. Chưa full integration/cross-process/camera độc lập; T12 chặn.


T04.02–03 candidate trên `230e251`: xem `history/T04_02_03/README.md`. G03/R03/R07 chưa đóng toàn bộ; R01/T12 chặn. Excel STALE.

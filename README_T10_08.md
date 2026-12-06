# T10.08 · Thu hẹp quyền giữ thiết bị theo tác vụ

**Candidate trên GitHub main T10.07, HEAD `348dd6bb8562acfb5161bfb9ad406c1b9f557349`.** Mốc nghiệm thu toàn ticket: T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`.

Đây là bản thu hẹp quản lý quyền game, không phải bản hoàn thiện gắp đặt thật.

## Thay đổi

- `robot_controller/resource_manager.py`: `armed` chỉ là quyền giao thức game, không giữ thiết bị khi chưa có chu trình thực thi. `GameState.reserved` chỉ phản ánh `active`. Vẫn giữ work_lock, quyền tác vụ đang chạy, hủy lệnh, owner token nội bộ, acknowledgement, pending/uncertain của SUSGRIP. Không thay `blocks_arm()`.
- `robot_controller/supervised_game.py`: `reserved()` phản ánh tác vụ đã nhận (pending) hoặc đang thực thi (active), không phản ánh toàn bộ ván. Giữ nguyên xác minh mã tác vụ, revision, bàn cờ mới và ARM/DISARM/STOP.
- `app.py`: thông báo đúng phạm vi tác vụ; giữ guard pending/active cho chu trình gắp–đặt thủ công T10.07. Không thêm nút/checkbox/tab. Không đổi driver, đường chạy, thông số, hiệu chuẩn hay file dữ liệu.
- 9 tài liệu sống cập nhật, thêm `docs/tracking/history/T10_08/README.md`. Workbook tracking chưa cập nhật (STALE).

Trong thời gian chờ lượt, việc ARM không còn tự ngăn thao tác hợp lệ ngoài tác vụ. Nếu một tác vụ tới khi đang thao tác, nó vẫn chỉ ở trạng thái chờ; work_lock và kiểm tra dữ liệu bàn mới của bridge vẫn giữ. Không tự chạy tác vụ, không tự chạy lại sau lỗi.

## Cài đặt và hoàn tác

Dừng app và Game Server trước khi cập nhật, đảm bảo thiết bị đã dừng theo quy trình vận hành thực tế. Giải nén 3 file gói ZIP vào thư mục gốc dự án (đè staging `_update/apply.py` và `update.bat`, không đè mã người dùng khác). Yêu cầu Git HEAD đúng commit trên và các file được pin không bị sửa local. Dữ liệu hiệu chuẩn không nằm trong target chỉnh sửa.

```
update.bat --check
update.bat
```

Nếu preflight báo khác commit/blob, dừng; không reset, không ép ghi đè. Hoàn tác khi các file đích vẫn khớp bản đã áp dụng:

```
update.bat --rollback
```

Backup nằm trong `_update/backup_T10_08`. Gói từ chối ghi đè backup đã có. Không commit/push tự động. Không chạy test khi khởi động.

## Kiểm thử và giới hạn

24/24 kiểm thử offline tập trung đạt. Hai module resource_manager.py và supervised_game.py khớp blob GitHub mới, được thực thi với mock không có kết nối thiết bị. Callback manual dùng đoạn code GitHub và fixture anchor; app.py đầy đủ chỉ được compile lúc apply. 5 kiểm thử updater dùng file tạm. Không có bộ Development Assets đầy đủ đúng commit; supplement chỉ là phần bổ sung, không thay thế. Không kiểm thử Windows, UI trực tiếp, phần cứng hay toàn bộ runtime. Không xác minh trạng thái Git sạch trên máy người dùng; updater kiểm tra HEAD/blob và báo thay đổi tracked.

**Còn thiếu:** B02 (khóa arm độc lập do phiên SUSGRIP thật), quyền thực hiện tuyến vật lý T10.07 và game `run()` vẫn giữ nguyên. Bản này không xử lý lỗi `Chưa có hồ sơ tuyến vật lý ...`, không cấp phép cho tuyến chưa xác minh, không đánh dấu ổn định. R01/T12 vẫn mở.

# Bàn giao tracking GitHub — V8 T02 accepted

Gói bổ sung tài liệu vào repo hiện tại, không phải bản cài runtime. Mốc GitHub đã kiểm tra trước đó: `main`, `27206b46c60dab9e6e8c384290ec768c32951b1a`; 12 file trọng tâm tương ứng T02. Không ghi đè source, setup, config hay dữ liệu hiệu chuẩn. Không chứa bộ test phát triển; log, kết quả và danh mục lịch sử vẫn được giữ.

## Bước 1 — GitHub

Sao lưu cấu hình và dữ liệu hiệu chuẩn. Mở bản clone repo, kiểm tra `git status`, cập nhật `main` bằng `git pull --ff-only` và xem `git rev-parse HEAD`. Nếu commit đã đổi so với mốc trên, rà soát thay đổi trước khi chép; không ghi đè tài liệu có sẵn khi chưa so sánh. Tạo nhánh `docs/t02-tracking` nếu chưa có. Giải nén ZIP tracking này vào root cùng cấp app.py. Kiểm tra danh sách file, chỉ stage tài liệu:

```bash
git add AGENTS.md ROADMAP.md PROJECT_STATE.md ARCHITECTURE.md CHANGELOG.md GITHUB_HANDOFF.md docs/tracking
git diff --cached --stat
git commit -m "docs: establish T02 accepted tracking"
git push -u origin docs/t02-tracking
```

Review và merge vào main sau khi phù hợp. Không force push. Nếu dùng GitHub web, upload các file đã giải nén đúng thư mục, không chỉ upload ZIP. Không cần setup lại T02. Nếu đã đưa gói Handoff cũ lên, rà soát riêng các file test đã track và loại khỏi production sau khi chắc chắn không còn caller; gói này không tự xóa file đã có.

## Bước 2 — ChatGPT Project hiện tại

Mở KLTN_production → Sources (Nguồn) → thêm `T02_Development_Assets.zip` nếu được hỗ trợ. Không cần giải nén lên máy robot, không cần tạo Project/repo mới. Kiểm tra chat mới có thể đọc ZIP; nếu không, đính kèm trực tiếp khi làm nhiệm vụ. Xem docs/tracking/development_assets.md.

## Bước 3 — Tiếp tục công việc

Gửi trong chat cùng Project: “Đọc GitHub chính thức, AGENTS.md, PROJECT_STATE.md, ROADMAP.md và tracking. Xác minh commit nền T02 đã nghiệm thu, kiểm tra khả năng đọc Development Assets rồi tiếp tục T03.” Không tự dùng ZIP cũ làm nguồn mã.

## Lưu ý

Repo đã quan sát có .env, robot_controller/.env.robot và dữ liệu hiệu chuẩn được track. Rà soát thông tin nhạy cảm trước khi công khai; nếu có credential, thu hồi/đổi và xử lý lịch sử Git. Không tự xóa cấu hình hiện hành. Gói này không chứa các file .env thực.

Lần tách ZIP chỉ sửa tài liệu về nơi lưu test và manifest; không sửa code runtime, không chạy test mới, không xác nhận toàn bộ tree GitHub, chưa upload hoặc push. Workbook giữ nguyên bản T02 đã nghiệm thu; quy định lưu riêng được bổ sung bằng Markdown chính thức, không đổi trạng thái nhiệm vụ.

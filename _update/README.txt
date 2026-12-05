T03.01 - goi cap nhat local, candidate (chua nghiem thu)
1. Dong app/server, dam bao thiet bi o trang thai an toan theo quy trinh lab.
2. Giai nen vao root project (cung cap app.py). Chi co update.bat va _update/.
3. Chay update.bat, chon 1, doc CHECK OK, go UPDATE. Khong tu tao nhanh/commit/push.
4. Kiem thu offline tren ban sao cach ly thiet bi truoc khi chay app.
5. Neu can hoan tac: dong app/server, chay update.bat, chon 2.

Khong thay goi _update/ khi chua nghiem thu hoac hoan tac goi hien tai.
Sau nghiem thu, co the xoa _update/; update.bat dung lai cho ZIP sau.
Backup nam ngoai root: <ten project>__backup_T03_01. Giu den khi nghiem thu.
Khong tu xoa backup. Tu choi rollback neu file da sua sau update.
Chi commit source va tai lieu, khong commit update.bat/_update/ neu chi dung cuc bo.
Nen GitHub main f7d664c3e05416d3c671acf6eda7d930f81634d9.
Neu co Git, HEAD phai trung; neu khong, can du file code VA tracking nen khop blob.
Runtime T02 thieu tracking se bi tu choi; khong tu dung V7.
Khong sua config, calibration, .env, model, khong tu chay thiet bi.
G04 chua dat, T12 van chan. Chua test full suite, Windows hoac robot.

Updater Python: AST OK, synthetic apply/rollback and edited-file rejection OK. Windows BAT/full project not tested.

"""Local one-click candidate updater. Verifies affected baseline files; no commit/push or equipment operations."""
import argparse
import json
import os
import tempfile
from datetime import datetime, timezone
import ast
import hashlib
from pathlib import Path
import subprocess

BASE = '66b6a373dafc6247b1a390ce7bb6113866b199cc'
HERE = Path(__file__).resolve().parent
EXPECTED_BLOBS = {
    'AGENTS.md': 'a84712b3954d66cfc827fad6fbbc582e031112a9',
    'ROADMAP.md': '84c2a6db5990aad1359357547744c78326d89b70',
    'PROJECT_STATE.md': 'aeb41fefb9b0f7f080b1a7dc4383cc90fee21b58',
    'ARCHITECTURE.md': '33287b9f1a2da955caa0f6d38ecb0aa5e71a3c49',
    'SYSTEM_DESCRIPTION.md': 'f8060e7b3609e2ba69f91682900a8c35d306e812',
    'docs/tracking/decisions.md': '162b783696b30f122c17fc6dcba71a8bafd95aa0',
    'docs/tracking/development_assets.md': '698b1b4e6ae72354ac1b2de68900777f4d4da3b2',
    'docs/tracking/README.md': 'aece97bde16eb714ec4b1757701e9577fc3e6c6b',
    'docs/tracking/acceptance.md': 'e9b0d4c4b6350d7a66e31934a31b8251a454b50b',
    'docs/tracking/issues.md': '71c235625bff53bf0372a17d737e33fc56986239',
    'docs/tracking/journal.md': 'af6ae337de2920f389a7d12976e2dfaa92275d4d',
    'docs/tracking/D10_motion_gate_policy.md': 'a03848613a4539e3bcb70ba2c504729b42ead608',
    'CHANGELOG.md': 'b6a4e1ea8c8c5f22e075f54d33f1f608764d5e92',
    '.gitignore': '3903ef875c53302be9431412878f258a38f9b74a',
    'robot_controller/gripper_session.py': 'e1dfe611d1fb982f67cfc3b06baefe805bb4e737',
    'robot_controller/resource_manager.py': '1eb32c832fd231ce9170226e9ff2a7e7632771b9',
}
CHECK_ONLY_BLOBS = {
    'app.py': '31a84e5c57c742326841cdf7e02698c99d7e915a',
    'robot_controller/hardware_cycle.py': 'e33a2d22670b9323f09bd0b5e2d74bab3143cf83',
    'robot_controller/supervised_game.py': '5e72a56237d7280a9411500c8ecdec8191f5cdec',
    'robot_controller/pick_place.py': '80fe331a411e57cb80f9c77ea0992798e89bdb11',
    'robot_controller/precision_preview.py': 'c21a168bb7f863175692408d77e34585d8b33489',
    'robot_controller/reachability.py': 'c760ab819a7f50e8ecfdd125e7dc096bd16b0c93',
    'robot_controller/ur3e_driver.py': 'a8d432ca350230c95be678232e8049c3bb0ec3b0',
    'susgrip_control/controller.py': 'e217b8e6a8f08374978ca657f2402d1cd7e06f27',
    'susgrip_control/rtu.py': 'c60c0aaad45ea3e6a9fcf6aa1647441e08426e8c',
    'susgrip_control/__init__.py': 'b8d333773015fdf043b88cb6d404e4912d4e2ae4',
}

EDITS = {'PROJECT_STATE.md': [('Nhánh quan sát: `main`; commit mới nhất tìm thấy: `27206b46c60dab9e6e8c384290ec768c32951b1a` (`init t02`).', 'Nhánh quan sát: `main`; HEAD GitHub `66b6a373dafc6247b1a390ce7bb6113866b199cc` (`start t03`); commit T02 đã đối chiếu `27206b46c60dab9e6e8c384290ec768c32951b1a` (`init t02`).'), ('T03: Đang làm, bước 1 chờ kiểm thử tích hợp và nghiệm thu.', 'T03: Đang làm; bước 1 đã có trên main và người dùng báo các thành phần vẫn hoạt động ổn; bước 2 candidate chờ kiểm thử tích hợp/nghiệm thu.'), ('T03.01 dựa trên V7 cũ không dùng làm nền.', 'Bản thử T03 trên V7 cũ đã loại bỏ; T03.01 hiện hành trên main đúng nền T02.'), ('## T03 bước 1 — candidate', '## T03 bước 1 — lịch sử bàn giao và nghiệm thu chức năng')], 'ROADMAP.md': [('Mốc: T02 được nghiệm thu ngày 05/12/2026; T03 sẵn sàng.', 'Mốc: T02 được nghiệm thu ngày 05/12/2026; T03.01 được người dùng xác nhận hoạt động ổn, T03.02 đang review.'), ('Đang làm (bước 1)', 'Đang làm (bước 2 review)'), ('E10 (mock riêng; chưa đạt)', 'E10; E11 (bước 1); E12 (mock bước 2; chưa đạt toàn T03)')], 'SYSTEM_DESCRIPTION.md': [('- Nền quan sát: `main`, `f7d664c3e05416d3c671acf6eda7d930f81634d9` (05/12/2026). Commit T02 đã đối chiếu: `27206b46c60dab9e6e8c384290ec768c32951b1a`. HEAD thêm tài liệu và thay đổi hai báo cáo board_test, không đổi Python vận hành.', '- Nền quan sát: `main`, `66b6a373dafc6247b1a390ce7bb6113866b199cc` (start t03, 05/12/2026). GitHub đã có T03.01. Commit T02 đối chiếu: `27206b46c60dab9e6e8c384290ec768c32951b1a`. Bản sửa T03.02 dựa trên HEAD này, không dùng ZIP V7.'), ('- Mốc nghiệm thu: V8.1-T02-accepted. T03 bước 1 là candidate (bản đề xuất chưa nghiệm thu), chỉ có hiệu lực trên nhánh đã áp bản vá; xem mục 10. Không coi candidate là trạng thái main.', '- Mốc nghiệm thu: V8.1-T02-accepted; T03.01 đã được người dùng báo các thành phần vẫn hoạt động ổn (E11), chưa nghiệm thu toàn bộ T03. T03.02 là candidate chưa nghiệm thu; xem mục 12.'), ('## 10. Delta T03 bước 1 (chỉ candidate)', '## 10. Delta T03 bước 1 (đã có trên main)'), ('T03 đang làm; không coi main đã có thay đổi này nếu bản vá chưa được áp.', 'T03.01 đã có trên main tại 66b6a37; người dùng xác nhận các thành phần vẫn hoạt động ổn. T03 toàn bộ vẫn đang làm.')], 'ARCHITECTURE.md': [('| L06 | Startup | run_all/setup_once → kiểm fixtures → app và server | run_all.bat:11–12; setup_once.bat:12–13 | Fixtures là điều kiện khởi động | T11 |', '| L06 | Startup | setup_once cài môi trường/config; run_all kiểm tài nguyên → app và server | setup_once.bat; run_all.bat | Không đòi fixture hoặc chạy test từ T02; tách UI/entrypoint còn ở T11 | T02; T11 |'), ('## T03 bước 1 (candidate)', '## T03 bước 1 (đã có trên main; E11)')], 'docs/tracking/README.md': [('Markdown ghi nhận bước 1 candidate; chưa đồng bộ workbook.', 'Markdown ghi nhận bước 1 hoạt động ổn theo E11, bước 2 candidate; chưa đồng bộ workbook.')], 'docs/tracking/decisions.md': [('| D05 | Bước 1 candidate |', '| D05 | Bước 1 hoạt động ổn; bước 2 review |')]}

APPENDS = {'PROJECT_STATE.md': '## T03.02 — candidate\n\n- E11: người dùng báo “các thành phần vẫn hoạt động ổn” trên T03.01. Giữ mốc chức năng T02; chưa nghiệm thu toàn T03 hay motion thật.\n- Nền `66b6a373dafc6247b1a390ce7bb6113866b199cc`, main. Hai file vận hành sửa: `robot_controller/resource_manager.py`, `robot_controller/gripper_session.py`. Theo dõi command_pending; lỗi kết nối/ngắt/close hoặc phản hồi không hợp lệ giữ uncertain, không tự retry; không thay driver, cấu hình, dữ liệu đo hay caller.\n- E12: AST hai module đạt; 13/13 test bước 1 chạy lại trên nền, 23/23 trên candidate (fake driver, stub import SUSGRIP). ZIP dev trước đã đối chiếu SHA-256/manifest. Không clone được toàn tree qua terminal; chưa full suite, Windows, WebSocket/Gradio integration hoặc phần cứng. Xem history/T03_02/.\n- B02/B05 giữ nguyên guard. R04/R05 vẫn mở; G04 chưa đạt toàn bộ. T12 vẫn chặn. Trạng thái uncertain chỉ trong tiến trình, không xuyên restart; không khởi động lại nhằm bỏ chặn. Excel T02 STALE, chưa đồng bộ.\n- Gói này không tự tạo nhánh, commit/push; không đưa _update/ lên GitHub. Chỉ chốt candidate sau nghiệm thu.', 'SYSTEM_DESCRIPTION.md': '## 12. Delta T03.02 (candidate trên nền 66b6a37)\n\nC03: `GripperState` thêm `command_pending`, không thêm module. ResourceManager chỉ bắt đầu lệnh khi phiên hardware đã đăng ký và không uncertain; chỉ acknowledge khi có lệnh pending, và mark_uncertain kết thúc pending nhưng vẫn giữ chặn. `GripperSession` kết nối/đọc vẫn read-only; move giữ xác nhận/kiểm tra stationary/firmware/Normal/Ready, kiểm lại phản hồi và tạo report trước acknowledge. Nếu cleanup kết nối, disconnect hoặc close thất bại, hoặc không xác minh được phản hồi sau lệnh, giữ uncertain và không tự gửi lại lệnh. Close không xác minh phiên thật không cấp lại quyền arm trong cùng tiến trình. Ngắt có xác nhận theo workflow hiện hành mới trả quyền. Trạng thái là in-process (không xuyên restart), không phải safety-rated interlock hay kiểm chứng đang giữ quân. Khi không thể kiểm tra thiết bị, giữ chặn; không tự reset/khởi động lại để bỏ chặn.\n\nC02 driver SUSGRIP, C01 UR3eDriver, C07 executor, C08 authority và C09 camera không đổi. `app.py`, `HardwareCycle`, `SupervisedGameBridge` giữ caller/lock và các điều kiện manual/game hiện có; R04/R05/B02/B05 chưa đóng. PickPlace.preview, PrecisionPreview.plan và Reachability.run đều mở RTDEControl để truy vấn, vì vậy chưa coi preview là RTDEReceive thuần túy; không gỡ guard khi chưa có chứng minh thay thế. Camera vẫn chia sẻ work_lock. Không đổi giao thức, cấu hình vật lý, mapping, setup/startup hoặc UI.\n\nE11: người dùng báo T03.01 hoạt động ổn. E12: 13 test bước 1 chạy lại trên nền, 23/23 trên candidate bằng fake driver + stub import; chưa full suite/Windows/thiết bị, chưa đạt toàn bộ G04, T12 chặn. Báo cáo chi tiết `docs/tracking/history/T03_02/README.md`. Workbook T02 là snapshot STALE. Gói cập nhật dùng lại update.bat, _update/ tạm; GitHub chỉ nhận source/docs sau kiểm tra, không đưa _update/ hay bộ test riêng.', 'ARCHITECTURE.md': '## T03 bước 2 (candidate)\nC03 ResourceManager thêm trạng thái command_pending, chỉ acknowledge lệnh đang chờ, giữ uncertain khi lỗi hoặc unverified close. C02 GripperSession giữ driver hiện hành, kiểm phản hồi trước acknowledge và không tự retry khi lỗi. L01–L05 caller và khóa app/game/HardwareCycle không đổi; B02/B05 giữ nguyên, camera vẫn work_lock; không có ownership đa process hay safety-rated interlock. E11/E12 xem PROJECT_STATE và history/T03_02. T03 chưa đạt toàn bộ.', 'CHANGELOG.md': '## 2026-12-05 — T03.02 (review)\n- E11: T03.01 đã có trên GitHub main (66b6a37), người dùng báo các thành phần vẫn hoạt động ổn.\n- C02/C03: thêm command_pending, không xóa uncertain bằng acknowledge không hợp lệ; giữ chặn khi cleanup/close/disconnect lỗi hoặc phản hồi sau lệnh không hợp lệ. Chỉ sửa hai module vận hành, không thay guard, thuật toán, driver, số đo hay giao diện.\n- E12: 13/13 test nền, 23/23 mock candidate, AST đạt; chưa full suite, Windows hoặc phần cứng; chưa nghiệm thu, chưa commit/push. Tài liệu sống và tracking cập nhật cùng code; Excel STALE.', 'docs/tracking/issues.md': '## T03.02 (review)\n- R04/R05: vẫn mở; không gỡ blocks_arm/publishing/reserved; PickPlace.preview, PrecisionPreview.plan, Reachability.run đều dùng RTDEControl. Không suy diễn preview không motion thành an toàn khi mở control đồng thời.\n- R14 (P0, candidate): trạng thái phiên có thể bị giải phóng trong cùng tiến trình qua close không xác minh, lỗi cleanup hoặc phản hồi chưa đủ; T03.02 giữ uncertain và kiểm command_pending. E12 mock 23/23; chưa nghiệm thu thực tế. Không coi giữ cờ phần mềm là interlock hoặc trạng thái xuyên restart.', 'docs/tracking/acceptance.md': 'G04 update (E11/E12): T03.01 được người dùng báo hoạt động ổn, không đồng nghĩa G04 toàn bộ đạt. T03.02 23/23 fake-driver test, bao gồm tranh chấp lock và đường lỗi; chưa kiểm thử integration/full suite/camera độc lập/cross-process. G04 vẫn chưa đạt toàn bộ, T12 chặn.', 'docs/tracking/journal.md': '## E11 — T03.01 (2026-12-05)\nNgười dùng báo “các thành phần vẫn hoạt động ổn”; GitHub main `66b6a373dafc6247b1a390ce7bb6113866b199cc` có T03.01. Phạm vi là báo cáo chức năng, không suy diễn nghiệm thu robot mang quân.\n\n## E12 — T03.02 (2026-12-05)\nNền 66b6a37. AST 2 module; 13/13 test T03.01 trên nền, 23/23 test trên candidate bằng fake driver/stub import. Đối chiếu blob nguồn và manifest ZIP dev. Rà soát app/HardwareCycle/game/preview từ GitHub, không chạy integration. Terminal không clone được toàn tree; chưa full suite/Windows/thiết bị. Xem history/T03_02/.', 'docs/tracking/decisions.md': 'D05 bước 2: giữ trạng thái lỗi không xác định trong phiên hiện tại; chỉ acknowledge khi command_pending và phản hồi hợp lệ. Không tự retry, không thay interlock. D11 bổ sung: _update/ là staging tạm, không đưa lên GitHub; giữ update.bat duy nhất. Nếu _update/ đã được track, dọn có chủ đích khi đồng bộ, không tự xóa dữ liệu người dùng.', 'docs/tracking/D10_motion_gate_policy.md': '## Rà soát T03.02 (66b6a37)\nB02: `PickPlace.preview`, `PrecisionPreview.plan` và `Reachability.run` mở RTDEControl, không chỉ RTDEReceive. Chưa đủ căn cứ để gỡ điều kiện chặn phiên thật hoặc chuẩn hóa mọi trường hợp; giữ guard, tiếp tục T03/T06/T07. B05: quyền game/manual vẫn dùng reserved, publishing và work_lock; camera dùng cùng khóa. Không bỏ xác nhận. T03.02 chỉ xử lý lỗi phiên và acknowledgement, không mở rộng quyền chuyển động. E12 kiểm thử mock, không phải chứng nhận an toàn.', 'docs/tracking/README.md': 'T03.02: đọc SYSTEM_DESCRIPTION.md, PROJECT_STATE.md và history/T03_02/. _update/ là staging tạm, không thuộc GitHub Production; .gitignore bổ sung quy tắc. File đã track không tự biến mất khi thêm ignore, dọn riêng khi đồng bộ nếu cần. Giữ backup ngoài root. Bộ test riêng xem development_assets.md.', 'AGENTS.md': '## Staging cập nhật (D11)\n- `_update/` chỉ là staging tạm, không đưa lên GitHub Production hoặc inventory mã vận hành. Dùng duy nhất `update.bat`, không tạo BAT theo phiên bản. Nếu _update/ đã track từ bản cũ, ghi nhận và dọn có chủ đích khi đồng bộ; không tự xóa dữ liệu/code người dùng. Kiểm tra blob của mọi file đổi và caller liên quan trước khi cập nhật; nếu khác nền thì dừng, không reset hoặc ghi đè.', '.gitignore': '# Temporary local update staging (D11)\n_update/'}

def once(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError('Expected unique source anchor: ' + old[:100])
    return text.replace(old, new, 1)


def blob_sha(data):
    return hashlib.sha1(('blob %d\0' % len(data)).encode() + data).hexdigest()


def checked(root, path, expected):
    target = safe_path(root, path)
    if not target.is_file():
        raise RuntimeError('Missing baseline file: ' + path)
    raw = target.read_bytes()
    data = raw if blob_sha(raw) == expected else raw.replace(b'\r\n', b'\n')
    if blob_sha(data) != expected:
        raise RuntimeError('Local file differs from verified GitHub baseline: ' + path)
    return data


def plan(root):
    if (root / '.git').exists():
        def git(*args):
            return subprocess.check_output(['git', '-C', str(root), *args]).decode().strip()
        if Path(git('rev-parse', '--show-toplevel')).resolve() != root:
            raise RuntimeError('Not the repository root')
        print('Local HEAD: ' + git('rev-parse', 'HEAD'))
    print('Expected GitHub base: ' + BASE + '; verifying affected and integration blobs, not the whole tree.')
    for path, expected in CHECK_ONLY_BLOBS.items():
        checked(root, path, expected)
    planned = {}
    for path, expected in EXPECTED_BLOBS.items():
        original = checked(root, path, expected)
        if path.endswith('.py'):
            data = (HERE / 'overlay' / path).read_bytes()
            ast.parse(data.decode('utf-8'), filename=path)
        else:
            s = original.decode('utf-8')
            for old,new in EDITS.get(path, []):
                s = once(s,old,new)
            if path in APPENDS:
                s = s.rstrip() + '\n\n' + APPENDS[path].strip() + '\n'
            if path == 'docs/tracking/development_assets.md':
                digest = (HERE / 'development_assets_sha256.txt').read_text().strip()
                s = s.rstrip() + '\n\n## Candidate T03 bước 2\n- `T03_02_Development_Assets_review.zip`, SHA-256 `' + digest + '`; giữ bộ test T03.01, thêm 10 test. E12: 23/23 fake-driver tests; chưa full suite. Không đưa bộ này vào GitHub hoặc runtime.\n'
            data = s.encode('utf-8')
        planned[path] = data
    for rel, source in [('docs/tracking/history/T03_02/README.md','report.md'),('docs/tracking/history/T03_02/test_result.log','test_result.log')]:
        if safe_path(root,rel).exists():
            raise RuntimeError('New path already exists: ' + rel)
        planned[rel] = (HERE / source).read_bytes()
    return planned


def safe_path(root, rel):
    p = root / rel
    if not p.resolve().is_relative_to(root.resolve()):
        raise RuntimeError('Path escapes project: ' + rel)
    for q in [p, *p.parents]:
        if q == root:
            break
        if q.is_symlink() or (hasattr(q, 'is_junction') and q.is_junction()):
            raise RuntimeError('Linked path refused: ' + rel)
    return p


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.update-')
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def apply(root, planned, backup):
    backup.mkdir(parents=True, exist_ok=False)
    records = {}
    for rel, data in planned.items():
        target = safe_path(root, rel)
        old = target.read_bytes() if target.exists() else None
        if old is not None:
            if rel not in EXPECTED_BLOBS or (blob_sha(old) != EXPECTED_BLOBS[rel] and blob_sha(old.replace(b'\r\n',b'\n')) != EXPECTED_BLOBS[rel]):
                raise RuntimeError('File changed during preflight: ' + rel)
            atomic_write(backup/'original'/rel, old)
        elif rel in EXPECTED_BLOBS:
            raise RuntimeError('File disappeared during preflight: '+rel)
        records[rel] = {'old': None if old is None else sha(old), 'new': sha(data)}
    manifest = {'root':str(root), 'base':BASE, 'files':records}
    atomic_write(backup/'manifest.json', json.dumps(manifest, indent=2).encode())
    done=[]
    try:
        for rel, data in planned.items():
            target = safe_path(root,rel)
            current = sha(target.read_bytes()) if target.exists() else None
            if current != records[rel]['old']:
                raise RuntimeError('File changed before write: '+rel)
            atomic_write(target,data); done.append(rel)
    except Exception:
        for rel in reversed(done):
            target=safe_path(root,rel)
            if sha(target.read_bytes()) != records[rel]['new']:
                raise RuntimeError('Concurrent edit during recovery; preserve backup: '+str(backup))
            if records[rel]['old'] is None: target.unlink()
            else: atomic_write(target,(backup/'original'/rel).read_bytes())
        raise
    print('UPDATE OK. Backup: '+str(backup))


def rollback(root, backup):
    manifest=json.loads((backup/'manifest.json').read_text(encoding='utf-8'))
    if manifest['root'] != str(root) or manifest['base'] != BASE:
        raise RuntimeError('Backup does not match project/version')
    for rel, rec in manifest['files'].items():
        target=safe_path(root,rel)
        if not target.is_file() or sha(target.read_bytes()) != rec['new']:
            raise RuntimeError('File changed after update; rollback refused: '+rel)
        if rec['old'] is not None and sha((backup/'original'/rel).read_bytes()) != rec['old']:
            raise RuntimeError('Backup damaged: '+rel)
    for rel, rec in reversed(list(manifest['files'].items())):
        target=safe_path(root,rel)
        if rec['old'] is None: target.unlink()
        else: atomic_write(target,(backup/'original'/rel).read_bytes())
    print('ROLLBACK OK. Backup retained: '+str(backup))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--rollback',action='store_true')
    args=parser.parse_args()
    root=HERE.parent.resolve()
    backup=root.parent/(root.name+'__backup_T03_02')
    if args.rollback:
        rollback(root,backup); return
    if backup.exists():
        raise RuntimeError('Backup already exists. Keep it; review or move it before repeating update: '+str(backup))
    planned=plan(root)
    print('CHECK OK. Files to update:')
    for rel in planned: print('  '+rel)
    print('Stop app/server and ensure no device is executing. This updater does not control equipment.')
    if input('Type UPDATE to confirm closed application and apply: ').strip()!='UPDATE':
        print('Cancelled. No files changed.'); return
    apply(root,planned,backup)
    print('No Git commit/push or tests/device commands were executed.')

if __name__=='__main__':
    main()

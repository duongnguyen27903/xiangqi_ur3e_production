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

BASE = 'f7d664c3e05416d3c671acf6eda7d930f81634d9'
BRANCH = 'no automatic branch; local review'
HERE = Path(__file__).resolve().parent
EXPECTED_BLOBS = {'AGENTS.md': 'cdb7590806378fc11645dfebfa939f9e2cfbf64e', 'ROADMAP.md': 'e22338dbad1025d348fed7bef078bf8174689af3', 'PROJECT_STATE.md': 'a302f80a2364e7f5f7cc9d32121f65abc8a571a5', 'ARCHITECTURE.md': '576f4d49d4ed3301b507ee5e36491577715609aa', 'docs/tracking/decisions.md': '4ade7e4caccc1088b62d8f2a6d99bcdc71c86db2', 'docs/tracking/development_assets.md': '49d33038ded7c96ee204caf71495170875c5ab5d', 'docs/tracking/README.md': 'bb263014fa4096e8e58391e0c6674a9a7bccf379', 'docs/tracking/acceptance.md': 'b5a05b5a4da9301b1dd14818b308ee0d196345d4', 'docs/tracking/issues.md': 'b6d17a78054b2c457ac3238e7a8b268012e257f6', 'docs/tracking/journal.md': '6e58f579ee299bb5df4bf60d32e61d54c6da4212', 'CHANGELOG.md': '0c2a0a4a627d30a991c0fe5470ff528398425e3a', 'README.md': '5e4529e85287927173aa812b39d36dc54ddad16e', 'app.py': 'ce3d6b05c10759574865cb5a6f6a99e858eae750', 'robot_controller/gripper_session.py': 'e82d390fbf657c2c5d1fad42433c0b934dd273a4'}


def once(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError('Expected unique source anchor: ' + old[:100])
    return text.replace(old, new, 1)


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args])


def blob_sha(data):
    return hashlib.sha1(('blob %d\0' % len(data)).encode() + data).hexdigest()


def plan(root):
    if (root / '.git').exists():
        head = git(root, 'rev-parse', 'HEAD').decode().strip()
        if head != BASE:
            raise RuntimeError(f'Wrong HEAD: {head}; expected {BASE}. Do not reset.')
        if Path(git(root,'rev-parse','--show-toplevel').decode().strip()).resolve() != root:
            raise RuntimeError('Not the repository root')
    else:
        print('No Git metadata: verifying all touched existing files against GitHub blob hashes; not the whole tree.')
    planned = {}

    def tracked(path):
        actual = safe_path(root, path)
        if not actual.is_file():
            raise RuntimeError('Missing baseline file: ' + path)
        raw = actual.read_bytes()
        b = raw if blob_sha(raw) == EXPECTED_BLOBS[path] else raw.replace(b'\r\n', b'\n')
        if blob_sha(b) != EXPECTED_BLOBS[path]:
            raise RuntimeError('Local file differs from verified GitHub baseline: ' + path)
        return b.decode('utf-8')

    def save(path, text):
        planned[path] = text.encode('utf-8')

    def append(path, text):
        save(path, tracked(path).rstrip() + '\n\n' + text.strip() + '\n')

    def add(path, content):
        if safe_path(root, path).exists():
            raise RuntimeError('New path already exists: ' + path)
        planned[path] = content

    app = tracked('app.py')
    app = once(app, 'from robot_controller.gripper_session import GripperSession',
               'from robot_controller.resource_manager import ResourceManager\nfrom robot_controller.gripper_session import GripperSession')
    app = once(app, 'work_lock = threading.RLock()', 'device_resources = ResourceManager()\nwork_lock = device_resources.work_lock')
    app = once(app, 'gripper=GripperSession(check_arm_stationary)', 'gripper=GripperSession(check_arm_stationary, resources=device_resources)')
    save('app.py', app)
    path = 'robot_controller/gripper_session.py'
    tracked(path)
    planned[path] = (HERE / 'overlay' / path).read_bytes()
    path = 'robot_controller/resource_manager.py'
    add(path, (HERE / 'overlay' / path).read_bytes())

    state = tracked('PROJECT_STATE.md')
    state = once(state, 'T03: Sẵn sàng, chưa triển khai.', 'T03: Đang làm, bước 1 chờ kiểm thử tích hợp và nghiệm thu.')
    state = once(state, 'Chưa sửa code T03.', 'Đã có candidate bước 1: C03 tập trung khóa và trạng thái phiên; B02/B05 vẫn giữ nguyên.')
    save('PROJECT_STATE.md', state.rstrip() + '\n\n## T03 bước 1 — candidate\n\n- Nền phát triển: `' + BASE + '` (main, add guide). Mốc T02 accepted không đổi.\n- Cập nhật local trực tiếp, không tự tạo nhánh, commit/push. Sao lưu file bị thay đổi ngoài thư mục project.\n- `app.py`, `robot_controller/gripper_session.py`, `robot_controller/resource_manager.py`: cùng RLock, một chủ phiên, trạng thái config/uncertain tập trung. Giữ blocks_arm, xác nhận, stationary và authority.\n- E10: 13/13 test mới dùng fake driver, chỉ chạy trên hai module candidate với stub import SUSGRIP; chưa full suite, Windows hay phần cứng. T03 chưa đạt; T12 vẫn chặn.\n- R04/R05 còn mở. Camera vẫn dùng work_lock; chưa gỡ chặn preview hoặc tách game.\n- Workbook T02 accepted là snapshot cũ (STALE đối với tiến độ T03); chưa đồng bộ Excel.\n')
    roadmap = tracked('ROADMAP.md')
    roadmap = once(roadmap, '| T03 | M1 | P0 | Sẵn sàng | T02 | C02; C03 | Tách quản lý thiết bị và khóa | Resource ownership + gripper session | Không có 2 tác vụ ghi đồng thời; giữ fail-closed khi uncertain |  |',
                   '| T03 | M1 | P0 | Đang làm (bước 1) | T02 | C02; C03 | Tách quản lý thiết bị và khóa | Resource ownership + gripper session | Không có 2 tác vụ ghi đồng thời; giữ fail-closed khi uncertain | E10 (mock riêng; chưa đạt) |')
    save('ROADMAP.md', roadmap)
    append('ARCHITECTURE.md', '''## T03 bước 1 (candidate)
C03 hiện thực tại `robot_controller/resource_manager.py`; `app.py` tạo một instance và truyền vào GripperSession. `work_lock` và `gripper.lock` trỏ cùng RLock. C02 vẫn dùng `susgrip_control` hiện tại, không thay đổi driver/register. Camera, game và HardwareCycle giữ caller cũ; khóa lồng nhau cùng thread được giữ. Đây không phải ownership giữa nhiều process hoặc route authority. C04–C14 chưa chuyển thư mục.''')
    append('CHANGELOG.md', '''## 2026-12-05 — T03 bước 1 (review)
- C03: thống nhất RLock app/gripper và chủ phiên; đưa config/uncertain sang ResourceManager. Giữ điều kiện blocks_arm, xác nhận, stationary, authority và thông số vật lý.
- 13/13 test mới đạt trong môi trường mock cô lập; chưa full suite, chưa chạy Windows hoặc thiết bị thật. Chưa nghiệm thu, chưa commit/push. Workbook T02 chưa cập nhật.''')
    decisions = tracked('docs/tracking/decisions.md')
    decisions = once(decisions, '| D05 | Đề xuất |', '| D05 | Bước 1 candidate |')
    save('docs/tracking/decisions.md', decisions.rstrip() + '\n\nD11 (bắt buộc theo yêu cầu người dùng): bàn giao ZIP cập nhật local với tên cố định update.bat và _update/; không tạo BAT theo ticket; tự kiểm tra nền và sao lưu ngoài root, hoàn tác trước khi thay gói mới; không tự commit/push.\n\nD05 bước 1: chia sẻ một RLock; vẫn giữ camera trên work_lock. B02/B05 chưa gỡ, T08 tiếp tục. Không thay thế interlock.\n')
    append('docs/tracking/acceptance.md', 'G04: E10 kiểm thử 13/13 trên mock riêng hai module. Chưa kiểm chứng toàn bộ caller, camera độc lập và tích hợp; G04 vẫn chưa đạt. T12 vẫn chặn.')
    append('docs/tracking/issues.md', 'T03 bước 1: R04/R05 vẫn mở. Tập trung quyền sở hữu khóa; chưa tách camera hoặc thay chính sách chặn phiên tay gắp. Không thay số đo hoặc route authority.')
    append('docs/tracking/journal.md', '''## E10 — T03 bước 1 (2026-12-05)
Nền `f7d664c3e05416d3c671acf6eda7d930f81634d9`; 13/13 test mới đạt trên hai module với fake driver và stub import SUSGRIP. Kiểm tra AST hai module. Đối chiếu blob GitHub cho gripper_session; 3 anchor app.py duy nhất trên HEAD. Chưa chạy full suite hay app; không có thiết bị thật. Xem `history/T03_01/`.''')
    sha = (HERE / 'development_assets_sha256.txt').read_text().strip()
    append('docs/tracking/development_assets.md', '## Candidate T03 bước 1\n- `T03_01_Development_Assets_review.zip`, SHA-256 `' + sha + '`; bộ T02 được giữ, thêm 13 test. Chưa đồng bộ Project tự động; chỉ thay bộ lưu riêng sau review. Không đưa test vào production.')
    append('docs/tracking/README.md', 'Quy trình bàn giao: ZIP cập nhật giải nén tại root, dùng lại update.bat và _update/ cho mọi phiên bản; xác minh blob nền, sao lưu ngoài root, không tự commit/push, không chạy thiết bị. Tài liệu và code cập nhật cùng nhau.\n\nWorkbook `V8_Project_Tracker_T02_accepted.xlsx` hiện là snapshot T02 accepted, STALE đối với T03. Markdown ghi nhận bước 1 candidate; chưa đồng bộ workbook.')
    add('docs/tracking/history/T03_01/test_result.log', (HERE / 'T03_01_test_result.log').read_bytes())
    add('docs/tracking/history/T03_01/README.md', (HERE / 'T03_01_REPORT.md').read_bytes())

    agents = tracked('AGENTS.md')
    agents = once(agents, 'đọc AGENTS.md, ROADMAP.md, PROJECT_STATE.md, ARCHITECTURE.md, docs/tracking/decisions.md.', 'đọc AGENTS.md, ROADMAP.md, PROJECT_STATE.md, ARCHITECTURE.md, SYSTEM_DESCRIPTION.md, docs/tracking/decisions.md.')
    agents = once(agents, 'Tạo nhánh riêng từ nền đã xác minh; không force push, không ghi đè thay đổi người dùng.', 'Ưu tiên gói cập nhật trực tiếp trên bản local đã dừng ứng dụng, kiểm tra commit hoặc blob nền, tự sao lưu và cho phép hoàn tác. Không bắt buộc tạo nhánh thủ công; nhánh riêng chỉ dùng khi cần hoặc khi người dùng yêu cầu. Dùng tên cố định update.bat và _update/; không tạo BAT theo ticket. Không force push, không ghi đè thay đổi người dùng.')
    save('AGENTS.md', agents.rstrip() + '\n\n## Tài liệu sống bắt buộc\n\n- Mỗi nhiệm vụ phải đọc và cập nhật `SYSTEM_DESCRIPTION.md` cùng thay đổi mã: hiện trạng kiến trúc, chức năng, module và caller, luồng dữ liệu/điều khiển, quyền tài nguyên, giao thức, cấu hình và điều kiện chặn, cách chạy, kiểm thử và giới hạn. Ghi commit nền và delta; phân biệt hiện trạng, candidate và kiến trúc đích. Nếu không đổi, ghi rõ phạm vi đã rà soát; không tự xác nhận khi chưa có bằng chứng. Đồng bộ với ARCHITECTURE, PROJECT_STATE, ROADMAP, CHANGELOG và tracking. Không theo dõi nền hoặc tự commit/push.\n')
    add('SYSTEM_DESCRIPTION.md', (HERE / 'SYSTEM_DESCRIPTION.md').read_bytes())
    readme = tracked('README.md')
    save('README.md', '> **Mô tả hệ thống hiện hành:** xem [SYSTEM_DESCRIPTION.md](SYSTEM_DESCRIPTION.md), [PROJECT_STATE.md](PROJECT_STATE.md) và [ARCHITECTURE.md](ARCHITECTURE.md). Các phần V7 bên dưới là lịch sử; trạng thái V8 xem tracking.\n\n' + readme)

    for p,b in planned.items():
        if p.endswith('.py'):
            ast.parse(b.decode('utf-8'), filename=p)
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
    backup=root.parent/(root.name+'__backup_T03_01')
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

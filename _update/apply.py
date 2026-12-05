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

BASE = 'd80d341c792e64f118d9597febeae04964d43e16'
HERE = Path(__file__).resolve().parent
EXPECTED_BLOBS = {'app.py': '31a84e5c57c742326841cdf7e02698c99d7e915a',
 'robot_controller/supervised_game.py': '5e72a56237d7280a9411500c8ecdec8191f5cdec',
 'AGENTS.md': 'd0625df92771989db5cb61b7941883c4c55df6e3',
 'ROADMAP.md': 'f4c7627c444c9632995184b83480fa0cd1276cd0',
 'PROJECT_STATE.md': '7d28790d52775075dbf0e058bbae0bf5a22c9ef4',
 'ARCHITECTURE.md': '54e4530270c56f354740330b7a248559b3bd36b0',
 'docs/tracking/decisions.md': '86c16969106f064eaa9406e6a1f9bb96198b87be',
 'docs/tracking/D10_motion_gate_policy.md': '0e15c9e6b34476cf53857d2a2e34871260ac8743',
 'docs/tracking/development_assets.md': 'eae420592ee38cc1b0c56c381dd8c18d8d0524bc',
 'SYSTEM_DESCRIPTION.md': '3df48efb87ba80a8bd7e9235a0135110f3decffe',
 'docs/tracking/issues.md': '0744c1397fe02c7d165d54d3174d3fdc2a37489b',
 'docs/tracking/acceptance.md': '37d5d54b35f81545cf30e1c44a9ccd2fa25fddb3',
 'docs/tracking/journal.md': '6eacbd45cc7f65cd337dd505415c7ab86ba8ee6c',
 'CHANGELOG.md': 'ee913785b8be684de643637ff41fd946e526bc1c',
 'docs/tracking/README.md': 'd14a265b60eb5d29111f149a6583e537f5ba11c4'}

CHECK_ONLY_BLOBS = {'robot_controller/resource_manager.py': 'a2c1b3c7fdc59826576b9cd9dfd3aaabeaf3f3f3',
 'robot_controller/gripper_session.py': 'aa9111ef8a83e46a228c25ccca4d6cd35eaa0a5e',
 'robot_controller/hardware_cycle.py': 'e33a2d22670b9323f09bd0b5e2d74bab3143cf83',
 'robot_controller/pick_place.py': '80fe331a411e57cb80f9c77ea0992798e89bdb11',
 'robot_controller/adaptive_board_test.py': 'bacd39979a8c87f8d6d1a7f25b99b9ca4f4856e7',
 'robot_controller/adaptive_corner_test.py': '43064545b53ba3f5de513750b8a6373519cf16ea',
 'robot_controller/precision_preview.py': 'c21a168bb7f863175692408d77e34585d8b33489',
 'robot_controller/reachability.py': 'c760ab819a7f50e8ecfdd125e7dc096bd16b0c93',
 'robot_controller/ur3e_driver.py': 'a8d432ca350230c95be678232e8049c3bb0ec3b0',
 'server/game_manager.js': 'e70353cdb4a611a7d9c093b7bdfdb3cfacd6acab',
 'server/server.js': 'e1145cf52138370d9ebf64e4cb055604327f233f'}

EDITS = {'app.py': [("        result={'error':'Tắt gửi trạng thái vào game trước khi lập tuyến.'} if publishing else "
             'corner_test.plan(p,z,speed,joint_speed=joint_speed)',
             "        result={'error':'Tắt gửi trạng thái vào game và DISARM trước khi lập tuyến.'} if publishing or "
             'game_bridge.reserved() else corner_test.plan(p,z,speed,joint_speed=joint_speed)'),
            ("        if publishing: result={'error':'Tắt gửi trạng thái vào game trước khi lập tuyến.'}\n"
             '        else: result=board_test.plan(cell,z,speed,home=home,joint_speed=joint_speed)',
             "        if publishing or game_bridge.reserved(): result={'error':'Tắt gửi trạng thái vào game và DISARM "
             "trước khi lập tuyến.'}\n"
             '        else: result=board_test.plan(cell,z,speed,home=home,joint_speed=joint_speed)'),
            ("        if publishing: result={'error':'Tắt gửi trạng thái vào game trước khi lập tuyến.'}\n"
             '        else: result=board_test.plan(cell,z,speed,destination=dest,joint_speed=joint_speed)',
             "        if publishing or game_bridge.reserved(): result={'error':'Tắt gửi trạng thái vào game và DISARM "
             "trước khi lập tuyến.'}\n"
             '        else: result=board_test.plan(cell,z,speed,destination=dest,joint_speed=joint_speed)'),
            ('        if publishing: return "",{}, {\'error\':\'Tắt gửi trạng thái vào game trước khi khảo sát.\'},[]',
             '        if publishing or game_bridge.reserved(): return "",{}, {\'error\':\'Tắt gửi trạng thái vào game '
             "và DISARM trước khi khảo sát.'},[]"),
            ("            if publishing:raise ValueError('Tắt gửi game trước khi lập tuyến.')",
             "            if publishing or game_bridge.reserved():raise ValueError('Tắt gửi game và DISARM trước khi "
             "lập tuyến.')"),
            ('        if publishing:return "Tắt gửi game trước khi xem trước.",{}',
             '        if publishing or game_bridge.reserved():return "Tắt gửi game và DISARM trước khi xem '
             'trước.",{}')],
 'robot_controller/supervised_game.py': [('                # ARM is a game-session permission only, not opening '
                                          'RTDEControl.\n'
                                          '                with self.cycle.work_lock:\n'
                                          '                    reasons = self.blockers()\n'
                                          '                    with self.lock:\n'
                                          '                        if reasons or self.active or self.ws is not ws:\n'
                                          '                            '
                                          "self.send({'type':'ROBOT_ARM_FAILED','message':'; '.join(reasons) or "
                                          "'Bridge busy/disconnected'})\n"
                                          '                        else:\n'
                                          '                            self.cancel.clear(); self.armed = True\n'
                                          "                            self.send({'type':'ROBOT_ARMED','armed':True})",
                                          '                # ARM reserves a game session, not RTDEControl. Never queue '
                                          'ARM\n'
                                          '                # behind a long manual operation on the WebSocket receive '
                                          'thread.\n'
                                          '                if not self.cycle.work_lock.acquire(blocking=False):\n'
                                          '                    with self.lock:\n'
                                          '                        if self.ws is ws:\n'
                                          '                            '
                                          "self.send({'type':'ROBOT_ARM_FAILED','message':'Thiết bị đang bận; thử ARM "
                                          "lại khi tác vụ kết thúc.'})\n"
                                          '                    return\n'
                                          '                try:\n'
                                          '                    with self.lock:\n'
                                          '                        if self.ws is not ws:\n'
                                          '                            return\n'
                                          '                    reasons = self.blockers()\n'
                                          '                    with self.lock:\n'
                                          '                        if self.ws is not ws:\n'
                                          '                            return\n'
                                          '                        if reasons or self.active or self.pending is not '
                                          'None:\n'
                                          '                            '
                                          "self.send({'type':'ROBOT_ARM_FAILED','message':'; '.join(reasons) or "
                                          "'Bridge busy'})\n"
                                          '                        else:\n'
                                          '                            self.cancel.clear(); self.armed = True\n'
                                          "                            self.send({'type':'ROBOT_ARMED','armed':True})\n"
                                          '                finally:\n'
                                          '                    self.cycle.work_lock.release()')],
 'PROJECT_STATE.md': [('HEAD GitHub `66b6a373dafc6247b1a390ce7bb6113866b199cc` (`start t03`)',
                       'HEAD GitHub `d80d341c792e64f118d9597febeae04964d43e16` (`update: t03_2`)'),
                      ('bước 2 candidate chờ kiểm thử tích hợp/nghiệm thu',
                       'bước 2 đã có trên main, người dùng báo phần mềm vẫn chạy bình thường; bước 3 candidate'),
                      ('## T03.02 — candidate', '## T03.02 — lịch sử candidate, E13 đã báo chạy bình thường')],
 'ROADMAP.md': [('T03.01 được người dùng xác nhận hoạt động ổn, T03.02 đang review.',
                 'T03.01 và T03.02 được người dùng báo hoạt động bình thường; T03.03 đang review.'),
                ('Đang làm (bước 2 review)', 'Đang làm (bước 3 review)'),
                ('E10; E11 (bước 1); E12 (mock bước 2; chưa đạt toàn T03)', 'E10–E14 (chưa đạt toàn T03)')],
 'SYSTEM_DESCRIPTION.md': [('- Nền quan sát: `main`, `66b6a373dafc6247b1a390ce7bb6113866b199cc` (start t03, '
                            '05/12/2026). GitHub đã có T03.01. Commit T02 đối chiếu: '
                            '`27206b46c60dab9e6e8c384290ec768c32951b1a`. Bản sửa T03.02 dựa trên HEAD này, không dùng '
                            'ZIP V7.',
                            '- Nền quan sát: `main`, `d80d341c792e64f118d9597febeae04964d43e16` (update: t03_2, '
                            '05/12/2026). GitHub đã có T03.02; T03.03 dựa trên commit này, không dùng ZIP V7. Commit '
                            'T02 đối chiếu: `27206b46c60dab9e6e8c384290ec768c32951b1a`.'),
                           ('- Mốc nghiệm thu: V8.1-T02-accepted; T03.01 đã được người dùng báo các thành phần vẫn '
                            'hoạt động ổn (E11), chưa nghiệm thu toàn bộ T03. T03.02 là candidate chưa nghiệm thu; xem '
                            'mục 12.',
                            '- Mốc nghiệm thu: V8.1-T02-accepted; T03.01 và T03.02 được người dùng báo hoạt động bình '
                            'thường (E11/E13). T03.03 candidate; chưa nghiệm thu toàn T03; xem mục 13.'),
                           ('## 12. Delta T03.02 (candidate trên nền 66b6a37)',
                            '## 12. Delta T03.02 (đã có trên main, E13)')],
 'ARCHITECTURE.md': [('## T03 bước 2 (candidate)', '## T03 bước 2 (đã có trên main, E13)')],
 'docs/tracking/decisions.md': [('| D05 | Bước 1 hoạt động ổn; bước 2 review |',
                                 '| D05 | Bước 1–2 hoạt động bình thường; bước 3 review |')]}

APPENDS = {'AGENTS.md': '## D10 — làm rõ căn cứ điều kiện chặn (T03.03)\n'
              'Theo yêu cầu người dùng 05/12/2026, không tự đặt điều kiện thủ tục hoặc trình bày điều kiện dự án như '
              'yêu cầu hãng. Phân loại từng guard: (1) yêu cầu thiết bị/nhà sản xuất, ghi model, firmware, tài liệu và '
              'mục; (2) yêu cầu đánh giá rủi ro ứng dụng do người tích hợp xác minh; (3) bất biến phần mềm (quyền sở '
              'hữu, tính nhất quán, không lệnh đồng thời), ghi caller và test; (4) thủ tục UI, bỏ/gộp khi chứng minh '
              'không ảnh hưởng 1–3. Chưa rõ căn cứ: đánh dấu chưa xác minh, không gỡ bảo vệ có thể ảnh hưởng chuyển '
              'động khi chưa có đánh giá. Không thêm điều kiện nghiệm thu vô căn cứ. Universal Robots yêu cầu trách '
              'nhiệm đánh giá rủi ro hệ tích hợp: '
              'https://www.universal-robots.com/manuals/EN/HTML/SW10_10/Content/prod-usr-man/complianceUR3e/H_g5_sections/safety_g5/integrat_valid.htm '
              '; https://www.universal-robots.com/articles/ur/safety/safety-faq/ . Chưa xác minh phiên bản '
              'PolyScope/SUSGRIP tại lab. Không dùng tài liệu chung để suy diễn ngưỡng cụ thể.',
 'PROJECT_STATE.md': '## T03.03 — candidate\n'
                     '\n'
                     'E13: người dùng báo “phần mềm vẫn chạy bình thường” sau T03.02; mốc chức năng T03.02, GitHub '
                     'main `d80d341c792e64f118d9597febeae04964d43e16`. Không đồng nghĩa nghiệm thu toàn T03/T12.\n'
                     '\n'
                     'T03.03: sáu callback native preview/khảo sát trong app.py kiểm tra game reserved dưới work_lock; '
                     'SupervisedGameBridge từ chối ARM khi work_lock bận thay vì chờ trên luồng nhận WebSocket, kiểm '
                     'tra socket hiện hành trước/sau blockers. Không đổi driver, chuyển động, xác nhận vật lý, '
                     'authority, camera hay thông số. Không thêm checkbox. Khóa vẫn trong một process.\n'
                     '\n'
                     'E14: xem history/T03_03/README.md và test_result.log. Không clone được toàn tree; chưa full '
                     'suite, Windows hay thiết bị. G04/R04/R05/B02/B05 chưa đóng; workbook T02 STALE. Không tự '
                     'commit/push.\n'
                     '\n'
                     'E14: 35/35 test T03 đạt trên candidate (23 cũ + 12 mới); baseline có 10 failure assertions gồm 4 '
                     'test ARM và 6 subtest callback. Bridge full module khớp blob; app chỉ kiểm thử 6 function trích '
                     'từ GitHub, không phải full app. Không kết nối thiết bị.',
 'SYSTEM_DESCRIPTION.md': '## 13. Delta T03.03 (candidate trên nền d80d341c792e64f118d9597febeae04964d43e16)\n'
                          '\n'
                          'T03.02 đã có trên main; E13 người dùng báo phần mềm vẫn chạy bình thường. T03.03: sáu '
                          'callback native preview/khảo sát trong app.py kiểm tra game reserved dưới work_lock; '
                          'SupervisedGameBridge từ chối ARM khi work_lock bận thay vì chờ trên luồng nhận WebSocket, '
                          'kiểm tra socket hiện hành trước/sau blockers. Không đổi driver, chuyển động, xác nhận vật '
                          'lý, authority, camera hay thông số. Không thêm checkbox. Khóa vẫn trong một process. Các '
                          'thao tác dữ liệu thuần túy vẫn giữ luồng hiện có; không thay xác nhận vì chưa đủ căn cứ vật '
                          'lý. E14 xem history/T03_03/. Kiến trúc C01–C14, luồng camera, game, hiệu chuẩn và startup '
                          'không đổi ngoài hai file trên. T03 chưa hoàn tất; T12 chặn; Excel STALE.\n'
                          '\n'
                          'E14: 35/35 test T03 đạt trên candidate (23 cũ + 12 mới); baseline có 10 failure assertions '
                          'gồm 4 test ARM và 6 subtest callback. Bridge full module khớp blob; app chỉ kiểm thử 6 '
                          'function trích từ GitHub, không phải full app. Không kết nối thiết bị.',
 'ARCHITECTURE.md': '## T03.03 (candidate)\n'
                    'T03.03: sáu callback native preview/khảo sát trong app.py kiểm tra game reserved dưới work_lock; '
                    'SupervisedGameBridge từ chối ARM khi work_lock bận thay vì chờ trên luồng nhận WebSocket, kiểm '
                    'tra socket hiện hành trước/sau blockers. Không đổi driver, chuyển động, xác nhận vật lý, '
                    'authority, camera hay thông số. Không thêm checkbox. Khóa vẫn trong một process. C03/L02/L03/L05: '
                    'game reservation được kiểm trước native planning; thứ tự work_lock rồi bridge.lock; ARM không đợi '
                    'work_lock. C09 chưa tách khóa.',
 'docs/tracking/decisions.md': '## D10 — làm rõ căn cứ điều kiện chặn (T03.03)\n'
                               'Theo yêu cầu người dùng 05/12/2026, không tự đặt điều kiện thủ tục hoặc trình bày điều '
                               'kiện dự án như yêu cầu hãng. Phân loại từng guard: (1) yêu cầu thiết bị/nhà sản xuất, '
                               'ghi model, firmware, tài liệu và mục; (2) yêu cầu đánh giá rủi ro ứng dụng do người '
                               'tích hợp xác minh; (3) bất biến phần mềm (quyền sở hữu, tính nhất quán, không lệnh '
                               'đồng thời), ghi caller và test; (4) thủ tục UI, bỏ/gộp khi chứng minh không ảnh hưởng '
                               '1–3. Chưa rõ căn cứ: đánh dấu chưa xác minh, không gỡ bảo vệ có thể ảnh hưởng chuyển '
                               'động khi chưa có đánh giá. Không thêm điều kiện nghiệm thu vô căn cứ. Universal Robots '
                               'yêu cầu trách nhiệm đánh giá rủi ro hệ tích hợp: '
                               'https://www.universal-robots.com/manuals/EN/HTML/SW10_10/Content/prod-usr-man/complianceUR3e/H_g5_sections/safety_g5/integrat_valid.htm '
                               '; https://www.universal-robots.com/articles/ur/safety/safety-faq/ . Chưa xác minh '
                               'phiên bản PolyScope/SUSGRIP tại lab. Không dùng tài liệu chung để suy diễn ngưỡng cụ '
                               'thể.\n'
                               '\n'
                               'D05 bước 3: dùng quyền game hiện có cho mọi callback mở RTDEControl đã rà soát, không '
                               'tạo cờ mới. Không gỡ B02/B05.',
 'docs/tracking/D10_motion_gate_policy.md': '## D10 — làm rõ căn cứ điều kiện chặn (T03.03)\n'
                                            'Theo yêu cầu người dùng 05/12/2026, không tự đặt điều kiện thủ tục hoặc '
                                            'trình bày điều kiện dự án như yêu cầu hãng. Phân loại từng guard: (1) yêu '
                                            'cầu thiết bị/nhà sản xuất, ghi model, firmware, tài liệu và mục; (2) yêu '
                                            'cầu đánh giá rủi ro ứng dụng do người tích hợp xác minh; (3) bất biến '
                                            'phần mềm (quyền sở hữu, tính nhất quán, không lệnh đồng thời), ghi caller '
                                            'và test; (4) thủ tục UI, bỏ/gộp khi chứng minh không ảnh hưởng 1–3. Chưa '
                                            'rõ căn cứ: đánh dấu chưa xác minh, không gỡ bảo vệ có thể ảnh hưởng '
                                            'chuyển động khi chưa có đánh giá. Không thêm điều kiện nghiệm thu vô căn '
                                            'cứ. Universal Robots yêu cầu trách nhiệm đánh giá rủi ro hệ tích hợp: '
                                            'https://www.universal-robots.com/manuals/EN/HTML/SW10_10/Content/prod-usr-man/complianceUR3e/H_g5_sections/safety_g5/integrat_valid.htm '
                                            '; https://www.universal-robots.com/articles/ur/safety/safety-faq/ . Chưa '
                                            'xác minh phiên bản PolyScope/SUSGRIP tại lab. Không dùng tài liệu chung '
                                            'để suy diễn ngưỡng cụ thể.\n'
                                            '\n'
                                            'B05: native planning mở RTDEControl; kiểm game reservation là bất biến '
                                            'software, không phải yêu cầu firmware. Không loại bỏ xác nhận vật lý hoặc '
                                            'authority. B02 chưa giải quyết.',
 'docs/tracking/issues.md': '## T03.03\n'
                            'R15 (candidate): native preview/khảo sát thiếu kiểm reserved; ARM chờ work_lock trên '
                            'luồng nhận WebSocket. E14 kiểm thử nhánh logic; chưa tích hợp. R04/R05 còn mở.',
 'docs/tracking/acceptance.md': 'G04: E13 xác nhận vận hành T03.02; E14 kiểm thử logic quyền game/manual. Chưa đạt đầy '
                                'đủ; camera độc lập T08, chưa full suite/cross-process. T12 chặn.\n'
                                '\n'
                                'E14: 35/35 test T03 đạt trên candidate (23 cũ + 12 mới); baseline có 10 failure '
                                'assertions gồm 4 test ARM và 6 subtest callback. Bridge full module khớp blob; app '
                                'chỉ kiểm thử 6 function trích từ GitHub, không phải full app. Không kết nối thiết bị.',
 'docs/tracking/journal.md': '## E13 — T03.02\n'
                             'Người dùng báo phần mềm vẫn chạy bình thường; main '
                             'd80d341c792e64f118d9597febeae04964d43e16.\n'
                             '\n'
                             '## E14 — T03.03\n'
                             'Xem history/T03_03/README.md và test_result.log; kiểm thử cô lập, không có thiết bị.\n'
                             '\n'
                             'E14: 35/35 test T03 đạt trên candidate (23 cũ + 12 mới); baseline có 10 failure '
                             'assertions gồm 4 test ARM và 6 subtest callback. Bridge full module khớp blob; app chỉ '
                             'kiểm thử 6 function trích từ GitHub, không phải full app. Không kết nối thiết bị.',
 'CHANGELOG.md': '## 2026-12-05 — T03.03 review\n'
                 'T03.03: sáu callback native preview/khảo sát trong app.py kiểm tra game reserved dưới work_lock; '
                 'SupervisedGameBridge từ chối ARM khi work_lock bận thay vì chờ trên luồng nhận WebSocket, kiểm tra '
                 'socket hiện hành trước/sau blockers. Không đổi driver, chuyển động, xác nhận vật lý, authority, '
                 'camera hay thông số. Không thêm checkbox. Khóa vẫn trong một process. E13/E14 xem tracking. Chưa '
                 'nghiệm thu candidate, chưa full suite/Windows, Excel STALE.\n'
                 '\n'
                 'E14: 35/35 test T03 đạt trên candidate (23 cũ + 12 mới); baseline có 10 failure assertions gồm 4 '
                 'test ARM và 6 subtest callback. Bridge full module khớp blob; app chỉ kiểm thử 6 function trích từ '
                 'GitHub, không phải full app. Không kết nối thiết bị.',
 'docs/tracking/README.md': 'T03.03: T03.02 được báo vận hành bình thường; T03.03 candidate. Workbook T02 STALE. D10 '
                            'phân loại nguồn guard; D11 giữ ZIP staging và update.bat duy nhất.'}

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
        s = original.decode('utf-8')
        for old,new in EDITS.get(path, []):
            s = once(s,old,new)
        if path in APPENDS:
            s = s.rstrip() + '\n\n' + APPENDS[path].strip() + '\n'
        if path == 'docs/tracking/development_assets.md':
            digest = (HERE / 'development_assets_sha256.txt').read_text().strip()
            s = s.rstrip() + '\n\n## Candidate T03 bước 3\n- `T03_03_Development_Assets_review.zip`, SHA-256 `' + digest + '`; giữ bộ test T03.02, bổ sung kiểm thử quyền game/manual. E14 xem báo cáo; chưa full suite. Không đưa bộ này vào GitHub hoặc runtime.\n'
        data = s.encode('utf-8')
        if path.endswith('.py'):
            ast.parse(s, filename=path)
        planned[path] = data
    for rel, source in [('docs/tracking/history/T03_03/README.md','report.md'),('docs/tracking/history/T03_03/test_result.log','test_result.log')]:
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
    backup=root.parent/(root.name+'__backup_T03_03')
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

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

BASE = '58f9265e4b7cf7885e24a1f165d72edca5ccbd9b'
HERE = Path(__file__).resolve().parent
EXPECTED_BLOBS = {'app.py': '7bb67c337fa1e6b88c6f0bb2c0a5ac331cccfc91',
 'vision/base_registration.py': '8495efc8880a5f3e6cc5cb518bb61da7e21f99e5',
 'vision/fixed_camera.py': '3f114739f252183c17bad9b5ac176255b53a25f4',
 'robot_controller/hover_config.py': '1c7a549148e6f37e51752d0b566a95269e355f82',
 'robot_controller/adaptive_corner_test.py': '43064545b53ba3f5de513750b8a6373519cf16ea',
 'robot_controller/registration_hover.py': 'c48d1315d415e10421d7e4d80249e0c86d0cbc84',
 'robot_controller/pick_place.py': '80fe331a411e57cb80f9c77ea0992798e89bdb11',
 'robot_controller/cycle_preview.py': 'e0a974e3fce613a79ef4daa37a2c984bcca2cdc5',
 'robot_controller/cycle_preflight.py': 'e450a95db8ff1e52179fede58083880ec9374d2a',
 'AGENTS.md': 'eacf307df4c5f8bb3a5238fc6d4d907127943c31',
 'ROADMAP.md': '8160831ee557f1d8fbc9e7041338092f2718d396',
 'PROJECT_STATE.md': '2d2e637ffd5ffe5819c435a3c045f262c45a90ee',
 'ARCHITECTURE.md': '2b4e17e21eeb19aa0506b2f33eab38d6d79520bf',
 'SYSTEM_DESCRIPTION.md': '1bd8c344e877812925ccdd62713a736b8f202f02',
 'docs/tracking/decisions.md': '2f7a5a2ac4b58828ecd5353f19e66dd60507483b',
 'docs/tracking/D10_motion_gate_policy.md': '2abe04c957f2a23d68e28fb748f4b89c1fa28e66',
 'docs/tracking/development_assets.md': 'c86387cff43e5ceaa973fc06227974c11db6443d',
 'docs/tracking/issues.md': 'f46f4a2b3be39ba93ab10e90dd400ce4337fae05',
 'docs/tracking/acceptance.md': '0c8e214616f9fd1fbf66bff183c1f3caa4bb1db9',
 'docs/tracking/journal.md': 'b175100596434ac23c4a8ded4144dfd15695d8cd',
 'CHANGELOG.md': '027551aa05ae4661cfba2256eae8acf63d523dd6',
 'docs/tracking/README.md': '8caef089af1409b9d6951407f10ff1011d16d7db'}

CHECK_ONLY_BLOBS = {'robot_controller/hardware_cycle.py': 'e33a2d22670b9323f09bd0b5e2d74bab3143cf83',
 'robot_controller/supervised_game.py': '3bce663a663a86ad143cd25771cac26a7bf8d410',
 'robot_controller/live_grasp_evidence.py': '5428a8393daee8d43514f769658a1611a2783f91',
 'robot_controller/board_test.py': '003dded5552b61b8f1fac6b328baeae12704144b',
 'robot_controller/adaptive_board_test.py': 'bacd39979a8c87f8d6d1a7f25b99b9ca4f4856e7',
 'robot_controller/reachability.py': 'c760ab819a7f50e8ecfdd125e7dc096bd16b0c93',
 'robot_controller/offline_planner.py': '302831be310872e6521dfd201a2882db672cc151',
 'robot_controller/precision_model.py': '6b36136748d6f1912629e97bccc2b86de886e899',
 'robot_controller/precision_preview.py': 'c21a168bb7f863175692408d77e34585d8b33489',
 'robot_controller/motion_settings.py': '0a5a2b5aab0d2536494f8abfd1741a62cebb4565',
 'robot_controller/ur3e_driver.py': 'a8d432ca350230c95be678232e8049c3bb0ec3b0',
 'vision/contact_reference.py': '8e434488dc3b8e75d0ada90f23ce9b6051d42fb7',
 'vision/project_datum.py': '16fe8365780eb0741c0f2d79e228e16ca8853c24',
 'vision/pendant_preview.py': 'a3f36a82bdf18f64f2c9eb383872895a8d11afff'}

EDITS = {'robot_controller/pick_place.py': [('    def load(self):\n'
                                     '        _, key = self.context()\n'
                                     "        if not self.path.exists(): return {**key, 'samples':{}}\n"
                                     "        data = json.loads(self.path.read_text(encoding='utf-8'))\n"
                                     '        if any(data.get(k)!=v for k,v in key.items()):\n'
                                     "            raise ValueError('Hiệu chuẩn gắp cũ không khớp bàn/TCP/IP. Dạy lại "
                                     "cả hai pose.')\n"
                                     '        return data\n',
                                     '    def _stored_profile(self, key):\n'
                                     "        if not self.path.exists(): return {**key, 'samples':{}}\n"
                                     "        data = json.loads(self.path.read_text(encoding='utf-8'))\n"
                                     "        if not isinstance(data, dict) or 'preview_compatibility' in data:\n"
                                     "            raise ValueError('File taught.json không phải hồ sơ hiệu chuẩn gốc "
                                     "hợp lệ.')\n"
                                     '        return data\n'
                                     '\n'
                                     '    def load(self):\n'
                                     '        """Strict physical profile; never accepts a historical preview view."""\n'
                                     '        reg, key = self.context()\n'
                                     '        data = self._stored_profile(key)\n'
                                     '        mismatches = profile_mismatches(data, key)\n'
                                     '        if mismatches:\n'
                                     "            raise ValueError('Hiệu chuẩn gắp không khớp: ' + ', "
                                     "'.join(mismatches) +\n"
                                     "                             '. Cần xác minh và dạy lại cả hai pose để dùng "
                                     "thật.')\n"
                                     '        verify_profile_scopes(reg, key, data)\n'
                                     '        return data\n'
                                     '\n'
                                     '    def load_preview(self, *, context=None):\n'
                                     '        """Historical data view for preview only. No change to stored '
                                     'samples."""\n'
                                     '        reg, key = self.context() if context is None else context\n'
                                     '        data = self._stored_profile(key)\n'
                                     '        mismatches = profile_mismatches(data, key)\n'
                                     '        if not mismatches:\n'
                                     '            verify_profile_scopes(reg, key, data)\n'
                                     '            return data\n'
                                     "        if mismatches != ['registration_id']:\n"
                                     "            raise ValueError('Không khớp hồ sơ gắp: ' + ', '.join(mismatches) + "
                                     "'. Không dùng mẫu cũ.')\n"
                                     '        try:\n'
                                     "            binding = json.loads(self.reg.binding.read_text(encoding='utf-8'))\n"
                                     '            old = old_binding = None\n'
                                     "            if 'calibration_ids' not in data:\n"
                                     '                old_binding = '
                                     "json.loads(self.reg.binding.with_name(self.reg.binding.name+'.backup').read_text(encoding='utf-8'))\n"
                                     '                old = '
                                     "json.loads(self.reg.json_path.with_name(self.reg.json_path.name+'.backup').read_text(encoding='utf-8'))\n"
                                     '            return historical_preview(data, reg, key, binding, old, '
                                     'old_binding)\n'
                                     '        except (OSError, ValueError, KeyError, TypeError, AttributeError) as '
                                     'exc:\n'
                                     "            raise ValueError('Không đủ bằng chứng dùng mẫu cũ để xem trước: ' + "
                                     'str(exc) +\n'
                                     "                             '. Giữ dữ liệu gốc; cần xác minh hiệu chuẩn.') from "
                                     'exc\n'),
                                    ('reg,key=self.context(); data=self.load(); a,b=self.targets(reg,data,src,dst)',
                                     'reg,key=self.context(); data=self.load_preview(context=(reg,key)); '
                                     'a,b=self.targets(reg,data,src,dst)'),
                                    ("        with self.driver.receive(key['robot_ip']) as rr:\n"
                                     '            pos,q,_=motion.state(rr,True)',
                                     "        if 'preview_compatibility' in data:\n"
                                     "            log['preview_compatibility'] = data['preview_compatibility']\n"
                                     "        with self.driver.receive(key['robot_ip']) as rr:\n"
                                     '            pos,q,_=motion.state(rr,True)'),
                                    ('from robot_controller.cycle_preview import digest',
                                     'from calibration_identity import (digest, profile_mismatches, '
                                     'verify_profile_scopes,\n'
                                     '                                  historical_preview, profile_scopes)'),
                                    ('        data.update(motion_authorized=False,real_collision_validated=False)\n'
                                     '        atomic_json(self.path,data)',
                                     '        data.update(motion_authorized=False,real_collision_validated=False)\n'
                                     '        # BaseRegistration owns the scoped board identity. Legacy test/adapters\n'
                                     '        # without scoped metadata keep their old format; no ID is fabricated.\n'
                                     "        if 'calibration_ids' in reg:\n"
                                     "            data['calibration_ids'] = profile_scopes(reg['calibration_ids'], "
                                     'key, data)\n'
                                     '        atomic_json(self.path,data)')],
 'robot_controller/cycle_preview.py': [("    if plan.get('sequence')!=expected_sequence(taught['device']):raise "
                                        "ValueError('Unexpected cycle sequence')",
                                        "    if plan.get('preview_compatibility') != "
                                        "taught.get('preview_compatibility'):\n"
                                        "        raise ValueError('Historical profile evidence changed; generate fresh "
                                        "preview')\n"
                                        "    if plan.get('sequence')!=expected_sequence(taught['device']):raise "
                                        "ValueError('Unexpected cycle sequence')"),
                                       ('    rows=[]\n    for leg in route:',
                                        "    if taught.get('preview_compatibility') is not None:\n"
                                        "        blockers.append('Historical profile: preview/simulation only; "
                                        "revalidate and teach before physical use')\n"
                                        '    rows=[]\n'
                                        '    for leg in route:'),
                                       ('import hashlib\n', 'from calibration_identity import digest\n'),
                                       ('def digest(data):\n'
                                        '    return '
                                        "hashlib.sha256(json.dumps(data,sort_keys=True,allow_nan=False,separators=(',',':')).encode()).hexdigest()\n"
                                        '\n'
                                        '\n',
                                        '')],
 'robot_controller/cycle_preflight.py': [('    a = audit(plan, pick_place.load())',
                                          "    taught = pick_place.load_preview() if plan.get('preview_compatibility') "
                                          'is not None else pick_place.load()\n'
                                          '    a = audit(plan, taught)')],
 'app.py': [("    return '  \\n'.join(lines)+('\\n\\nĐã đủ hai mẫu; chỉ dùng để lập tuyến thử.' if len(samples)==2 "
             "else '')",
             "    note = '\\n\\n**Mẫu lịch sử: chỉ xem trước/mô phỏng; chưa hợp lệ để chạy thật.**' if "
             "data.get('preview_compatibility') else ''\n"
             "    return '  \\n'.join(lines)+('\\n\\nĐã đủ hai mẫu; chỉ dùng để lập tuyến thử.' if len(samples)==2 "
             "else '')+note"),
            ('        try: data=pick_place.load()', '        try: data=pick_place.load_preview()'),
            ("            d=pick_place.load().get('device',{})",
             "            d=pick_place.load_preview().get('device',{})"),
            ("            elif source=='current':taught=pick_place.load()",
             "            elif source=='current':taught=pick_place.load_preview() if plan.get('preview_compatibility') "
             'is not None else pick_place.load()'),
            ('        msg+=f"\\n\\n**Chưa đủ điều kiện chạy thật ({len(a[\'blockers\'])} mục).**"',
             "        if data.get('preview_compatibility'):\n"
             "            msg+='\\n\\n**Mẫu lịch sử đã đối chiếu 90 pose: chỉ xem trước/mô phỏng. Không có quyền "
             "chuyển động thật.**'\n"
             '        msg+=f"\\n\\n**Chưa đủ điều kiện chạy thật ({len(a[\'blockers\'])} mục).**"'),
            ('import hashlib\n', 'from calibration_identity import camera_profile_id\n'),
            ('profile_id = hashlib.sha256(json.dumps(intrinsics, sort_keys=True).encode()).hexdigest()',
             'profile_id = camera_profile_id(intrinsics)')],
 'vision/base_registration.py': [('import hashlib\n',
                                  'from calibration_identity import (digest as fingerprint, registration_id,\n'
                                  '                                  registration_scopes)\n'),
                                 ('def fingerprint(value):\n'
                                  "    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), "
                                  'allow_nan=False).encode()).hexdigest()\n'
                                  '\n'
                                  '\n',
                                  ''),
                                 ('registration_id=fingerprint({"binding":binding,"geometry_version":result["geometry_version"],"settings":self.board_settings()})',
                                  'registration_id=registration_id(binding, result["geometry_version"], '
                                  'self.board_settings())'),
                                 ("            row['motion_authorized']=False\n        return result\n\n    def cell",
                                  "            row['motion_authorized']=False\n"
                                  "        result['calibration_ids'] = registration_scopes(result, binding)\n"
                                  '        return result\n'
                                  '\n'
                                  '    def cell'),
                                 ("'registration_id':result['registration_id'], "
                                  "'live_camera_check':result['live_camera_check'],",
                                  "'registration_id':result['registration_id'], "
                                  "'calibration_ids':result['calibration_ids'], "
                                  "'live_camera_check':result['live_camera_check'],"),
                                 ('return '
                                  "{'from':rows[src],'to':rows[dst],'registration_id':result['registration_id'],",
                                  'return '
                                  "{'from':rows[src],'to':rows[dst],'registration_id':result['registration_id'],\n"
                                  "                'calibration_ids':result['calibration_ids'],"),
                                 ("return {'registration_id':result['registration_id'],'mapping_mode':mode,",
                                  "return {'registration_id':result['registration_id'],'mapping_mode':mode,\n"
                                  "                'calibration_ids':result['calibration_ids'],")],
 'vision/fixed_camera.py': [('import json, time, csv, uuid',
                             'import json, time, csv\nfrom calibration_identity import new_camera_lock_id'),
                            ('lock_id=uuid.uuid4().hex', 'lock_id=new_camera_lock_id()')],
 'robot_controller/hover_config.py': [('import hashlib\n', 'from calibration_identity import camera_profile_id\n'),
                                      ('profile = hashlib.sha256(json.dumps(intr,sort_keys=True).encode()).hexdigest()',
                                       'profile = camera_profile_id(intr)')],
 'robot_controller/adaptive_corner_test.py': [('from vision.base_registration import fingerprint',
                                               'from calibration_identity import digest as fingerprint')],
 'robot_controller/registration_hover.py': [('from vision.base_registration import fingerprint',
                                             'from calibration_identity import digest as fingerprint')],
 'PROJECT_STATE.md': [('HEAD GitHub `d80d341c792e64f118d9597febeae04964d43e16` (`update: t03_2`)',
                       'HEAD GitHub quan sát `58f9265e4b7cf7885e24a1f165d72edca5ccbd9b` (`update : t03_3`)'),
                      ('bước 3 candidate. T04–T11, T13–T14: chưa làm. T12: Chặn.',
                       'bước 3 có trên main, chưa nghiệm thu đầy đủ; HF01 candidate xử lý blocker R16. T04 bắt đầu '
                       'phạm vi định danh; T05–T11, T13–T14: chưa làm. T12: Chặn.')],
 'ROADMAP.md': [('T03.03 đang review.',
                 'T03.03 trên main, còn lỗi R16 chặn nghiệm thu; HF01 (phạm vi định danh T04) ưu tiên P0.'),
                ('| T04 | M1 | P0 | Chưa làm |', '| T04 | M1 | P0 | Đang làm (HF01 định danh candidate) |')],
 'SYSTEM_DESCRIPTION.md': [('- Nền quan sát: `main`, `d80d341c792e64f118d9597febeae04964d43e16` (update: t03_2, '
                            '05/12/2026). GitHub đã có T03.02; T03.03 dựa trên commit này, không dùng ZIP V7. Commit '
                            'T02 đối chiếu: `27206b46c60dab9e6e8c384290ec768c32951b1a`.',
                            '- Nền quan sát: `main`, `58f9265e4b7cf7885e24a1f165d72edca5ccbd9b` (update : t03_3, '
                            '05/12/2026). GitHub đã có T03.03; HF01 dựa trên commit này, không dùng ZIP V7. Commit T02 '
                            'đối chiếu: `27206b46c60dab9e6e8c384290ec768c32951b1a`.'),
                           ('T03.03 candidate; chưa nghiệm thu toàn T03; xem mục 13.',
                            'T03.03 có trên main, chưa nghiệm thu toàn T03; lỗi R16 chặn preview. HF01 candidate; xem '
                            'mục 14.')]}

APPENDS = {'AGENTS.md': '## D12 — Định danh hiệu chuẩn và ưu tiên tích hợp\n'
              'Theo yêu cầu người dùng 05/12/2026: kiến trúc hóa module theo trách nhiệm; ưu tiên cao nhất là chu '
              'trình gắp–đặt thật độc lập, chưa cần hoàn thiện toàn game/UI trước. Ghi mọi lỗi vào tracking; lỗi chặn '
              'đường tới chu trình thật ưu tiên P0 và có thể hotfix phần nhỏ của ticket sau, còn lại theo roadmap. '
              'Không bỏ qua xác minh thiết bị và ứng dụng.\n'
              '- Một module độc lập `calibration_identity.py` quản lý mọi thuật toán định danh hiệu chuẩn đã rà soát. '
              'Dùng SHA-256 JSON chuẩn hóa, namespace/version theo phạm vi. Giữ thuật toán legacy tương thích cho dữ '
              'liệu cũ (compact digest; camera intrinsics dùng encoding cũ có khoảng trắng); UUID lock chỉ là phiên, '
              'không là hình học.\n'
              '- Phân tách board_id (mapping, nguồn đo, 90 TCP, mặt tiếp xúc, datum), camera_id (phiên khóa và góc '
              'ảnh), camera_profile_id/camera_context_id (intrinsics, kích thước và nguồn ảnh), robot_id (endpoint cấu '
              'hình, không phải serial thật), tool_id (TCP cấu hình), grasp_id (board, robot, TCP, profile device, '
              'mẫu). Các ID chỉ biểu thị dữ liệu, không xác minh vật lý.\n'
              '- Consumer phải chọn scope đúng; không tự hash lại ở UI/driver. Migrate theo từng consumer và schema; '
              'giữ ID kết hợp legacy đối với ảnh, snapshot, tuyến đã review, khảo sát, game và thực thi thật đến khi '
              'xác minh hợp đồng thay thế. Không dùng board_id để bỏ kiểm freshness hoặc biến preview thành authority. '
              'Hồ sơ cũ chỉ tái sử dụng cho preview với đầy đủ bằng chứng; không sửa file gốc hay tự cấp phép chạy '
              'thật.',
 'PROJECT_STATE.md': '## HF01 — định danh hiệu chuẩn (T04 một phần, candidate)\n'
                     'Nền `58f9265e4b7cf7885e24a1f165d72edca5ccbd9b`. Mốc đã báo vận hành bình thường: T03.02 trên '
                     '`d80d341c792e64f118d9597febeae04964d43e16`; T03.03 chưa nghiệm thu đầy đủ vì R16.\n'
                     '\n'
                     'HF01/R16: thêm `calibration_identity.py` (stdlib thuần, không import UI/driver/planner). Tập '
                     'trung digest/fingerprint, camera profile và lock ID, registration ID legacy, scoped IDs và kiểm '
                     'tra hồ sơ. BaseRegistration vẫn tạo registration_id cũ, thêm calibration_ids vào bảng và trả cho '
                     'cell/move/piece_preview. App và hover_config dùng cùng camera_profile_id; FixedCamera dùng '
                     'new_camera_lock_id; AdaptiveCornerTest/RegistrationHover gọi digest từ module chung; '
                     'cycle_preview giữ alias digest tương thích. PickPlace.load vẫn strict đối với chu trình thật; '
                     'load_preview dùng định danh scoped hoặc backup binding + bảng 90 ô cùng nguồn, không ghi lại '
                     'taught.json. Mẫu dạy mới lưu calibration_ids. Preview, review và simulation cùng dùng view tạm, '
                     'có provenance và cảnh báo; audit ràng buộc digest/marker; dữ liệu tạm bị từ chối khi lưu ngược '
                     'vào taught.json. Không đổi logic lập tuyến/chuyển động, thông số, config, dữ liệu đo, quyền '
                     'game, guards hoặc authority. Các consumer survey, board/corner test, offline/native planner, '
                     'snapshot, hardware/game, live evidence giữ kiểm tra registration_id legacy; việc chuyển từng '
                     'consumer sang scope phù hợp tiếp tục ở T04/T06/T08/T09. Không coi hotfix đã chuyển toàn bộ hệ '
                     'thống.\n'
                     '\n'
                     'E15: GitHub tại 58f9265, taught.json có ID 71b8d5eb..., hai mẫu E4; bảng hiện tại 94b8b42a...; '
                     'bảng backup và binding backup có đúng ID gốc, 90/90 TCP và các trường vật lý (mapping, measured '
                     'poses, grid transform, settings, orientation, measured contact, project datum) trùng. Hai ID tái '
                     'tạo chính xác bằng công thức legacy từ binding cũ/mới. Khác lock_id và một góc ảnh. IP/TCP cấu '
                     'hình khớp trên GitHub. R16 có từ T02; không chứng minh bố trí vật lý hiện tại.\n'
                     'E16: 30/30 test cô lập (18 tương thích lịch sử, 12 scope) trên module mới thật và các hàm '
                     'PickPlace.load/load_preview, cycle_preview.audit, cycle_preflight.review trích từ GitHub. Dùng '
                     'fake/mock, không import app đầy đủ hoặc chạy planner/robot. 30 test đều đạt. Rà soát từ khóa '
                     'ID/hash trên 66 file Python/JavaScript, xác minh anchor trên 9 file Python và 3 tài liệu sửa nội '
                     'dung. Test updater trên thư mục giả lập: preflight/apply/rollback/từ chối file đổi đều đạt; BAT '
                     'khớp GitHub sau CRLF→LF, chưa chạy trên Windows. Chưa full suite, chưa kiểm chứng full app, '
                     'Windows hoặc phần cứng. Terminal GitHub DNS không truy cập clone; connector đọc được nguồn và '
                     'kiểm anchor/hash. Workbook T02 STALE. Không tự commit/push; T03.03/HF01 chờ nghiệm thu; T12 vẫn '
                     'chặn.\n'
                     '\n'
                     '## D12 — Định danh hiệu chuẩn và ưu tiên tích hợp\n'
                     'Theo yêu cầu người dùng 05/12/2026: kiến trúc hóa module theo trách nhiệm; ưu tiên cao nhất là '
                     'chu trình gắp–đặt thật độc lập, chưa cần hoàn thiện toàn game/UI trước. Ghi mọi lỗi vào '
                     'tracking; lỗi chặn đường tới chu trình thật ưu tiên P0 và có thể hotfix phần nhỏ của ticket sau, '
                     'còn lại theo roadmap. Không bỏ qua xác minh thiết bị và ứng dụng.\n'
                     '- Một module độc lập `calibration_identity.py` quản lý mọi thuật toán định danh hiệu chuẩn đã rà '
                     'soát. Dùng SHA-256 JSON chuẩn hóa, namespace/version theo phạm vi. Giữ thuật toán legacy tương '
                     'thích cho dữ liệu cũ (compact digest; camera intrinsics dùng encoding cũ có khoảng trắng); UUID '
                     'lock chỉ là phiên, không là hình học.\n'
                     '- Phân tách board_id (mapping, nguồn đo, 90 TCP, mặt tiếp xúc, datum), camera_id (phiên khóa và '
                     'góc ảnh), camera_profile_id/camera_context_id (intrinsics, kích thước và nguồn ảnh), robot_id '
                     '(endpoint cấu hình, không phải serial thật), tool_id (TCP cấu hình), grasp_id (board, robot, '
                     'TCP, profile device, mẫu). Các ID chỉ biểu thị dữ liệu, không xác minh vật lý.\n'
                     '- Consumer phải chọn scope đúng; không tự hash lại ở UI/driver. Migrate theo từng consumer và '
                     'schema; giữ ID kết hợp legacy đối với ảnh, snapshot, tuyến đã review, khảo sát, game và thực thi '
                     'thật đến khi xác minh hợp đồng thay thế. Không dùng board_id để bỏ kiểm freshness hoặc biến '
                     'preview thành authority. Hồ sơ cũ chỉ tái sử dụng cho preview với đầy đủ bằng chứng; không sửa '
                     'file gốc hay tự cấp phép chạy thật.',
 'ROADMAP.md': '## Ưu tiên thực hiện từ HF01\n'
               'P0: một chu trình gắp–đặt thật độc lập, có kiểm chứng ứng dụng và thiết bị. HF01 xử lý R16 ở T04 một '
               'phần, không đóng T03/T04. Sau HF01 quay lại các phần T03/T04 bắt buộc cho C10, rồi T05/T06/T07/T08/T09 '
               'và nghiệm thu T12 phạm vi chu trình; không chờ hoàn thiện UI/game/legacy để nghiệm thu chu trình đầu '
               'tiên. T10/T11/T13/T14 tiếp tục theo phụ thuộc và phạm vi. R01 authority vẫn là blocker độc lập; không '
               'lấy preview thay thế.',
 'ARCHITECTURE.md': '## HF01 — C04/C14: định danh độc lập\n'
                    'HF01/R16: thêm `calibration_identity.py` (stdlib thuần, không import UI/driver/planner). Tập '
                    'trung digest/fingerprint, camera profile và lock ID, registration ID legacy, scoped IDs và kiểm '
                    'tra hồ sơ. BaseRegistration vẫn tạo registration_id cũ, thêm calibration_ids vào bảng và trả cho '
                    'cell/move/piece_preview. App và hover_config dùng cùng camera_profile_id; FixedCamera dùng '
                    'new_camera_lock_id; AdaptiveCornerTest/RegistrationHover gọi digest từ module chung; '
                    'cycle_preview giữ alias digest tương thích. PickPlace.load vẫn strict đối với chu trình thật; '
                    'load_preview dùng định danh scoped hoặc backup binding + bảng 90 ô cùng nguồn, không ghi lại '
                    'taught.json. Mẫu dạy mới lưu calibration_ids. Preview, review và simulation cùng dùng view tạm, '
                    'có provenance và cảnh báo; audit ràng buộc digest/marker; dữ liệu tạm bị từ chối khi lưu ngược '
                    'vào taught.json. Không đổi logic lập tuyến/chuyển động, thông số, config, dữ liệu đo, quyền game, '
                    'guards hoặc authority. Các consumer survey, board/corner test, offline/native planner, snapshot, '
                    'hardware/game, live evidence giữ kiểm tra registration_id legacy; việc chuyển từng consumer sang '
                    'scope phù hợp tiếp tục ở T04/T06/T08/T09. Không coi hotfix đã chuyển toàn bộ hệ thống.\n'
                    '\n'
                    'Luồng: FixedCamera + BaseRegistration -> calibration_identity (pure data); PickPlace -> '
                    'calibration_identity; cycle_preview/preflight và UI nhận view chỉ đọc. Các caller còn lại tiếp '
                    'tục nhận registration_id từ BaseRegistration. Không tạo phụ thuộc ngược từ module định danh đến '
                    'ứng dụng. Định danh scoped không phải chứng minh vật lý.',
 'SYSTEM_DESCRIPTION.md': '## 14. Delta HF01 (candidate trên 58f9265)\n'
                          'HF01/R16: thêm `calibration_identity.py` (stdlib thuần, không import UI/driver/planner). '
                          'Tập trung digest/fingerprint, camera profile và lock ID, registration ID legacy, scoped IDs '
                          'và kiểm tra hồ sơ. BaseRegistration vẫn tạo registration_id cũ, thêm calibration_ids vào '
                          'bảng và trả cho cell/move/piece_preview. App và hover_config dùng cùng camera_profile_id; '
                          'FixedCamera dùng new_camera_lock_id; AdaptiveCornerTest/RegistrationHover gọi digest từ '
                          'module chung; cycle_preview giữ alias digest tương thích. PickPlace.load vẫn strict đối với '
                          'chu trình thật; load_preview dùng định danh scoped hoặc backup binding + bảng 90 ô cùng '
                          'nguồn, không ghi lại taught.json. Mẫu dạy mới lưu calibration_ids. Preview, review và '
                          'simulation cùng dùng view tạm, có provenance và cảnh báo; audit ràng buộc digest/marker; dữ '
                          'liệu tạm bị từ chối khi lưu ngược vào taught.json. Không đổi logic lập tuyến/chuyển động, '
                          'thông số, config, dữ liệu đo, quyền game, guards hoặc authority. Các consumer survey, '
                          'board/corner test, offline/native planner, snapshot, hardware/game, live evidence giữ kiểm '
                          'tra registration_id legacy; việc chuyển từng consumer sang scope phù hợp tiếp tục ở '
                          'T04/T06/T08/T09. Không coi hotfix đã chuyển toàn bộ hệ thống.\n'
                          '\n'
                          'E15: GitHub tại 58f9265, taught.json có ID 71b8d5eb..., hai mẫu E4; bảng hiện tại '
                          '94b8b42a...; bảng backup và binding backup có đúng ID gốc, 90/90 TCP và các trường vật lý '
                          '(mapping, measured poses, grid transform, settings, orientation, measured contact, project '
                          'datum) trùng. Hai ID tái tạo chính xác bằng công thức legacy từ binding cũ/mới. Khác '
                          'lock_id và một góc ảnh. IP/TCP cấu hình khớp trên GitHub. R16 có từ T02; không chứng minh '
                          'bố trí vật lý hiện tại.\n'
                          'E16: 30/30 test cô lập (18 tương thích lịch sử, 12 scope) trên module mới thật và các hàm '
                          'PickPlace.load/load_preview, cycle_preview.audit, cycle_preflight.review trích từ GitHub. '
                          'Dùng fake/mock, không import app đầy đủ hoặc chạy planner/robot. 30 test đều đạt. Rà soát '
                          'từ khóa ID/hash trên 66 file Python/JavaScript, xác minh anchor trên 9 file Python và 3 tài '
                          'liệu sửa nội dung. Test updater trên thư mục giả lập: preflight/apply/rollback/từ chối file '
                          'đổi đều đạt; BAT khớp GitHub sau CRLF→LF, chưa chạy trên Windows. Chưa full suite, chưa '
                          'kiểm chứng full app, Windows hoặc phần cứng. Terminal GitHub DNS không truy cập clone; '
                          'connector đọc được nguồn và kiểm anchor/hash. Workbook T02 STALE. Không tự commit/push; '
                          'T03.03/HF01 chờ nghiệm thu; T12 vẫn chặn.\n'
                          '\n'
                          '## D12 — Định danh hiệu chuẩn và ưu tiên tích hợp\n'
                          'Theo yêu cầu người dùng 05/12/2026: kiến trúc hóa module theo trách nhiệm; ưu tiên cao nhất '
                          'là chu trình gắp–đặt thật độc lập, chưa cần hoàn thiện toàn game/UI trước. Ghi mọi lỗi vào '
                          'tracking; lỗi chặn đường tới chu trình thật ưu tiên P0 và có thể hotfix phần nhỏ của ticket '
                          'sau, còn lại theo roadmap. Không bỏ qua xác minh thiết bị và ứng dụng.\n'
                          '- Một module độc lập `calibration_identity.py` quản lý mọi thuật toán định danh hiệu chuẩn '
                          'đã rà soát. Dùng SHA-256 JSON chuẩn hóa, namespace/version theo phạm vi. Giữ thuật toán '
                          'legacy tương thích cho dữ liệu cũ (compact digest; camera intrinsics dùng encoding cũ có '
                          'khoảng trắng); UUID lock chỉ là phiên, không là hình học.\n'
                          '- Phân tách board_id (mapping, nguồn đo, 90 TCP, mặt tiếp xúc, datum), camera_id (phiên '
                          'khóa và góc ảnh), camera_profile_id/camera_context_id (intrinsics, kích thước và nguồn '
                          'ảnh), robot_id (endpoint cấu hình, không phải serial thật), tool_id (TCP cấu hình), '
                          'grasp_id (board, robot, TCP, profile device, mẫu). Các ID chỉ biểu thị dữ liệu, không xác '
                          'minh vật lý.\n'
                          '- Consumer phải chọn scope đúng; không tự hash lại ở UI/driver. Migrate theo từng consumer '
                          'và schema; giữ ID kết hợp legacy đối với ảnh, snapshot, tuyến đã review, khảo sát, game và '
                          'thực thi thật đến khi xác minh hợp đồng thay thế. Không dùng board_id để bỏ kiểm freshness '
                          'hoặc biến preview thành authority. Hồ sơ cũ chỉ tái sử dụng cho preview với đầy đủ bằng '
                          'chứng; không sửa file gốc hay tự cấp phép chạy thật.',
 'docs/tracking/decisions.md': '## D12 — Định danh hiệu chuẩn và ưu tiên tích hợp\n'
                               'Theo yêu cầu người dùng 05/12/2026: kiến trúc hóa module theo trách nhiệm; ưu tiên cao '
                               'nhất là chu trình gắp–đặt thật độc lập, chưa cần hoàn thiện toàn game/UI trước. Ghi '
                               'mọi lỗi vào tracking; lỗi chặn đường tới chu trình thật ưu tiên P0 và có thể hotfix '
                               'phần nhỏ của ticket sau, còn lại theo roadmap. Không bỏ qua xác minh thiết bị và ứng '
                               'dụng.\n'
                               '- Một module độc lập `calibration_identity.py` quản lý mọi thuật toán định danh hiệu '
                               'chuẩn đã rà soát. Dùng SHA-256 JSON chuẩn hóa, namespace/version theo phạm vi. Giữ '
                               'thuật toán legacy tương thích cho dữ liệu cũ (compact digest; camera intrinsics dùng '
                               'encoding cũ có khoảng trắng); UUID lock chỉ là phiên, không là hình học.\n'
                               '- Phân tách board_id (mapping, nguồn đo, 90 TCP, mặt tiếp xúc, datum), camera_id '
                               '(phiên khóa và góc ảnh), camera_profile_id/camera_context_id (intrinsics, kích thước '
                               'và nguồn ảnh), robot_id (endpoint cấu hình, không phải serial thật), tool_id (TCP cấu '
                               'hình), grasp_id (board, robot, TCP, profile device, mẫu). Các ID chỉ biểu thị dữ liệu, '
                               'không xác minh vật lý.\n'
                               '- Consumer phải chọn scope đúng; không tự hash lại ở UI/driver. Migrate theo từng '
                               'consumer và schema; giữ ID kết hợp legacy đối với ảnh, snapshot, tuyến đã review, khảo '
                               'sát, game và thực thi thật đến khi xác minh hợp đồng thay thế. Không dùng board_id để '
                               'bỏ kiểm freshness hoặc biến preview thành authority. Hồ sơ cũ chỉ tái sử dụng cho '
                               'preview với đầy đủ bằng chứng; không sửa file gốc hay tự cấp phép chạy thật.',
 'docs/tracking/D10_motion_gate_policy.md': '## HF01 — R16\n'
                                            'Kiểm tra ID là bất biến dữ liệu phần mềm, không phải yêu cầu firmware. '
                                            'Tách scope và cho phép view lịch sử chỉ xem trước với bằng chứng đầy đủ. '
                                            'Giữ strict load cho HardwareCycle, SupervisedGameBridge, '
                                            'live_grasp_evidence và feedback thật. Không mở rộng motion authority hoặc '
                                            'gỡ B02/B05.',
 'docs/tracking/issues.md': '## HF01\n'
                            'R16 (P0, candidate): registration_id gộp camera lock và hình học; mẫu gắp cũ bị từ chối '
                            'dù 90 pose giống nhau. E15 có backup đúng ID gốc. HF01 tách ID và khôi phục preview có '
                            'bằng chứng; chưa nghiệm thu thực tế. R01/R04/R05/G03/G04/T12 chưa đóng. Lỗi chặn đường '
                            'tới chu trình thật ưu tiên P0, còn lại ghi tracking.',
 'docs/tracking/acceptance.md': 'G03/HF01: E15 xác định nguyên nhân, E16 30/30 test cô lập. Kiểm thử thực tế cần '
                                'read_grasp + lập tuyến xem trước; profile strict cũ vẫn bị chặn khi ID khác, chỉ dùng '
                                'thật sau xác minh/tạo hồ sơ hiện hành. Chưa nghiệm thu G03 toàn bộ, T03/T04/T12 vẫn '
                                'mở/chặn.',
 'docs/tracking/journal.md': '## E15/E16 — HF01\n'
                             'E15: GitHub tại 58f9265, taught.json có ID 71b8d5eb..., hai mẫu E4; bảng hiện tại '
                             '94b8b42a...; bảng backup và binding backup có đúng ID gốc, 90/90 TCP và các trường vật '
                             'lý (mapping, measured poses, grid transform, settings, orientation, measured contact, '
                             'project datum) trùng. Hai ID tái tạo chính xác bằng công thức legacy từ binding cũ/mới. '
                             'Khác lock_id và một góc ảnh. IP/TCP cấu hình khớp trên GitHub. R16 có từ T02; không '
                             'chứng minh bố trí vật lý hiện tại.\n'
                             'E16: 30/30 test cô lập (18 tương thích lịch sử, 12 scope) trên module mới thật và các '
                             'hàm PickPlace.load/load_preview, cycle_preview.audit, cycle_preflight.review trích từ '
                             'GitHub. Dùng fake/mock, không import app đầy đủ hoặc chạy planner/robot. 30 test đều '
                             'đạt. Rà soát từ khóa ID/hash trên 66 file Python/JavaScript, xác minh anchor trên 9 file '
                             'Python và 3 tài liệu sửa nội dung. Test updater trên thư mục giả lập: '
                             'preflight/apply/rollback/từ chối file đổi đều đạt; BAT khớp GitHub sau CRLF→LF, chưa '
                             'chạy trên Windows. Chưa full suite, chưa kiểm chứng full app, Windows hoặc phần cứng. '
                             'Terminal GitHub DNS không truy cập clone; connector đọc được nguồn và kiểm anchor/hash. '
                             'Workbook T02 STALE. Không tự commit/push; T03.03/HF01 chờ nghiệm thu; T12 vẫn chặn.\n'
                             'Xem history/HF01/README.md và test_result.log.',
 'CHANGELOG.md': '## 2026-12-05 — HF01 identity review\n'
                 'HF01/R16: thêm `calibration_identity.py` (stdlib thuần, không import UI/driver/planner). Tập trung '
                 'digest/fingerprint, camera profile và lock ID, registration ID legacy, scoped IDs và kiểm tra hồ sơ. '
                 'BaseRegistration vẫn tạo registration_id cũ, thêm calibration_ids vào bảng và trả cho '
                 'cell/move/piece_preview. App và hover_config dùng cùng camera_profile_id; FixedCamera dùng '
                 'new_camera_lock_id; AdaptiveCornerTest/RegistrationHover gọi digest từ module chung; cycle_preview '
                 'giữ alias digest tương thích. PickPlace.load vẫn strict đối với chu trình thật; load_preview dùng '
                 'định danh scoped hoặc backup binding + bảng 90 ô cùng nguồn, không ghi lại taught.json. Mẫu dạy mới '
                 'lưu calibration_ids. Preview, review và simulation cùng dùng view tạm, có provenance và cảnh báo; '
                 'audit ràng buộc digest/marker; dữ liệu tạm bị từ chối khi lưu ngược vào taught.json. Không đổi logic '
                 'lập tuyến/chuyển động, thông số, config, dữ liệu đo, quyền game, guards hoặc authority. Các consumer '
                 'survey, board/corner test, offline/native planner, snapshot, hardware/game, live evidence giữ kiểm '
                 'tra registration_id legacy; việc chuyển từng consumer sang scope phù hợp tiếp tục ở T04/T06/T08/T09. '
                 'Không coi hotfix đã chuyển toàn bộ hệ thống.\n'
                 'E15: GitHub tại 58f9265, taught.json có ID 71b8d5eb..., hai mẫu E4; bảng hiện tại 94b8b42a...; bảng '
                 'backup và binding backup có đúng ID gốc, 90/90 TCP và các trường vật lý (mapping, measured poses, '
                 'grid transform, settings, orientation, measured contact, project datum) trùng. Hai ID tái tạo chính '
                 'xác bằng công thức legacy từ binding cũ/mới. Khác lock_id và một góc ảnh. IP/TCP cấu hình khớp trên '
                 'GitHub. R16 có từ T02; không chứng minh bố trí vật lý hiện tại.\n'
                 'E16: 30/30 test cô lập (18 tương thích lịch sử, 12 scope) trên module mới thật và các hàm '
                 'PickPlace.load/load_preview, cycle_preview.audit, cycle_preflight.review trích từ GitHub. Dùng '
                 'fake/mock, không import app đầy đủ hoặc chạy planner/robot. 30 test đều đạt. Rà soát từ khóa ID/hash '
                 'trên 66 file Python/JavaScript, xác minh anchor trên 9 file Python và 3 tài liệu sửa nội dung. Test '
                 'updater trên thư mục giả lập: preflight/apply/rollback/từ chối file đổi đều đạt; BAT khớp GitHub sau '
                 'CRLF→LF, chưa chạy trên Windows. Chưa full suite, chưa kiểm chứng full app, Windows hoặc phần cứng. '
                 'Terminal GitHub DNS không truy cập clone; connector đọc được nguồn và kiểm anchor/hash. Workbook T02 '
                 'STALE. Không tự commit/push; T03.03/HF01 chờ nghiệm thu; T12 vẫn chặn.',
 'docs/tracking/README.md': 'HF01: xem SYSTEM_DESCRIPTION.md mục 14, R16/E15/E16/D12. Bản ghi scope/hotfix chưa nghiệm '
                            'thu; workbook T02 STALE. Giữ test riêng trong Project; _update/ staging tạm; không đưa '
                            'vào runtime hay GitHub. Ưu tiên chu trình thật độc lập.',
 'docs/tracking/development_assets.md': '## Candidate HF01\n'
                                        '- `HF01_Development_Assets_review.zip`, SHA-256 '
                                        '`ba750bc5499d6870c1f92e0412f794623e58059bd8a87c130d6badcff3a1a6fe`; giữ bộ '
                                        'T03.03 (manifest 49 file đối chiếu), thêm 30 test HF01. E16: harness cô lập; '
                                        'chưa full suite. Chỉ đưa ZIP vào Sources của Project, không GitHub/runtime.'}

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
        data = s.encode('utf-8')
        if path.endswith('.py'):
            ast.parse(s, filename=path)
        planned[path] = data
    for rel, source in [('calibration_identity.py','overlay/calibration_identity.py'),
                        ('docs/tracking/history/HF01/README.md','report.md'),
                        ('docs/tracking/history/HF01/test_result.log','test_result.log')]:
        if safe_path(root,rel).exists():
            raise RuntimeError('New path already exists: ' + rel)
        data = (HERE / source).read_bytes()
        if rel.endswith('.py'):
            ast.parse(data.decode('utf-8'), filename=rel)
        planned[rel] = data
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
    backup=root.parent/(root.name+'__backup_HF01')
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

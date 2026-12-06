"""Pinned first-stage calibration separation. No hardware or Git remote writes."""
import argparse
import ast
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile

BASE = '2b84f7696c1017499b7364d43d4b65236ba7927a'
BLOBS = {'app.py':'c3245337bc35a741d5b1e051de861a8f31986d7d',
         'vision/base_registration.py':'2d5d2a9183062eea8acbaa5602c93b37bbce5cc1'}
TOOL = 'tools/calibration/board_reference.py'

READ_METHOD = '''    def load(self):
        """Read the explicitly exported 90-cell reference; never rebuild or write it."""
        identity = self.identity()
        if not self.binding.is_file():
            raise ValueError('Thiếu binding hiệu chuẩn. Chạy công cụ hiệu chuẩn riêng.')
        binding = read_mapping(self.binding)
        if binding.get('image_lock') != identity or binding.get('dataset_sha256') != fingerprint(self.dataset()):
            raise ValueError('Khóa ảnh hoặc dữ liệu pose đã đổi: cần xác nhận lại gốc Base.')
        if not self.json_path.is_file():
            raise ValueError('Thiếu bảng chuẩn 90 ô. Chạy tools.calibration.board_reference --export --runtime-stopped khi dừng runtime.')
        result = read_mapping(self.json_path)
        settings = self.board_settings()
        if any(result.get(k) != v for k, v in settings.items()):
            raise ValueError('Cấu hình bàn đã đổi: cần xuất lại bảng chuẩn.')
        if (result.get('mode') != 'READ_ONLY_REFERENCE' or
                any(result.get(k) is not False for k in ('datum_verified', 'coordinate_validation_pass', 'motion_authorized'))):
            raise ValueError('Bảng chuẩn không đúng chế độ tham chiếu.')
        if result.get('project_datum') != project_datum():
            raise ValueError('Datum đã đổi: cần xuất lại bảng chuẩn.')
        scopes = registration_scopes(result, binding)
        if result.get('calibration_ids') != scopes:
            raise ValueError('Định danh bảng chuẩn không khớp.')
        h = np.asarray(result['pixel_to_grid_h'], dtype=float)
        if h.shape != (3, 3) or not np.isfinite(h).all() or not np.allclose(h, self.fixed.saved_lock(), rtol=0, atol=1e-9):
            raise ValueError('Ma trận ảnh không khớp khóa đã lưu.')
        for row in result['cells']:
            pose = np.asarray(row['reference_tcp_pose_m_rad'], dtype=float)
            xyz = np.asarray(row['reference_xyz_mm'], dtype=float)
            uv = np.asarray(row['pixel_uv'], dtype=float)
            project_xyz = np.asarray(row['project_reference_xyz_mm'], dtype=float)
            if (xyz.shape != (3,) or uv.shape != (2,) or project_xyz.shape != (3,) or
                    not np.isfinite(xyz).all() or not np.isfinite(uv).all() or not np.isfinite(project_xyz).all() or
                    not np.allclose(xyz, pose[:3]*1000, rtol=0, atol=1e-8) or
                    not np.allclose(project_xyz[:2], xyz[:2], rtol=0, atol=1e-8) or
                    row.get('motion_authorized') is not False):
                raise ValueError('Dòng tọa độ chuẩn không nhất quán: '+str(row.get('cell')))
        # Never trust the old export's transient camera visibility flag.
        result.pop('live_camera_warning', None)
        try:
            self.fixed.locked()
            result['live_camera_check'] = True
        except ValueError as exc:
            result.update(live_camera_check=False, live_camera_warning=str(exc))
        return result

'''

TOOL_SOURCE = '''"""Explicit export of the existing measured board reference, without app/game/robot startup.
Run from project root: python -m tools.calibration.board_reference --export --runtime-stopped
Stop runtime and all other calibration writers before running this tool.
"""
import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--export', action='store_true', required=True)
    parser.add_argument('--runtime-stopped', action='store_true', required=True,
                        help='Confirm runtime and other calibration writers are stopped.')
    args = parser.parse_args()
    from project_config import camera_config, camera_intrinsics
    from calibration_identity import camera_profile_id
    from vision.fixed_camera import FixedCamera
    from vision.base_registration import BaseRegistration
    from calibration_store import read_mapping
    root = Path(__file__).resolve().parents[2]
    cfg = camera_config(root)
    profile = camera_profile_id(camera_intrinsics(root, cfg))
    fixed = FixedCamera(root / 'calibration_v7/board_session.json', cfg['min_corner_score'],
                        cfg['max_corner_drift_px'], cfg['stable_frames'])
    registration = BaseRegistration(root, fixed, profile)
    # Existing measured binding only. No new lock, binding, pose or authority.
    candidate = registration._build_reference()
    if registration.json_path.exists():
        old = read_mapping(registration.json_path)
        if (old.get('registration_id') != candidate['registration_id'] or
                old.get('calibration_ids') != candidate['calibration_ids'] or
                old.get('cells') != candidate['cells']):
            raise ValueError('Bảng hiện tại khác dữ liệu tính lại; không ghi đè. Kiểm tra hiệu chuẩn gốc.')
    result, paths = registration.export()
    print('registration_id:', result['registration_id'])
    print('cells:', len(result['cells']))
    print('motion_authorized:', result['motion_authorized'])
    print(*paths, sep='\\n')


if __name__ == '__main__':
    main()
'''

NOTE = '''# Calibration split, stage 1 (candidate)
Base: main 2b84f7696c1017499b7364d43d4b65236ba7927a (T10.20 HF02).
Last accepted whole ticket: T02 27206b46c60dab9e6e8c384290ec768c32951b1a.
- Runtime BaseRegistration.load reads the existing exported board_reference_90.json, verifies binding, source identity, settings, scopes, saved image matrix and row consistency. Live camera status remains live, not read from the export.
- app startup no longer saves cleared camera data or archives registration on missing lock. In-memory mismatched camera lock is still rejected. Status callback reads rather than exports.
- Explicit standalone board export tool. No app/game/device initialization. Existing measured binding required. Tool refuses overwrite if prior table identity or rows differ.
- PARTIAL: original calibration UI, mutation methods, survey, teaching and historical reconstruction remain. The geometry builder stays in BaseRegistration for compatibility. No full separation claim. No calibration values, robot parameters, safety authority, game execution or tracked calibration files are changed by this patch.
- Verification: pinned source blobs and compile checked on local --check/--apply; isolated updater/reader tests only in delivery environment, not Windows/Gradio/hardware. No auto commit/push. T12 remains open; Excel STALE.
'''

def git(root,*args):
    return subprocess.check_output(['git','-C',str(root),*args],stderr=subprocess.STDOUT).decode().strip()

def blob(raw):
    return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()

def pinned(path,expected):
    raw=path.read_bytes(); normalized=raw.replace(b'\r\n',b'\n')
    if blob(raw)!=expected and blob(normalized)!=expected:
        raise RuntimeError(f'Blob mismatch: {path}; refuse to overwrite.')
    return normalized.decode('utf-8')

def once(s,old,new):
    if s.count(old)!=1: raise RuntimeError('Anchor not unique: '+old[:120])
    return s.replace(old,new,1)

def registration_edit(s):
    tree=ast.parse(s); cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='BaseRegistration')
    method=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='load')
    original=''.join(s.splitlines(keepends=True)[method.lineno-1:method.end_lineno])
    if 'attach_pixels(self.flat_table' not in original: raise RuntimeError('Unexpected build method')
    rebuilt=once(original,'def load(self):','def _build_reference(self):')
    s=once(s,original,READ_METHOD+rebuilt)
    s=once(s,'    def export(self):\n        result=self.load()','    def export(self):\n        result=self._build_reference()')
    return s

def app_edit(s):
    s=once(s,'    fixed.save()\nregistration = BaseRegistration','    # Runtime rejects mismatched lock in memory; do not rewrite calibration.\nregistration = BaseRegistration')
    s=once(s,'if fixed.data.get("corners") is None:\n    registration.invalidate()\n','')
    s=once(s,'            d,_=registration.export()\n            summary=', '            d=registration.load()\n            summary=')
    return s

def atomic(path,raw):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.cal_split_')
    try:
        with os.fdopen(fd,'wb') as f: f.write(raw)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def prepare(root):
    if git(root,'rev-parse','HEAD') != BASE: raise RuntimeError('HEAD differs from pinned base; no changes made.')
    if git(root,'status','--porcelain','--',*BLOBS,TOOL,'docs/tracking/calibration_split_stage1.md'):
        raise RuntimeError('Target files have local changes; no changes made.')
    old={p:(root/p).read_bytes() for p in BLOBS}
    source={p:pinned(root/p,b) for p,b in BLOBS.items()}
    new={'app.py':app_edit(source['app.py']), 'vision/base_registration.py':registration_edit(source['vision/base_registration.py']), TOOL:TOOL_SOURCE,'docs/tracking/calibration_split_stage1.md':NOTE}
    for p,s in new.items():
        if p.endswith('.py'): compile(s,p,'exec')
        if p not in old and (root/p).exists(): raise RuntimeError('New path already exists: '+p)
    return old,{p:s.encode() for p,s in new.items()}

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('root',type=Path,nargs='?',default=Path.cwd()); g=p.add_mutually_exclusive_group(required=True);g.add_argument('--check',action='store_true');g.add_argument('--apply',action='store_true'); a=p.parse_args(); root=a.root.resolve()
    old,new=prepare(root)
    print('BASE',BASE); print('Compile PASS:', *[p for p in new if p.endswith('.py')],sep='\n')
    if a.check: print('CHECK ONLY: no files changed.');return
    backup=Path(tempfile.mkdtemp(prefix='calibration_split_backup_',dir=root.parent))
    for p,raw in old.items(): atomic(backup/p,raw)
    applied=[]
    try:
        for p,raw in new.items():
            if p in old and (root/p).read_bytes()!=old[p]: raise RuntimeError('File changed during apply: '+p)
            if p not in old and (root/p).exists(): raise RuntimeError('New file appeared: '+p)
            atomic(root/p,raw);applied.append(p)
    except Exception:
        for p in reversed(applied):
            if (root/p).read_bytes()!=new[p]: continue
            if p in old: atomic(root/p,old[p])
            else: (root/p).unlink()
        raise
    print('APPLIED stage 1 candidate. Backup:',backup);print('No commit/push. No hardware test. Inspect git diff and test before acceptance.')

if __name__=='__main__': main()

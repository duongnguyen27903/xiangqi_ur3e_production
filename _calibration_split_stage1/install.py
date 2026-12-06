"""One-click stage 1 candidate installation; no network or hardware calls."""
from pathlib import Path
import subprocess
import sys
import apply_calibration_split as patch

ROOT = Path(__file__).resolve().parents[1]
BRANCH = 'refactor/calibration-tools-stage1'


def install(root=ROOT):
    root = root.resolve()
    if Path(patch.git(root, 'rev-parse', '--show-toplevel')).resolve() != root:
        raise RuntimeError('Extract ZIP contents into the exact Git project root (next to app.py).')
    if patch.git(root, 'rev-parse', 'HEAD') != patch.BASE:
        raise RuntimeError('HEAD differs from expected '+patch.BASE+'; no source changes made.')
    branch = patch.git(root, 'branch', '--show-current')
    # Check every target and compile the transformed code before switching branches.
    patch.prepare(root)
    print('PREFLIGHT PASS: pinned base, source hashes, target paths, Python syntax.', flush=True)
    if branch != BRANCH:
        existing = subprocess.run(['git','-C',str(root),'show-ref','--verify','--quiet','refs/heads/'+BRANCH])
        if existing.returncode == 0:
            raise RuntimeError('Branch already exists: '+BRANCH+'. No changes made. Use an untouched base checkout.')
        if existing.returncode != 1:
            raise RuntimeError('Could not inspect local branch.')
        subprocess.run(['git','-C',str(root),'switch','-c',BRANCH],check=True)
    # The original updater revalidates HEAD, target files and syntax; creates a backup and applies atomically per file.
    subprocess.run([sys.executable,str(Path(patch.__file__).resolve()),str(root),'--apply'],check=True)
    print('\nINSTALLATION COMPLETE: stage 1 candidate only. No hardware started. No commit/push.',flush=True)


if __name__ == '__main__':
    try:
        install()
    except Exception as exc:
        print('\nINSTALLATION STOPPED:',exc,file=sys.stderr,flush=True)
        print('Do not start the updated program if installation failed. Check the log and git status.',file=sys.stderr)
        sys.exit(1)

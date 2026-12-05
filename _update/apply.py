"""T04.04+05 verified local patch. No device or runtime imports."""
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import time

STAGE = Path(__file__).resolve().parent
ROOT = STAGE.parent
MANIFEST = STAGE / 'manifest.json'
STATE = STAGE / 't04_04_05_state.json'


def blob(b):
    return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()


def sha(b):
    return hashlib.sha256(b).hexdigest()


def safe_path(root, rel):
    p = root / rel
    if not p.resolve().is_relative_to(root.resolve()):
        raise ValueError('Path outside project: '+rel)
    if p.is_symlink():
        raise ValueError('Symlink not supported: '+rel)
    return p


def read(p):
    return p.read_bytes() if p.exists() else None


def atomic(p, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.t04-', dir=p.parent)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if p.exists():
            shutil.copymode(p,tmp)
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)


def prepare(root, stage, manifest):
    """Check every expected blob and every edit before writing anything."""
    work = {}
    for rel, expected in manifest.get('read_only_guards', {}).items():
        raw = read(safe_path(root,rel))
        if raw is None or expected not in (blob(raw),blob(raw.replace(b'\r\n',b'\n'))):
            raise ValueError('Related caller blob mismatch: '+rel)
        print('PASS caller:',rel)
    for rel, spec in manifest['entries'].items():
        p=safe_path(root,rel); old=read(p); expected=spec['base_blob']
        if expected is None:
            if old is not None: raise ValueError('New file already exists: '+rel)
            payload=safe_path(stage,spec['payload']).read_bytes()
            if sha(payload) != spec['payload_sha256']:
                raise ValueError('Payload checksum mismatch: '+rel)
            new=payload
        else:
            if old is None: raise FileNotFoundError('Missing expected file: '+rel)
            norm=old.replace(b'\r\n',b'\n')
            # Git commonly normalizes CRLF in a Windows working tree.
            if blob(old)!=expected and blob(norm)!=expected:
                raise ValueError('Base blob mismatch: '+rel+'; expected '+expected+'; got '+blob(norm))
            text=norm.decode('utf-8')
            for edit in spec['edits']:
                n=text.count(edit['old'])
                if n!=edit['count']:
                    raise ValueError(f'Anchor count {n} != {edit["count"]}: {rel}')
                text=text.replace(edit['old'],edit['new'])
            text+=spec.get('append','')
            new=text.encode('utf-8')
            if b'\r\n' in old and b'\n' not in old.replace(b'\r\n',b''):
                new=new.replace(b'\n',b'\r\n')
        if rel.endswith('.py'):
            ast.parse(new.decode('utf-8'), filename=rel)
        work[rel]=(old,new)
    return work


def apply(root, stage, manifest, statefile):
    if statefile.exists():
        raise ValueError('An update record already exists. Roll back or inspect it first.')
    work=prepare(root,stage,manifest)
    backup=Path(tempfile.mkdtemp(prefix=root.name+'_T04_backup_',dir=root.parent))
    rec={'root':str(root.resolve()),'backup':str(backup.resolve()),'base':manifest['base'],'files':{},'status':'prepared'}
    for rel,(old,new) in work.items():
        if old is not None: atomic(safe_path(backup,rel),old)
        rec['files'][rel]={'before':None if old is None else sha(old),'after':sha(new)}
    atomic(statefile,json.dumps(rec,indent=2).encode())
    done=[]
    try:
        for rel,(old,new) in work.items():
            p=safe_path(root,rel)
            if read(p)!=old: raise RuntimeError('Concurrent change before write: '+rel)
            atomic(p,new); done.append(rel)
        rec['status']='applied'
        atomic(statefile,json.dumps(rec,indent=2).encode())
    except BaseException:
        for rel in reversed(done):
            old,new=work[rel]; p=safe_path(root,rel)
            if read(p)!=new:
                raise RuntimeError('Concurrent change during recovery; inspect backup: '+str(backup))
            if old is None: p.unlink()
            else: atomic(p,old)
        rec['status']='restored_after_error'
        atomic(statefile,json.dumps(rec,indent=2).encode())
        raise
    print('Applied',len(work),'files. Backup:',backup)


def rollback(root,statefile):
    rec=json.loads(statefile.read_text(encoding='utf-8'))
    if rec['root']!=str(root.resolve()): raise ValueError('Wrong project root')
    if rec['status'] not in ('prepared','applied'):
        raise ValueError('No active update to roll back; inspect '+str(statefile))
    backup=Path(rec['backup']); todo={}
    for rel,info in rec['files'].items():
        p=safe_path(root,rel); cur=read(p); actual=None if cur is None else sha(cur)
        if actual==info['before']: continue  # also supports interrupted apply
        if actual!=info['after']: raise ValueError('Local file changed since apply: '+rel)
        old=None if info['before'] is None else safe_path(backup,rel).read_bytes()
        if old is not None and sha(old)!=info['before']: raise ValueError('Backup mismatch: '+rel)
        todo[rel]=(cur,old)
    for rel,(cur,old) in todo.items():
        p=safe_path(root,rel)
        if read(p)!=cur: raise ValueError('Concurrent change during rollback: '+rel)
        if old is None: p.unlink()
        else: atomic(p,old)
    rec['status']='rolled_back'; atomic(statefile,json.dumps(rec,indent=2).encode())
    print('Rolled back',len(todo),'files. Backup retained:',backup)


def main():
    ap=argparse.ArgumentParser(); group=ap.add_mutually_exclusive_group()
    group.add_argument('--rollback',action='store_true'); group.add_argument('--check',action='store_true')
    args=ap.parse_args()
    try:
        if args.rollback: rollback(ROOT,STATE)
        else:
            manifest=json.loads(MANIFEST.read_text(encoding='utf-8'))
            if args.check:
                w=prepare(ROOT,STAGE,manifest); print('Preflight passed:',len(w),'files; no files changed.')
            else: apply(ROOT,STAGE,manifest,STATE)
        return 0
    except Exception as exc:
        print('STOP:',exc); return 1

if __name__=='__main__': raise SystemExit(main())

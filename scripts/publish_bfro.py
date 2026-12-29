"""Validate the staged incremental dataset before switching the browser index."""
import hashlib
import os
import subprocess

from bfro_snapshot import DATA, UPDATE, read
from build_bfro_dataset import PUBLIC as STAGING, save_public_report
from pull_bfro_full import ROOT, save

PUBLIC = ROOT / 'public/bfro-reviewed'


def publish_index(target, snapshot):
    staged = (STAGING / 'index.json').read_bytes()
    if target.exists() and target.read_bytes() == staged:
        return
    try:
        save(target, snapshot)
    except PermissionError:
        # A Windows reader may block rename-over-existing while allowing
        # ReplaceFileW. Never truncate the index being served to the app.
        if os.name != 'nt' or not target.exists():
            raise
        import ctypes
        from ctypes import wintypes
        pending = target.with_suffix('.json.tmp')
        if not pending.exists() or pending.read_bytes() != staged:
            raise
        replace = ctypes.WinDLL('kernel32', use_last_error=True).ReplaceFileW
        replace.argtypes = [wintypes.LPCWSTR] * 3 + [wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p]
        replace.restype = wintypes.BOOL
        if not replace(str(target), str(pending), None, 0, None, None):
            raise ctypes.WinError(ctypes.get_last_error())
    if target.read_bytes() != staged:
        raise ValueError('Published index differs from validated snapshot')


def main():
    subprocess.run(['node', 'scripts/test_bfro_dataset.mjs', '--staged'], cwd=ROOT, check=True)
    snapshot = read(STAGING / 'index.json')
    metadata = snapshot['metadata']
    for name in ('coverage', 'corpus-review', 'shared-coordinate-review', 'corpus-account-groups'):
        assert read(DATA / 'analysis' / (name + '.json'))['dataset_sha256'] == metadata['analysis_sha256']
    target = PUBLIC / 'index.json'
    before = read(target) if target.exists() else None
    if before:
        existing_hash = before['metadata']['analysis_sha256']
        if existing_hash not in {metadata['analysis_sha256'], '2f1fa32cd8342eacf4b79ecd4fa8d93c9aa869b6cc790a5327515e59c2183f8b'}:
            raise ValueError('Active browser snapshot differs from both reviewed builds. Check before switching.')
    (PUBLIC / 'reports').mkdir(exist_ok=True, parents=True)
    backup = UPDATE / 'browser-before'
    changes = []
    for row in snapshot['reports']:
        name = str(row['id']) + '.json'
        dest = PUBLIC / 'reports' / name
        staged = STAGING / 'reports' / name
        if dest.exists() and dest.read_bytes() == staged.read_bytes():
            continue
        changes.append((dest, staged))
    if before:
        # Only new IDs and reviewed revisions can change in an existing installation.
        allowed = set(metadata['added_ids'] + metadata['revised_ids'])
        for dest, _ in changes:
            if dest.exists() and int(dest.stem) not in allowed:
                raise ValueError('Unexpected change to existing report ' + dest.name)
        if existing_hash != metadata['analysis_sha256']:
            (backup / 'reports').mkdir(parents=True, exist_ok=True)
            if not (backup / 'index.json').exists():
                (backup / 'index.json').write_bytes(target.read_bytes())
            for dest, _ in changes:
                copy = backup / 'reports' / dest.name
                if dest.exists() and not copy.exists():
                    copy.write_bytes(dest.read_bytes())
    for dest, staged in changes:
        save_public_report(dest, read(staged))
        assert hashlib.sha256(dest.read_bytes()).digest() == hashlib.sha256(staged.read_bytes()).digest()
    publish_index(target, snapshot)
    print(f"Published {metadata['total']} reports and {metadata['with_points']} map points. Wrote {len(changes)} details.")


if __name__ == '__main__':
    main()

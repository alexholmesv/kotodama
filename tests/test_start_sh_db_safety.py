"""Deploys must never copy SQLite files (incl. -wal/-shm sidecars) from git over the live databases."""
from pathlib import Path

START = (Path(__file__).resolve().parent.parent / 'start.sh').read_text()


def test_vessel_sync_excludes_every_sqlite_file_kind():
    rsync = next(line for line in START.splitlines() if line.strip().startswith('rsync'))
    for pattern in ('*.db', '*.db-*', '*.sqlite*'):
        assert f'--exclude="{pattern}"' in rsync

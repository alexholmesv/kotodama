"""scripts/backup_databases.py: consistent snapshots, retention, and start.sh wiring."""
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))

import backup_databases as bd  # noqa: E402


def _make_db(path: Path, rows: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.execute('CREATE TABLE t (n INTEGER)')
    conn.executemany('INSERT INTO t VALUES (?)', [(i,) for i in range(rows)])
    conn.commit()
    conn.close()


def _count(path: Path) -> int:
    conn = sqlite3.connect(path)
    try:
        return conn.execute('SELECT COUNT(*) FROM t').fetchone()[0]
    finally:
        conn.close()


def test_snapshot_copies_platform_and_vessel_databases(tmp_path):
    platform = tmp_path / 'kotodama.db'
    _make_db(platform, 2)
    _make_db(tmp_path / 'instances' / 'alpha' / 'alpha.db', 3)
    snapshot, copied, failures = bd.run_snapshot(platform, tmp_path / 'instances', tmp_path / 'snaps')
    assert (copied, failures) == (2, [])
    assert _count(snapshot / '_platform' / 'kotodama.db') == 2
    assert _count(snapshot / 'alpha' / 'alpha.db') == 3


def test_snapshot_leaves_live_databases_untouched_and_ignores_sidecars(tmp_path):
    live = tmp_path / 'instances' / 'alpha' / 'alpha.db'
    _make_db(live, 4)
    (live.parent / 'alpha.db-wal').write_bytes(b'live wal')
    before = (live.read_bytes(), (live.parent / 'alpha.db-wal').read_bytes())
    snapshot, copied, _ = bd.run_snapshot(tmp_path / 'missing.db', tmp_path / 'instances', tmp_path / 'snaps')
    assert copied == 1
    assert [p.name for p in (snapshot / 'alpha').iterdir()] == ['alpha.db']
    assert (live.read_bytes(), (live.parent / 'alpha.db-wal').read_bytes()) == before


def test_corrupt_database_is_reported_not_raised(tmp_path):
    bad = tmp_path / 'instances' / 'alpha' / 'alpha.db'
    bad.parent.mkdir(parents=True)
    bad.write_bytes(b'not a sqlite file at all' * 50)
    _, copied, failures = bd.run_snapshot(tmp_path / 'missing.db', tmp_path / 'instances', tmp_path / 'snaps')
    assert copied == 0 and len(failures) == 1


def test_prune_keeps_newest_and_never_touches_foreign_folders(tmp_path):
    for stamp in ('20260101_000000', '20260102_000000', '20260103_000000'):
        (tmp_path / stamp).mkdir()
        (tmp_path / stamp / 'f.db').write_bytes(b'x')
    (tmp_path / 'my-manual-backup').mkdir()
    removed = bd.prune_old_snapshots(tmp_path, keep=2)
    assert [p.name for p in removed] == ['20260101_000000']
    assert (tmp_path / 'my-manual-backup').is_dir()
    assert (tmp_path / '20260103_000000' / 'f.db').exists()


def test_start_sh_snapshots_before_syncing_vessels():
    start = (ROOT / 'start.sh').read_text()
    assert 'scripts/backup_databases.py' in start
    assert start.index('backup_databases.py') < start.index('rsync')

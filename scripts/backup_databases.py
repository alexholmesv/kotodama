"""Snapshot every live SQLite database before a deploy touches the persistent disk.

Usage (from start.sh, before the vessel rsync):
    python scripts/backup_databases.py

Reads PLATFORM_DB_PATH and INSTANCES_DIR from the environment. Each run writes one
timestamped folder under BACKUP_DIR (default: <data dir>/predeploy_snapshots) and keeps
only the newest KEEP_SNAPSHOTS folders. Uses SQLite's online backup API, so the WAL is
folded in and a database that is being written to is still copied consistently.
Never modifies or deletes a live database.
"""
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

KEEP_SNAPSHOTS = 5
SNAPSHOT_DIRNAME = 'predeploy_snapshots'
PLATFORM_SNAPSHOT_SUBDIR = '_platform'
SNAPSHOT_TIMESTAMP_FORMAT = '%Y%m%d_%H%M%S'
NO_BACKUP_MARKER = '.no-backup'  # vessel whose data must not outlive deletion


def find_vessel_databases(instances_dir: Path) -> dict[str, list[Path]]:
    """Map vessel slug -> its top-level *.db files (sidecars like -wal are ignored)."""
    found: dict[str, list[Path]] = {}
    if not instances_dir.is_dir():
        return found
    for vessel_dir in sorted(p for p in instances_dir.iterdir() if p.is_dir()):
        if (vessel_dir / NO_BACKUP_MARKER).exists():
            continue
        dbs = sorted(vessel_dir.glob('*.db'))
        if dbs:
            found[vessel_dir.name] = dbs
    return found


def copy_database(source: Path, destination: Path) -> None:
    """Copy one database with the SQLite backup API; raises sqlite3.Error on failure."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    source_conn = sqlite3.connect(f'file:{source}?mode=ro', uri=True)
    try:
        dest_conn = sqlite3.connect(destination)
        try:
            source_conn.backup(dest_conn)
        finally:
            dest_conn.close()
    finally:
        source_conn.close()


def prune_old_snapshots(backup_root: Path, keep: int = KEEP_SNAPSHOTS) -> list[Path]:
    """Delete the oldest snapshot folders beyond `keep`; returns the removed folders.

    Only folders whose names look like our timestamps are considered, so nothing a
    person put in this directory by hand is ever touched.
    """
    folders = sorted(
        p for p in backup_root.iterdir()
        if p.is_dir() and _is_snapshot_name(p.name)
    )
    stale = folders[:-keep] if keep > 0 else folders
    for folder in stale:
        for item in sorted(folder.rglob('*'), reverse=True):
            if item.is_file():
                item.unlink()
            else:
                item.rmdir()
        folder.rmdir()
    return stale


def _is_snapshot_name(name: str) -> bool:
    try:
        datetime.strptime(name, SNAPSHOT_TIMESTAMP_FORMAT)
        return True
    except ValueError:
        return False


def run_snapshot(platform_db: Path, instances_dir: Path, backup_root: Path) -> tuple[Path, int, list[str]]:
    """Snapshot the platform DB and every vessel DB. Returns (folder, copied, failures)."""
    stamp = datetime.now(timezone.utc).strftime(SNAPSHOT_TIMESTAMP_FORMAT)
    snapshot = backup_root / stamp
    sources: list[tuple[Path, Path]] = []
    if platform_db.is_file():
        sources.append((platform_db, snapshot / PLATFORM_SNAPSHOT_SUBDIR / platform_db.name))
    for slug, dbs in find_vessel_databases(instances_dir).items():
        sources.extend((db, snapshot / slug / db.name) for db in dbs)

    copied, failures = 0, []
    for source, destination in sources:
        try:
            copy_database(source, destination)
            copied += 1
        except (sqlite3.Error, OSError) as exc:
            failures.append(f'{source}: {exc}')
    return snapshot, copied, failures


def main() -> int:
    platform_db = Path(os.environ['PLATFORM_DB_PATH'])
    instances_dir = Path(os.environ['INSTANCES_DIR'])
    backup_root = Path(os.environ.get('BACKUP_DIR') or platform_db.parent / SNAPSHOT_DIRNAME)
    backup_root.mkdir(parents=True, exist_ok=True)

    snapshot, copied, failures = run_snapshot(platform_db, instances_dir, backup_root)
    removed = prune_old_snapshots(backup_root)
    print(f'[backup_databases] {copied} database(s) -> {snapshot}; pruned {len(removed)} old snapshot(s)')
    for failure in failures:
        print(f'[backup_databases] FAILED {failure}', file=sys.stderr)
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())

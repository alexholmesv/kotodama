"""Live SQLite databases must never be tracked in git (parent repo or any vessel repo).

A tracked .db/-wal gets shipped on deploy; a stale copy of either can overwrite live
data (this is how a production member vanished). Vessel repos are separate git repos
(submodules), so each one is checked on its own.
"""
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DB_SUFFIXES = ('.db', '.sqlite', '.sqlite3')
DB_SIDECAR_MARKERS = ('.db-', '.sqlite-', '.sqlite3-')


def _tracked_files(repo: Path) -> list[str]:
    result = subprocess.run(
        ['git', '-C', str(repo), 'ls-files'], capture_output=True, text=True, check=False
    )
    return result.stdout.splitlines() if result.returncode == 0 else []


def _is_database_file(path: str) -> bool:
    name = path.rsplit('/', 1)[-1]
    return name.endswith(DB_SUFFIXES) or any(m in name for m in DB_SIDECAR_MARKERS)


def _vessel_repos() -> list[Path]:
    instances = ROOT / 'instances'
    if not instances.is_dir():
        return []
    return sorted(p for p in instances.iterdir() if (p / '.git').exists())


def test_parent_repo_tracks_no_database_files():
    offenders = [f for f in _tracked_files(ROOT) if _is_database_file(f)]
    assert not offenders, f'Database files tracked in parent repo: {offenders}'


@pytest.mark.parametrize('vessel', _vessel_repos() or [None], ids=lambda p: p.name if p else 'no-vessels')
def test_vessel_repo_tracks_no_database_files(vessel):
    if vessel is None:
        pytest.skip('no vessel submodules checked out')
    offenders = [f for f in _tracked_files(vessel) if _is_database_file(f)]
    assert not offenders, (
        f'{vessel.name} tracks database files {offenders}. '
        f'Fix: git rm --cached <file> in that vessel repo, then commit.'
    )

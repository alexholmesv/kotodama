"""Seeding a new vessel from a backup must NOT bring the backup's database unless asked."""
import os

import py7zr
import pytest

from vessel_backup_restore import get_vessel_backup_dir, restore_vessel

SLUG = 'seedtest'
BACKUP = f'{SLUG}_seed.7z'


@pytest.fixture()
def root(tmp_path):
    """A project root holding a backup that contains templates plus database files."""
    src = tmp_path / 'src'
    (src / 'templates').mkdir(parents=True)
    (src / 'templates' / 'base.html').write_text('<html></html>')
    for name in (f'{SLUG}.db', f'{SLUG}.db-wal', f'{SLUG}.db-shm'):
        (src / name).write_text('student: Test Person')
    backup_dir = get_vessel_backup_dir(str(tmp_path), SLUG)
    os.makedirs(backup_dir, exist_ok=True)
    with py7zr.SevenZipFile(os.path.join(backup_dir, BACKUP), 'w') as archive:
        archive.writeall(str(src), arcname='')
    return tmp_path


def _restored(root):
    base = root / 'instances' / SLUG
    return {p.relative_to(base).as_posix() for p in base.rglob('*') if p.is_file()}


def test_data_excluded_gives_clean_database(root):
    restore_vessel(str(root), SLUG, BACKUP, include_data=False)
    assert _restored(root) == {'templates/base.html'}


def test_data_included_restores_database_files(root):
    restore_vessel(str(root), SLUG, BACKUP, include_data=True)
    assert f'{SLUG}.db' in _restored(root)


def test_normal_restore_still_includes_data_by_default(root):
    restore_vessel(str(root), SLUG, BACKUP)
    assert f'{SLUG}.db' in _restored(root)


@pytest.fixture()
def archive_bytes(root):
    path = os.path.join(get_vessel_backup_dir(str(root), SLUG), BACKUP)
    with open(path, 'rb') as fh:
        return fh.read()


def test_scan_endpoint_reports_database(authed_admin_client, archive_bytes):
    import io
    r = authed_admin_client.post('/test_admin/conjure/scan-seed',
                                 data={'seed_backup': (io.BytesIO(archive_bytes), 'b.7z')},
                                 content_type='multipart/form-data')
    body = r.get_json()
    assert r.status_code == 200 and body['has_database'] is True
    assert f'{SLUG}.db' in body['files']


def test_scan_endpoint_rejects_non_7z(authed_admin_client):
    import io
    r = authed_admin_client.post('/test_admin/conjure/scan-seed',
                                 data={'seed_backup': (io.BytesIO(b'x'), 'b.zip')},
                                 content_type='multipart/form-data')
    assert r.status_code == 400

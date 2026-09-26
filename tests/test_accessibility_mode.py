"""
Phase 7.1 — persons.accessibility_mode migration (neurodivergent mode).
- Fresh platform DBs get the column from PLATFORM_SCHEMA.
- Pre-Phase-7 DBs get it from migrate_persons_accessibility_mode(); existing rows
  default to 'standard'; re-running is a no-op; values outside {'standard','nd'}
  are rejected by the CHECK constraint.
"""
import sqlite3

import pytest

LEGACY_PERSONS_SQL = """
CREATE TABLE persons (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
INSERT INTO persons (id, email, password_hash, full_name, role)
VALUES ('p1', 'old@test.local', 'x', 'Old Member', 'tenant_user');
"""


@pytest.fixture()
def legacy_platform_db(tmp_path, monkeypatch):
    """A platform DB whose persons table predates Phase 7."""
    path = str(tmp_path / 'legacy.db')
    monkeypatch.setenv('PLATFORM_DB_PATH', path)
    conn = sqlite3.connect(path)
    conn.executescript(LEGACY_PERSONS_SQL)
    conn.commit()
    conn.close()
    return path


def _columns(path: str) -> set[str]:
    with sqlite3.connect(path) as conn:
        return {row[1] for row in conn.execute("PRAGMA table_info(persons)")}


def test_fresh_schema_has_column(tmp_path):
    from db_init import PLATFORM_SCHEMA
    path = str(tmp_path / 'fresh.db')
    with sqlite3.connect(path) as conn:
        conn.executescript(PLATFORM_SCHEMA)
    assert 'accessibility_mode' in _columns(path)


def test_migration_adds_column_with_standard_default(legacy_platform_db):
    from db_init import migrate_persons_accessibility_mode
    migrate_persons_accessibility_mode()
    with sqlite3.connect(legacy_platform_db) as conn:
        mode = conn.execute("SELECT accessibility_mode FROM persons WHERE id = 'p1'").fetchone()[0]
    assert mode == 'standard'


def test_migration_is_idempotent(legacy_platform_db):
    from db_init import migrate_persons_accessibility_mode
    migrate_persons_accessibility_mode()
    migrate_persons_accessibility_mode()
    assert 'accessibility_mode' in _columns(legacy_platform_db)


def test_nd_value_accepted_unknown_value_rejected(legacy_platform_db):
    from db_init import migrate_persons_accessibility_mode
    migrate_persons_accessibility_mode()
    with sqlite3.connect(legacy_platform_db) as conn:
        conn.execute("UPDATE persons SET accessibility_mode = 'nd' WHERE id = 'p1'")
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("UPDATE persons SET accessibility_mode = 'bogus' WHERE id = 'p1'")


# ── 7.2: nd_mode in the render context ───────────────────────────────────────

def test_is_nd_mode_values():
    from vessel_engine.renderer import is_nd_mode
    assert is_nd_mode({'accessibility_mode': 'nd'}) is True
    assert is_nd_mode({'accessibility_mode': 'standard'}) is False
    assert is_nd_mode({}) is False          # row predating the 7.1 column
    assert is_nd_mode(None) is False        # anonymous page (e.g. login)


def _rendered_nd_mode(client, monkeypatch, vessel_owner, mode: str) -> bool:
    """Log in as the test owner with `mode` set and return nd_mode from /dashboard's context.

    render_vessel_template() renders through its own Jinja Environment, so Flask's
    template_rendered signal never fires — capture the context at Template.render instead.
    """
    import jinja2
    from database import open_platform_db
    person, _, temp_pw = vessel_owner
    db = open_platform_db()
    db.execute("UPDATE persons SET accessibility_mode = ? WHERE id = ?", (mode, person['id']))
    db.commit()
    db.close()
    host = {'Host': 'testschool.localhost'}
    client.post('/login', data={'email': 'owner@testschool.local', 'password': temp_pw}, headers=host)
    captured = []
    original_render = jinja2.Template.render

    def _recording_render(self, *args, **kwargs):
        captured.append(kwargs)
        return original_render(self, *args, **kwargs)

    monkeypatch.setattr(jinja2.Template, 'render', _recording_render)
    res = client.get('/dashboard', headers=host)
    assert res.status_code == 200
    return next(c['nd_mode'] for c in captured if 'nd_mode' in c)


def test_nd_person_renders_with_nd_mode(client, monkeypatch, vessel_owner):
    assert _rendered_nd_mode(client, monkeypatch, vessel_owner, 'nd') is True


def test_standard_person_renders_without_nd_mode(client, monkeypatch, vessel_owner):
    assert _rendered_nd_mode(client, monkeypatch, vessel_owner, 'standard') is False


# ── 7.3: data-mode on <html> ─────────────────────────────────────────────────

def _dashboard_html(client, vessel_owner, mode: str) -> str:
    from database import open_platform_db
    person, _, temp_pw = vessel_owner
    db = open_platform_db()
    db.execute("UPDATE persons SET accessibility_mode = ? WHERE id = ?", (mode, person['id']))
    db.commit()
    db.close()
    host = {'Host': 'testschool.localhost'}
    client.post('/login', data={'email': 'owner@testschool.local', 'password': temp_pw}, headers=host)
    res = client.get('/dashboard', headers=host)
    assert res.status_code == 200
    return res.get_data(as_text=True)


def test_html_tag_carries_nd_data_mode(client, vessel_owner):
    assert 'data-mode="nd"' in _dashboard_html(client, vessel_owner, 'nd')


def test_html_tag_carries_standard_data_mode(client, vessel_owner):
    assert 'data-mode="standard"' in _dashboard_html(client, vessel_owner, 'standard')


def test_login_page_is_standard(client, provisioned_vessel):
    res = client.get('/login', headers={'Host': 'testschool.localhost'})
    assert 'data-mode="standard"' in res.get_data(as_text=True)


# ── 7.5: POST /api/me/accessibility-mode ─────────────────────────────────────

def _login_owner(client, vessel_owner):
    _, _, temp_pw = vessel_owner
    client.post('/login', data={'email': 'owner@testschool.local', 'password': temp_pw},
                headers={'Host': 'testschool.localhost'})


def _stored_mode(person_id: str) -> str:
    from database import open_platform_db
    db = open_platform_db()
    try:
        return db.execute("SELECT accessibility_mode FROM persons WHERE id = ?",
                          (person_id,)).fetchone()[0]
    finally:
        db.close()


def test_toggle_on_then_off_persists(client, vessel_owner):
    person, _, _ = vessel_owner
    _login_owner(client, vessel_owner)
    host = {'Host': 'testschool.localhost'}
    on = client.post('/api/me/accessibility-mode', json={'mode': 'nd'}, headers=host)
    assert on.status_code == 200 and on.get_json() == {'ok': True, 'mode': 'nd'}
    assert _stored_mode(person['id']) == 'nd'
    assert 'data-mode="nd"' in client.get('/dashboard', headers=host).get_data(as_text=True)
    off = client.post('/api/me/accessibility-mode', json={'mode': 'standard'}, headers=host)
    assert off.status_code == 200
    assert _stored_mode(person['id']) == 'standard'


def test_toggle_rejects_unknown_mode(client, vessel_owner):
    person, _, _ = vessel_owner
    _login_owner(client, vessel_owner)
    res = client.post('/api/me/accessibility-mode', json={'mode': 'bogus'},
                      headers={'Host': 'testschool.localhost'})
    assert res.status_code == 400
    assert _stored_mode(person['id']) == 'standard'


def test_toggle_requires_login(client, provisioned_vessel):
    res = client.post('/api/me/accessibility-mode', json={'mode': 'nd'},
                      headers={'Host': 'testschool.localhost'})
    assert res.status_code in (302, 401, 403)

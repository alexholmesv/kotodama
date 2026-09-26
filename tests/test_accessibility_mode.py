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

"""
Validates that tenant DB operations are strictly isolated:
- Each tenant's tables are in their own SQLite file under instances/{slug}/
- Cross-tenant queries return no results (no data leakage)
- Tenant DB connection factory uses the correct path per slug
"""
import os
import uuid
import pytest
import sqlite3
import tempfile
import shutil

from dotenv import load_dotenv
load_dotenv()


@pytest.fixture()
def tmp_env(tmp_path, monkeypatch):
    """Redirect DB paths to a clean temp directory for each test."""
    monkeypatch.setenv('PLATFORM_DB_PATH', str(tmp_path / 'kotodama.db'))
    monkeypatch.setenv('INSTANCES_DIR', str(tmp_path / 'instances'))
    monkeypatch.setenv('KOTODAMA_SECRET_RUNES', _fresh_fernet_key())
    yield tmp_path


def _fresh_fernet_key() -> str:
    from cryptography.fernet import Fernet
    return Fernet.generate_key().decode()


def _init_platform(platform_db_path: str):
    from db_init import PLATFORM_SCHEMA
    conn = sqlite3.connect(platform_db_path)
    conn.executescript(PLATFORM_SCHEMA)
    conn.commit()
    conn.close()


def _init_tenant(instances_dir: str, slug: str, prefix: str):
    from db_init import get_tenant_schema
    db_path = os.path.join(instances_dir, slug, f'{slug}.db')
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.executescript(get_tenant_schema(prefix))
    conn.commit()
    conn.close()
    return db_path


class TestTenantDBIsolation:
    def test_each_tenant_gets_separate_db_file(self, tmp_env):
        instances_dir = str(tmp_env / 'instances')
        path_a = _init_tenant(instances_dir, 'alpha', 'alpha')
        path_b = _init_tenant(instances_dir, 'beta', 'beta')

        assert path_a != path_b
        assert os.path.exists(path_a)
        assert os.path.exists(path_b)
        assert 'alpha' in path_a
        assert 'beta' in path_b

    def test_client_data_does_not_leak_across_tenants(self, tmp_env):
        instances_dir = str(tmp_env / 'instances')
        _init_tenant(instances_dir, 'alpha', 'alpha')
        _init_tenant(instances_dir, 'beta', 'beta')

        # Insert a client into alpha
        conn_a = sqlite3.connect(os.path.join(instances_dir, 'alpha', 'alpha.db'))
        conn_a.execute(
            "INSERT INTO alpha_clients (id, full_name, email) VALUES (?, ?, ?)",
            (str(uuid.uuid4()), 'Alice Alpha', 'alice@alpha.test')
        )
        conn_a.commit()
        conn_a.close()

        # Beta DB must not see alpha's client table or data
        conn_b = sqlite3.connect(os.path.join(instances_dir, 'beta', 'beta.db'))
        tables = conn_b.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
        table_names = [t[0] for t in tables]
        conn_b.close()

        assert 'alpha_clients' not in table_names
        assert 'beta_clients' in table_names

    def test_financial_ledger_isolated_per_tenant(self, tmp_env):
        instances_dir = str(tmp_env / 'instances')
        _init_tenant(instances_dir, 'gym1', 'gym1')
        _init_tenant(instances_dir, 'gym2', 'gym2')

        conn1 = sqlite3.connect(os.path.join(instances_dir, 'gym1', 'gym1.db'))
        conn1.execute(
            "INSERT INTO gym1_wealth_tapestry (id, entry_type, category, amount, description) VALUES (?, ?, ?, ?, ?)",
            (str(uuid.uuid4()), 'revenue', 'subscription', 99.00, 'Monthly membership')
        )
        conn1.commit()
        conn1.close()

        conn2 = sqlite3.connect(os.path.join(instances_dir, 'gym2', 'gym2.db'))
        tables = [t[0] for t in conn2.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()]
        conn2.close()

        assert 'gym1_wealth_tapestry' not in tables
        assert 'gym2_wealth_tapestry' in tables

    def test_open_tenant_db_factory_correct_path(self, tmp_env, monkeypatch):
        monkeypatch.setenv('INSTANCES_DIR', str(tmp_env / 'instances'))
        instances_dir = str(tmp_env / 'instances')
        _init_tenant(instances_dir, 'vesselx', 'vesselx')

        from database import open_tenant_db
        db = open_tenant_db('vesselx')
        tables = [t[0] for t in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()]
        db.close()

        assert 'vesselx_clients' in tables
        assert 'vesselx_wealth_tapestry' in tables

    def test_platform_db_does_not_contain_tenant_tables(self, tmp_env):
        _init_platform(str(tmp_env / 'kotodama.db'))
        instances_dir = str(tmp_env / 'instances')
        _init_tenant(instances_dir, 'shop1', 'shop1')

        conn = sqlite3.connect(str(tmp_env / 'kotodama.db'))
        tables = [t[0] for t in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()]
        conn.close()

        assert 'shop1_clients' not in tables
        assert 'vessels' in tables
        assert 'persons' in tables

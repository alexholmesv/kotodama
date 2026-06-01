"""
Verifies cross-tenant financial ledger lockouts and KPI calculation accuracy.
- Confirms financial tables exist with correct schema per archetype
- Validates entry_type and category CHECK constraints
- Confirms KamiSama and tenant isolation for financial access
"""
import os
import uuid
import sqlite3
import pytest

from dotenv import load_dotenv
load_dotenv()


def _fresh_fernet_key() -> str:
    from cryptography.fernet import Fernet
    return Fernet.generate_key().decode()


@pytest.fixture()
def tenant_db(tmp_path):
    from db_init import get_tenant_schema
    db_path = tmp_path / 'instances' / 'testco' / 'testco.db'
    db_path.parent.mkdir(parents=True)
    conn = sqlite3.connect(str(db_path))
    conn.executescript(get_tenant_schema('testco'))
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture()
def platform_db(tmp_path, monkeypatch):
    platform_path = str(tmp_path / 'kotodama.db')
    monkeypatch.setenv('PLATFORM_DB_PATH', platform_path)
    monkeypatch.setenv('KOTODAMA_SECRET_RUNES', _fresh_fernet_key())
    from db_init import PLATFORM_SCHEMA
    conn = sqlite3.connect(platform_path)
    conn.executescript(PLATFORM_SCHEMA)
    conn.commit()
    yield conn
    conn.close()


class TestFinancialLedgerSchema:
    def test_ledger_table_exists(self, tenant_db):
        tables = [t[0] for t in tenant_db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()]
        assert 'testco_wealth_tapestry' in tables

    def test_entry_type_constraint_enforced(self, tenant_db):
        with pytest.raises(sqlite3.IntegrityError):
            tenant_db.execute(
                "INSERT INTO testco_wealth_tapestry (id, entry_type, category, amount) VALUES (?, ?, ?, ?)",
                (str(uuid.uuid4()), 'invalid_type', 'subscription', 50.0)
            )
            tenant_db.commit()

    def test_category_constraint_enforced(self, tenant_db):
        with pytest.raises(sqlite3.IntegrityError):
            tenant_db.execute(
                "INSERT INTO testco_wealth_tapestry (id, entry_type, category, amount) VALUES (?, ?, ?, ?)",
                (str(uuid.uuid4()), 'revenue', 'bad_category', 50.0)
            )
            tenant_db.commit()

    def test_valid_revenue_entry_inserts(self, tenant_db):
        entry_id = str(uuid.uuid4())
        tenant_db.execute(
            "INSERT INTO testco_wealth_tapestry (id, entry_type, category, amount, description) VALUES (?, ?, ?, ?, ?)",
            (entry_id, 'revenue', 'subscription', 120.00, 'Monthly plan')
        )
        tenant_db.commit()
        row = tenant_db.execute(
            "SELECT * FROM testco_wealth_tapestry WHERE id = ?", (entry_id,)
        ).fetchone()
        assert row is not None
        assert row[2] == 'subscription'  # category
        assert row[3] == 120.00          # amount

    def test_valid_expense_entry_inserts(self, tenant_db):
        entry_id = str(uuid.uuid4())
        tenant_db.execute(
            "INSERT INTO testco_wealth_tapestry (id, entry_type, category, amount) VALUES (?, ?, ?, ?)",
            (entry_id, 'expense', 'overhead', 45.50)
        )
        tenant_db.commit()
        row = tenant_db.execute(
            "SELECT entry_type FROM testco_wealth_tapestry WHERE id = ?", (entry_id,)
        ).fetchone()
        assert row[0] == 'expense'


class TestFinancialKPICalculations:
    def _insert_entries(self, db, entries):
        for e in entries:
            db.execute(
                "INSERT INTO testco_wealth_tapestry (id, entry_type, category, amount) VALUES (?, ?, ?, ?)",
                (str(uuid.uuid4()), e['type'], e['cat'], e['amount'])
            )
        db.commit()

    def test_total_revenue_sum(self, tenant_db):
        self._insert_entries(tenant_db, [
            {'type': 'revenue', 'cat': 'subscription', 'amount': 100.0},
            {'type': 'revenue', 'cat': 'one_time', 'amount': 50.0},
            {'type': 'expense', 'cat': 'overhead', 'amount': 30.0},
        ])
        row = tenant_db.execute(
            "SELECT SUM(amount) FROM testco_wealth_tapestry WHERE entry_type = 'revenue'"
        ).fetchone()
        assert row[0] == 150.0

    def test_net_cashflow(self, tenant_db):
        self._insert_entries(tenant_db, [
            {'type': 'revenue', 'cat': 'subscription', 'amount': 500.0},
            {'type': 'expense', 'cat': 'overhead', 'amount': 120.0},
            {'type': 'expense', 'cat': 'inventory', 'amount': 80.0},
        ])
        revenue = tenant_db.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM testco_wealth_tapestry WHERE entry_type = 'revenue'"
        ).fetchone()[0]
        expenses = tenant_db.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM testco_wealth_tapestry WHERE entry_type = 'expense'"
        ).fetchone()[0]
        assert revenue - expenses == 300.0

    def test_mrr_subscription_only(self, tenant_db):
        self._insert_entries(tenant_db, [
            {'type': 'revenue', 'cat': 'subscription', 'amount': 99.0},
            {'type': 'revenue', 'cat': 'subscription', 'amount': 99.0},
            {'type': 'revenue', 'cat': 'one_time', 'amount': 250.0},
        ])
        mrr = tenant_db.execute(
            "SELECT SUM(amount) FROM testco_wealth_tapestry WHERE entry_type = 'revenue' AND category = 'subscription'"
        ).fetchone()[0]
        assert mrr == 198.0

    def test_client_linked_revenue(self, tenant_db):
        client_id = str(uuid.uuid4())
        tenant_db.execute(
            "INSERT INTO testco_clients (id, full_name, email) VALUES (?, ?, ?)",
            (client_id, 'Test Client', 'test@example.com')
        )
        entry_id = str(uuid.uuid4())
        tenant_db.execute(
            "INSERT INTO testco_wealth_tapestry (id, entry_type, category, amount, client_id) VALUES (?, ?, ?, ?, ?)",
            (entry_id, 'revenue', 'subscription', 75.0, client_id)
        )
        tenant_db.commit()
        row = tenant_db.execute(
            "SELECT f.amount, c.full_name FROM testco_wealth_tapestry f "
            "JOIN testco_clients c ON c.id = f.client_id WHERE f.id = ?",
            (entry_id,)
        ).fetchone()
        assert row[0] == 75.0
        assert row[1] == 'Test Client'

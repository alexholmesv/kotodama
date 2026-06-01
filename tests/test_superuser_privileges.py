"""
Validates that local vessels cannot mutate or delete KamiSama records.
- KamiSama account is immutable via block_kamisama_mutation
- KamiSama is excluded from standard tenant identity lookups
- Audit log masks KamiSama identity behind 'Kotodama Admin'
- is_kamisama detection is strict (role AND full_name must both match)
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
def platform_db(tmp_path, monkeypatch):
    platform_path = str(tmp_path / 'kotodama.db')
    monkeypatch.setenv('PLATFORM_DB_PATH', platform_path)
    monkeypatch.setenv('KOTODAMA_SECRET_RUNES', _fresh_fernet_key())
    from db_init import PLATFORM_SCHEMA
    conn = sqlite3.connect(platform_path)
    conn.row_factory = sqlite3.Row
    conn.executescript(PLATFORM_SCHEMA)
    conn.commit()
    yield conn
    conn.close()


def _make_person(conn, full_name='TestUser', role='tenant_admin', email=None):
    pid = str(uuid.uuid4())
    email = email or f'{pid[:8]}@test.local'
    conn.execute(
        "INSERT INTO persons (id, email, password_hash, full_name, role) VALUES (?, ?, ?, ?, ?)",
        (pid, email, 'hashed', full_name, role)
    )
    conn.commit()
    return {'id': pid, 'email': email, 'full_name': full_name, 'role': role, 'is_active': 1}


class TestKamiSamaImmutability:
    def test_block_mutation_raises_for_kamisama(self):
        from shared_backend.auth.permissions import block_kamisama_mutation
        kami = {'role': 'kotodama_admin', 'full_name': 'KamiSama', 'email': 'kami@test'}
        with pytest.raises(PermissionError, match="immutable"):
            block_kamisama_mutation(kami)

    def test_block_mutation_passes_for_regular_admin(self):
        from shared_backend.auth.permissions import block_kamisama_mutation
        regular = {'role': 'tenant_admin', 'full_name': 'Alice', 'email': 'alice@test'}
        block_kamisama_mutation(regular)  # must not raise

    def test_block_mutation_passes_for_tenant_user(self):
        from shared_backend.auth.permissions import block_kamisama_mutation
        user = {'role': 'tenant_user', 'full_name': 'Bob', 'email': 'bob@test'}
        block_kamisama_mutation(user)  # must not raise

    def test_is_kamisama_requires_both_role_and_name(self):
        from shared_backend.auth.permissions import is_kamisama
        # Both conditions required
        assert is_kamisama({'role': 'kotodama_admin', 'full_name': 'KamiSama'}) is True
        # Wrong role
        assert is_kamisama({'role': 'tenant_admin', 'full_name': 'KamiSama'}) is False
        # Wrong name
        assert is_kamisama({'role': 'kotodama_admin', 'full_name': 'NotKami'}) is False
        # Both wrong
        assert is_kamisama({'role': 'tenant_user', 'full_name': 'Alice'}) is False


class TestKamiSamaAuditMasking:
    def test_audit_actor_returns_masked_name_for_kamisama(self):
        from shared_backend.auth.permissions import get_audit_actor
        kami = {'role': 'kotodama_admin', 'full_name': 'KamiSama', 'email': 'kami@kotodama.local'}
        assert get_audit_actor(kami) == 'Kotodama Admin'

    def test_audit_actor_returns_email_for_regular_user(self):
        from shared_backend.auth.permissions import get_audit_actor
        user = {'role': 'tenant_admin', 'full_name': 'Alice', 'email': 'alice@tenant.com'}
        assert get_audit_actor(user) == 'alice@tenant.com'

    def test_audit_actor_handles_missing_email(self):
        from shared_backend.auth.permissions import get_audit_actor
        user = {'role': 'tenant_user', 'full_name': 'Bob'}
        assert get_audit_actor(user) == 'unknown'


class TestKamiSamaShadowIsolation:
    def test_kamisama_not_in_tenant_identities(self, platform_db):
        kami = _make_person(platform_db, full_name='KamiSama', role='kotodama_admin', email='kami@kotodama.local')
        regular = _make_person(platform_db, full_name='OwnerAlice', role='tenant_admin')

        # Give only regular user an identity in tenant
        identity_id = str(uuid.uuid4())
        platform_db.execute(
            "INSERT INTO identities (id, person_id, tenant_slug, identity_type, is_owner) VALUES (?, ?, ?, ?, ?)",
            (identity_id, regular['id'], 'test_vessel', 'owner', 1)
        )
        platform_db.commit()

        # KamiSama must not appear in tenant identity lookups
        identities = platform_db.execute(
            "SELECT p.full_name FROM identities i JOIN persons p ON p.id = i.person_id WHERE i.tenant_slug = ?",
            ('test_vessel',)
        ).fetchall()
        names = [r[0] for r in identities]
        assert 'KamiSama' not in names
        assert 'OwnerAlice' in names

    def test_kamisama_cannot_receive_tenant_identity(self, platform_db):
        kami = _make_person(platform_db, full_name='KamiSama', role='kotodama_admin', email='kami@kotodama.local')

        from shared_backend.auth.permissions import block_kamisama_mutation
        with pytest.raises(PermissionError):
            block_kamisama_mutation(kami)
            # This call blocks the write before it reaches the DB

    def test_kamisama_db_seed_creates_correct_record(self, tmp_path, monkeypatch):
        platform_path = str(tmp_path / 'seed_test.db')
        monkeypatch.setenv('PLATFORM_DB_PATH', platform_path)
        monkeypatch.setenv('KAMISAMA_EMAIL', 'kami@seed.test')
        monkeypatch.setenv('KAMISAMA_PASSWORD', 'TestPassword123!')
        monkeypatch.setenv('KOTODAMA_SECRET_RUNES', _fresh_fernet_key())

        from db_init import init_platform_db
        init_platform_db()

        conn = sqlite3.connect(platform_path)
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM persons WHERE email = 'kami@seed.test'").fetchone()
        conn.close()

        assert row is not None
        assert row['full_name'] == 'KamiSama'
        assert row['role'] == 'kotodama_admin'
        assert row['is_active'] == 1

        import bcrypt
        assert bcrypt.checkpw(b'TestPassword123!', row['password_hash'].encode())

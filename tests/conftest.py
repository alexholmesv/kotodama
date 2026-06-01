"""
Shared pytest fixtures for Kotodama tests.
Each test gets its own isolated tmp_path with fresh DBs and a clean app.
"""
import os
import uuid
import pytest


def _fernet_key() -> str:
    from cryptography.fernet import Fernet
    return Fernet.generate_key().decode()


@pytest.fixture()
def tmp_env(tmp_path, monkeypatch):
    """Redirect all DB paths to tmp_path and set required env vars."""
    monkeypatch.setenv('PLATFORM_DB_PATH', str(tmp_path / 'kotodama.db'))
    monkeypatch.setenv('INSTANCES_DIR', str(tmp_path / 'instances'))
    monkeypatch.setenv('KOTODAMA_SECRET_RUNES', _fernet_key())
    monkeypatch.setenv('ADMIN_SECRET_PATH', 'test_admin')
    monkeypatch.setenv('SECRET_KEY', 'test-secret-key-not-for-prod')
    monkeypatch.setenv('KAMISAMA_EMAIL', 'kami@test.local')
    monkeypatch.setenv('KAMISAMA_PASSWORD', 'TestKamiPass123!')
    yield tmp_path


@pytest.fixture()
def seeded_platform(tmp_env):
    """Initialise the platform DB and return the tmp_path."""
    from db_init import init_platform_db
    init_platform_db()
    return tmp_env


@pytest.fixture()
def flask_app(seeded_platform):
    """Return a fully configured test Flask app."""
    from app import create_app
    app = create_app()
    app.config['TESTING'] = True
    app.config['WTF_CSRF_ENABLED'] = False
    return app


@pytest.fixture()
def client(flask_app):
    with flask_app.test_client() as c:
        yield c


@pytest.fixture()
def authed_admin_client(flask_app):
    """Test client with a valid KamiSama admin session."""
    with flask_app.test_client() as c:
        c.post(
            f"/test_admin/login",
            data={'email': 'kami@test.local', 'password': 'TestKamiPass123!'},
            follow_redirects=True,
        )
        yield c


@pytest.fixture()
def provisioned_vessel(seeded_platform):
    """
    Create a minimal school vessel in the DB and return (tenant_dict, schema_prefix).
    Does NOT run git init — pure DB setup for unit testing.
    """
    from db_init import init_tenant_db
    from shared_backend.services.tenant_service import create_tenant

    slug = 'testschool'
    prefix = 'testschool'
    instances_dir = str(seeded_platform / 'instances')

    os.makedirs(os.path.join(instances_dir, slug, 'templates'), exist_ok=True)

    init_tenant_db(slug, prefix)
    tenant_id = create_tenant(
        slug=slug,
        name='Test School',
        subdomain='testschool.localhost',
        business_type='school',
        schema_prefix=prefix,
        instance_path=os.path.join(instances_dir, slug),
    )

    from database import open_platform_db
    db = open_platform_db()
    tenant = dict(db.execute("SELECT * FROM vessels WHERE id = ?", (tenant_id,)).fetchone())
    db.close()

    return tenant, prefix


@pytest.fixture()
def vessel_owner(provisioned_vessel, seeded_platform):
    """Create an owner identity for the test vessel; returns (person_dict, identity_dict)."""
    tenant, _ = provisioned_vessel
    from shared_backend.services.superuser_service import summon_vessel_owner, get_kamisama_person
    kami = get_kamisama_person()
    temp_pw = summon_vessel_owner(
        tenant_slug=tenant['vessel_slug'],
        email='owner@testschool.local',
        full_name='Test Owner',
        actor_person=kami,
    )

    from database import open_platform_db
    db = open_platform_db()
    person = dict(db.execute("SELECT * FROM persons WHERE email = 'owner@testschool.local'").fetchone())
    identity = dict(db.execute(
        "SELECT * FROM identities WHERE person_id = ? AND tenant_slug = ?",
        (person['id'], tenant['vessel_slug'])
    ).fetchone())
    db.close()

    return person, identity, temp_pw

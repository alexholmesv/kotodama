"""Renaming a vessel and moving it to a new address (Improvazilla -> ImprovazApp, 2026-12-04)."""
import pytest

from database import open_platform_db
from shared_backend.services.vessel_identity_service import set_vessel_identity


def _row(slug):
    db = open_platform_db()
    row = dict(db.execute("SELECT name, custom_domain FROM vessels WHERE vessel_slug = ?", (slug,)).fetchone())
    db.close()
    return row


# ── set_vessel_identity ────────────────────────────────────
def test_sets_name_and_domain(provisioned_vessel):
    set_vessel_identity('testschool', name='New Name', custom_domain='NewName.example.com')
    assert _row('testschool') == {'name': 'New Name', 'custom_domain': 'newname.example.com'}


def test_dry_run_writes_nothing(provisioned_vessel):
    change = set_vessel_identity('testschool', name='New Name', dry_run=True)
    assert change['after']['name'] == 'New Name'
    assert _row('testschool')['name'] == 'Test School'


def test_blank_domain_clears_it(provisioned_vessel):
    set_vessel_identity('testschool', custom_domain='a.example.com')
    set_vessel_identity('testschool', custom_domain='')
    assert _row('testschool')['custom_domain'] is None


def test_refuses_blank_name_and_unknown_slug(provisioned_vessel):
    with pytest.raises(ValueError):
        set_vessel_identity('testschool', name='  ')
    with pytest.raises(ValueError):
        set_vessel_identity('nope', name='X')


@pytest.fixture()
def other_vessel(provisioned_vessel, seeded_platform):
    """A second vessel, 'other', next to 'testschool'."""
    from db_init import init_tenant_db
    from shared_backend.services.tenant_service import create_tenant
    init_tenant_db('other', 'other')
    create_tenant(slug='other', name='Other', subdomain='other.localhost', business_type='school',
                  schema_prefix='other', instance_path=str(seeded_platform / 'instances' / 'other'))
    return 'other'


def test_refuses_domain_another_vessel_answers_at(other_vessel):
    set_vessel_identity('testschool', custom_domain='taken.example.com')
    with pytest.raises(ValueError, match="testschool"):
        set_vessel_identity(other_vessel, custom_domain='testschool.example.com')
    with pytest.raises(ValueError, match="testschool"):
        set_vessel_identity(other_vessel, custom_domain='taken.example.com')


def test_refuses_domain_of_a_familiar(other_vessel, provisioned_familiar):
    with pytest.raises(ValueError, match="Familiar"):
        set_vessel_identity(other_vessel, custom_domain=f"{provisioned_familiar['slug']}.example.com")


# ── Redirect from the old address ──────────────────────────
@pytest.fixture()
def renamed(provisioned_vessel, flask_app, monkeypatch):
    set_vessel_identity('testschool', custom_domain='newschool.example.com')
    return flask_app.test_client()


def test_old_address_redirects_in_production(renamed, monkeypatch):
    monkeypatch.setenv('ENV', 'production')
    resp = renamed.get('/login?next=/x', headers={'Host': 'testschool.example.com'})
    assert resp.status_code == 301
    assert resp.headers['Location'] == 'https://newschool.example.com/login?next=/x'


def test_post_keeps_its_method(renamed, monkeypatch):
    monkeypatch.setenv('ENV', 'production')
    resp = renamed.post('/login', headers={'Host': 'testschool.example.com'})
    assert resp.status_code == 308


def test_new_address_serves_the_vessel(renamed, monkeypatch):
    monkeypatch.setenv('ENV', 'production')
    resp = renamed.get('/login', headers={'Host': 'newschool.example.com'})
    assert resp.status_code != 301 and resp.status_code != 308
    assert resp.status_code < 500


def test_no_redirect_outside_production(renamed, monkeypatch):
    monkeypatch.setenv('ENV', 'development')
    resp = renamed.get('/login', headers={'Host': 'testschool.localhost'})
    assert resp.status_code not in (301, 308)


def test_owner_invite_links_use_the_new_address(provisioned_vessel, monkeypatch):
    from kotodama_admin.routes import _vessel_public_origin
    monkeypatch.setenv('BASE_DOMAIN', 'example.com')
    tenant, _ = provisioned_vessel
    assert _vessel_public_origin(tenant) == 'https://testschool.example.com'
    assert _vessel_public_origin({**tenant, 'custom_domain': 'newschool.example.com'}) == 'https://newschool.example.com'

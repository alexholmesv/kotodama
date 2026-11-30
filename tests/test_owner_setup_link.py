"""Owner credentials are only ever created through an emailed one-time link.

- Summoning a new owner locks the account and returns a raw token (never a password)
- Only the SHA-256 hash of the token is stored, with an expiry
- The link sets the password once; a second use, an expired link and a replaced link all fail
- send_owner_password_link refuses non-owners and KamiSama
- The summon route emails the link and shows no credential on screen
"""
import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import pytest

from database import open_platform_db
from shared_backend.services import email_service
from shared_backend.services.password_setup import EXPIRY_FORMAT, hash_token
from shared_backend.services.superuser_service import (
    get_kamisama_person, send_owner_password_link, summon_vessel_owner,
)

VESSEL_HOST = {'Host': 'testschool.localhost'}
OWNER_EMAIL = 'link.owner@testschool.local'
NEW_PASSWORD = 'BrandNewPass123!'


def _person(email: str) -> dict:
    db = open_platform_db()
    row = db.execute("SELECT * FROM persons WHERE email = ?", (email,)).fetchone()
    db.close()
    return dict(row)


def _summon(slug: str) -> str:
    return summon_vessel_owner(slug, OWNER_EMAIL, 'Link Owner', get_kamisama_person())


def _use_link(client, token: str, password: str = NEW_PASSWORD):
    return client.post(
        f'/reset-password/{token}',
        data={'password': password, 'password2': password},
        headers=VESSEL_HOST,
    )


def test_summon_locks_account_and_stores_only_token_hash(provisioned_vessel, seeded_platform):
    tenant, _ = provisioned_vessel
    token = _summon(tenant['vessel_slug'])
    person = _person(OWNER_EMAIL)
    assert person['reset_token'] == hash_token(token)
    assert token not in (person['reset_token'], person['password_hash'])
    assert not bcrypt.checkpw(token.encode(), person['password_hash'].encode())


def test_link_sets_password_once(flask_app, provisioned_vessel, seeded_platform):
    tenant, _ = provisioned_vessel
    token = _summon(tenant['vessel_slug'])
    with flask_app.test_client() as client:
        assert _use_link(client, token).status_code == 302
        person = _person(OWNER_EMAIL)
        assert bcrypt.checkpw(NEW_PASSWORD.encode(), person['password_hash'].encode())
        assert person['reset_token'] is None
        reused = _use_link(client, token, 'AnotherPass123!')
    assert reused.status_code == 200
    assert bcrypt.checkpw(NEW_PASSWORD.encode(), _person(OWNER_EMAIL)['password_hash'].encode())


def test_expired_link_is_refused(flask_app, provisioned_vessel, seeded_platform):
    tenant, _ = provisioned_vessel
    token = _summon(tenant['vessel_slug'])
    past = (datetime.now(timezone.utc) - timedelta(minutes=1)).strftime(EXPIRY_FORMAT)
    db = open_platform_db()
    db.execute("UPDATE persons SET reset_token_expiry = ? WHERE email = ?", (past, OWNER_EMAIL))
    db.commit()
    db.close()
    before = _person(OWNER_EMAIL)['password_hash']
    with flask_app.test_client() as client:
        assert _use_link(client, token).status_code == 200
    assert _person(OWNER_EMAIL)['password_hash'] == before


def test_new_link_replaces_old_link(provisioned_vessel, seeded_platform):
    tenant, _ = provisioned_vessel
    slug = tenant['vessel_slug']
    old_token = _summon(slug)
    owner_id = _person(OWNER_EMAIL)['id']
    issued = send_owner_password_link(slug, owner_id, get_kamisama_person())
    assert issued['token'] != old_token
    assert _person(OWNER_EMAIL)['reset_token'] == hash_token(issued['token'])


def test_link_refused_for_non_owner_and_kamisama(provisioned_vessel, seeded_platform):
    tenant, _ = provisioned_vessel
    kami = get_kamisama_person()
    with pytest.raises(ValueError):
        send_owner_password_link(tenant['vessel_slug'], str(uuid.uuid4()), kami)
    with pytest.raises(ValueError):
        send_owner_password_link(tenant['vessel_slug'], kami['id'], kami)


def test_summon_route_emails_link_and_shows_no_credential(
    authed_admin_client, provisioned_vessel, monkeypatch
):
    tenant, _ = provisioned_vessel
    sent = []
    monkeypatch.setenv('BASE_DOMAIN', 'kotodamaapp.com')
    monkeypatch.setattr(email_service, '_send', lambda to, subj, html, cfg=None: sent.append(html) or True)
    res = authed_admin_client.post(
        f"/test_admin/vessels/{tenant['vessel_slug']}/summon-owner",
        data={'email': OWNER_EMAIL, 'full_name': 'Link Owner'},
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert len(sent) == 1
    assert "https://testschool.kotodamaapp.com/reset-password/" in sent[0]
    assert 'Temporary Password' not in sent[0]
    assert 'One-Time Credential' not in res.get_data(as_text=True)
    assert _person(OWNER_EMAIL)['reset_token']


def test_send_link_route_emails_existing_owner(authed_admin_client, provisioned_vessel, monkeypatch):
    tenant, _ = provisioned_vessel
    slug = tenant['vessel_slug']
    _summon(slug)
    owner_id = _person(OWNER_EMAIL)['id']
    sent = []
    monkeypatch.setattr(email_service, '_send', lambda to, subj, html, cfg=None: sent.append(to) or True)
    res = authed_admin_client.post(
        f"/test_admin/vessels/{slug}/owner/send-password-link",
        data={'person_id': owner_id},
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert sent == [OWNER_EMAIL]

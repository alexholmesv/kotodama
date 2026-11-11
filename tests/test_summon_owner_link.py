"""summon_vessel_owner: creating a new owner vs. linking an existing platform account.

- New email            -> account created, one-time temp password returned
- Existing email       -> account linked as owner of the vessel, returns None, password untouched
- Email match          -> case-insensitive (no duplicate person for A@x.com vs a@x.com)
- KamiSama email       -> refused (vessel logins exclude it), nothing written
- Already has access   -> refused (login picks one identity per vessel)
"""
import uuid
from datetime import datetime

import pytest

from database import open_platform_db
from shared_backend.services.superuser_service import get_kamisama_person, summon_vessel_owner

EXISTING_HASH = 'existing-hash-do-not-touch'


def _insert_person(email: str, role: str = 'tenant_admin') -> str:
    person_id = str(uuid.uuid4())
    db = open_platform_db()
    db.execute(
        "INSERT INTO persons (id, email, password_hash, full_name, role, is_active, created_at) "
        "VALUES (?, ?, ?, 'Existing Person', ?, 1, ?)",
        (person_id, email, EXISTING_HASH, role, datetime.utcnow().isoformat()),
    )
    db.commit()
    db.close()
    return person_id


def _identity_rows(person_id: str, slug: str) -> list[dict]:
    db = open_platform_db()
    rows = db.execute(
        "SELECT * FROM identities WHERE person_id = ? AND tenant_slug = ?", (person_id, slug)
    ).fetchall()
    db.close()
    return [dict(r) for r in rows]


def _summon(slug: str, email: str):
    return summon_vessel_owner(
        tenant_slug=slug, email=email, full_name='Some Owner', actor_person=get_kamisama_person()
    )


def test_new_email_creates_account_and_returns_temp_password(provisioned_vessel, seeded_platform):
    tenant, _ = provisioned_vessel
    temp_password = _summon(tenant['vessel_slug'], 'brand.new@testschool.local')
    assert isinstance(temp_password, str) and temp_password

    db = open_platform_db()
    person = db.execute("SELECT * FROM persons WHERE email = 'brand.new@testschool.local'").fetchone()
    db.close()
    assert person['role'] == 'tenant_admin'
    assert _identity_rows(person['id'], tenant['vessel_slug'])[0]['is_owner'] == 1


def test_existing_account_is_linked_not_duplicated(provisioned_vessel, seeded_platform):
    tenant, _ = provisioned_vessel
    person_id = _insert_person('already.here@testschool.local')

    result = _summon(tenant['vessel_slug'], 'already.here@testschool.local')

    assert result is None
    rows = _identity_rows(person_id, tenant['vessel_slug'])
    assert len(rows) == 1 and rows[0]['is_owner'] == 1 and rows[0]['identity_type'] == 'owner'
    db = open_platform_db()
    person = db.execute("SELECT * FROM persons WHERE id = ?", (person_id,)).fetchone()
    count = db.execute("SELECT COUNT(*) FROM persons WHERE email = 'already.here@testschool.local'").fetchone()[0]
    db.close()
    assert person['password_hash'] == EXISTING_HASH
    assert count == 1


def test_email_match_ignores_case(provisioned_vessel, seeded_platform):
    tenant, _ = provisioned_vessel
    person_id = _insert_person('MixedCase@TestSchool.local')

    assert _summon(tenant['vessel_slug'], 'mixedcase@testschool.local') is None

    db = open_platform_db()
    count = db.execute("SELECT COUNT(*) FROM persons WHERE LOWER(email) = 'mixedcase@testschool.local'").fetchone()[0]
    db.close()
    assert count == 1
    assert len(_identity_rows(person_id, tenant['vessel_slug'])) == 1


def test_kamisama_account_is_refused(provisioned_vessel, seeded_platform):
    tenant, _ = provisioned_vessel
    kami = get_kamisama_person()

    with pytest.raises(ValueError, match='KamiSama'):
        _summon(tenant['vessel_slug'], kami['email'])

    assert _identity_rows(kami['id'], tenant['vessel_slug']) == []


def test_person_who_already_has_access_is_refused(provisioned_vessel, seeded_platform):
    tenant, _ = provisioned_vessel
    _summon(tenant['vessel_slug'], 'first.time@testschool.local')

    with pytest.raises(ValueError, match='already has access'):
        _summon(tenant['vessel_slug'], 'first.time@testschool.local')

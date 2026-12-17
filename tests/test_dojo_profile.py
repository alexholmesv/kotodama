"""DojoDesk member profile (Phase 22.2.4, 2026-12-17): personal details, own profile pages, own password.

The route tests turn the test school into a dojo vessel that uses DojoDesk's own templates.
"""
import shutil
import uuid
from datetime import date
from pathlib import Path

import pytest

from vessel_engine.db import member_profile
from vessel_engine.db.member_profile import ProfileError, clean_profile

ROOT = Path(__file__).resolve().parent.parent
HOST = {'Host': 'testschool.localhost'}
OWNER_EMAIL = 'owner@testschool.local'
TODAY = date(2026, 12, 17)


def _form(**overrides):
    return {'first_name': 'Ana', 'last_name': 'García', 'date_of_birth': '1990-05-14', 'phone': '+34 600 000 000',
            'address': 'Carrer Major 1', 'emergency_contact': 'Joan', 'emergency_phone': '+34 600 000 001',
            'bio': 'Karate since 2010.', **overrides}


class TestCleanProfile:
    def test_joins_the_name_and_keeps_the_details(self):
        values = clean_profile(_form(), today=TODAY)
        assert values['full_name'] == 'Ana García' and values['date_of_birth'] == '1990-05-14'
        assert values['emergency_contact'] == 'Joan'

    def test_empty_birth_date_is_allowed(self):
        assert clean_profile(_form(date_of_birth=''), today=TODAY)['date_of_birth'] == ''

    @pytest.mark.parametrize('bad', ['2027-01-01', '1899-12-31', 'yesterday', '1990-13-01'])
    def test_impossible_birth_dates_are_refused(self, bad):
        with pytest.raises(ProfileError) as err:
            clean_profile(_form(date_of_birth=bad), today=TODAY)
        assert err.value.code == 'bad_date'

    def test_a_name_is_required(self):
        with pytest.raises(ProfileError) as err:
            clean_profile(_form(first_name=' ', last_name=''), today=TODAY)
        assert err.value.code == 'no_name'

    def test_overlong_values_are_refused(self):
        with pytest.raises(ProfileError) as err:
            clean_profile(_form(address='x' * 301), today=TODAY)
        assert err.value.code == 'too_long'


@pytest.fixture()
def app_ctx(flask_app):
    with flask_app.app_context():
        yield


@pytest.fixture()
def dojo_member(app_ctx, provisioned_vessel, vessel_owner, seeded_platform):
    """The test school as a dojo with DojoDesk's templates; the owner also has a member row."""
    tenant, prefix = provisioned_vessel
    templates = Path(seeded_platform) / 'instances' / tenant['vessel_slug'] / 'templates'
    shutil.copytree(ROOT / 'instances' / 'dojodesk' / 'templates', templates, dirs_exist_ok=True)
    from database import open_platform_db
    db = open_platform_db()
    db.execute("UPDATE vessels SET elemental_affinity = 'dojo' WHERE vessel_slug = ?", (tenant['vessel_slug'],))
    db.commit()
    db.close()
    from vessel_engine.db._helpers import _db
    client_id = str(uuid.uuid4())
    vdb = _db(tenant)
    vdb.execute(f"INSERT INTO {prefix}_clients (id, full_name, email, identity) VALUES (?, ?, ?, 'student')",
                (client_id, 'Test Owner', OWNER_EMAIL))
    vdb.commit()
    return tenant, client_id


@pytest.fixture()
def owner_client(client, vessel_owner, dojo_member):
    client.post('/login', data={'email': OWNER_EMAIL, 'password': vessel_owner[2]}, headers=HOST)
    return client


class TestDojoProfilePages:
    def test_profile_pages_render(self, owner_client):
        for path in ('/profile', '/profile/edit', '/profile/password'):
            assert owner_client.get(path, headers=HOST).status_code == 200, path

    def test_saving_the_profile_stores_the_details(self, owner_client, dojo_member):
        tenant, client_id = dojo_member
        response = owner_client.post('/profile/edit', data=_form(), headers=HOST)
        assert response.status_code == 302 and response.headers['Location'].endswith('/profile')
        row = member_profile.get_member(tenant, client_id)
        assert row['full_name'] == 'Ana García' and row['date_of_birth'] == '1990-05-14'
        assert row['address'] == 'Carrer Major 1' and row['bio'] == 'Karate since 2010.'
        assert 'Carrer Major 1' in owner_client.get('/profile', headers=HOST).get_data(as_text=True)

    def test_a_bad_birth_date_is_shown_and_nothing_is_saved(self, owner_client, dojo_member):
        tenant, client_id = dojo_member
        body = owner_client.post('/profile/edit', data=_form(date_of_birth='2999-01-01'), headers=HOST).get_data(as_text=True)
        assert 'Date of birth is not a valid date.' in body
        assert member_profile.get_member(tenant, client_id)['date_of_birth'] is None

    def test_password_change(self, owner_client, vessel_owner):
        mismatch = owner_client.post('/profile/password', headers=HOST, data={
            'current_password': vessel_owner[2], 'new_password': 'kihon2026', 'new_password2': 'kata2026'})
        assert 'Passwords do not match.' in mismatch.get_data(as_text=True)
        wrong = owner_client.post('/profile/password', headers=HOST, data={
            'current_password': 'not-it-1', 'new_password': 'kihon2026', 'new_password2': 'kihon2026'})
        assert 'Current password is incorrect.' in wrong.get_data(as_text=True)
        done = owner_client.post('/profile/password', headers=HOST, data={
            'current_password': vessel_owner[2], 'new_password': 'kihon2026', 'new_password2': 'kihon2026'})
        assert done.status_code == 302
        import bcrypt
        from database import open_platform_db
        db = open_platform_db()
        stored = db.execute("SELECT password_hash FROM persons WHERE email = ?", (OWNER_EMAIL,)).fetchone()[0]
        db.close()
        assert bcrypt.checkpw(b'kihon2026', stored.encode())


class TestOtherVessels:
    def test_school_profile_pages_still_go_to_settings(self, client, vessel_owner):
        client.post('/login', data={'email': OWNER_EMAIL, 'password': vessel_owner[2]}, headers=HOST)
        for path in ('/profile/edit', '/profile/password'):
            response = client.get(path, headers=HOST)
            assert response.status_code == 302 and response.headers['Location'].endswith('/settings'), path

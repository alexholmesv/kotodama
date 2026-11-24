"""Phase 18.1 (2026-11-23): default-password guard.

Unit tests for vessel_engine/password_policy.py plus route tests proving that
* logging in with the house password (any casing) raises must_change_password,
* @example.com test accounts are exempt,
* the forced-change endpoint accepts the modal's {new_password} key (it used to read only
  {password}, so every modal submit got a 400), enforces the policy, and clears the flag,
* the voluntary change endpoint enforces the policy and clears the flag.
"""
import bcrypt
import pytest

from vessel_engine.password_policy import (
    DEFAULT_PASSWORD, check_new_password, is_default_password, is_exempt_email,
    needs_forced_change, validate_new_password, PasswordPolicyError,
)

HOST = {'Host': 'testschool.localhost'}


class TestPolicyUnit:
    @pytest.mark.parametrize("pw", ["yesand123", "YesAnd123", "YESAND123", "  yesand123  "])
    def test_default_password_any_casing(self, pw):
        assert is_default_password(pw)

    @pytest.mark.parametrize("pw", ["yesand1234", "yesand12", "", None, "Yes And 123"])
    def test_other_passwords_are_not_default(self, pw):
        assert not is_default_password(pw)

    def test_exempt_email_domains(self):
        assert is_exempt_email("zz-qa-owner@example.com")
        assert is_exempt_email("A@EXAMPLE.COM")
        assert not is_exempt_email("chris@studiogokko.jp")
        assert not is_exempt_email("x@notexample.com")
        assert not is_exempt_email(None)

    def test_needs_forced_change(self):
        assert needs_forced_change("YesAnd123", "chris@studiogokko.jp")
        assert not needs_forced_change("YesAnd123", "qa@example.com")
        assert not needs_forced_change("SomethingElse9", "chris@studiogokko.jp")

    @pytest.mark.parametrize("pw,code", [
        ("yesand123", "is_default"), ("YESAND123", "is_default"),
        ("short1", "too_short"), ("", "too_short"),
        ("onlyletters", "needs_mix"), ("12345678", "needs_mix"),
    ])
    def test_rejected(self, pw, code):
        assert check_new_password(pw)[0] == code

    @pytest.mark.parametrize("pw", ["improv2024", "Gokko-Tokyo-99", "a1b2c3d4"])
    def test_accepted(self, pw):
        assert check_new_password(pw) is None
        validate_new_password(pw)

    def test_validate_raises_with_code(self):
        with pytest.raises(PasswordPolicyError) as exc:
            validate_new_password("yesand123")
        assert exc.value.code == "is_default"

    def test_default_constant(self):
        assert DEFAULT_PASSWORD == "yesand123"


@pytest.fixture()
def member(provisioned_vessel, seeded_platform):
    """A vessel member with a clients row; returns a helper to create more."""
    tenant, prefix = provisioned_vessel
    from database import open_platform_db
    import sqlite3, os
    tdb = os.path.join(tenant['instance_path'], tenant['vessel_slug'] + '.db')

    def make(email, password, flag=0):
        import uuid
        pid = str(uuid.uuid4())
        db = open_platform_db()
        db.execute(
            "INSERT INTO persons (id, email, password_hash, full_name, role, is_active) "
            "VALUES (?, ?, ?, ?, 'tenant_user', 1)",
            (pid, email, bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=4)).decode(),
             email.split('@')[0]),
        )
        db.execute(
            "INSERT INTO identities (id, person_id, tenant_slug, identity_type) "
            "VALUES (?, ?, ?, 'student')", (str(uuid.uuid4()), pid, tenant['vessel_slug']))
        db.commit(); db.close()
        vdb = sqlite3.connect(tdb)
        vdb.execute(
            f"INSERT INTO {prefix}_clients (id, full_name, email, must_change_password, is_active) "
            f"VALUES (?, ?, ?, ?, 1)", (str(uuid.uuid4()), email.split('@')[0], email, flag))
        vdb.commit(); vdb.close()
    return make


def _flag(provisioned_vessel, email):
    import sqlite3, os
    tenant, prefix = provisioned_vessel
    vdb = sqlite3.connect(os.path.join(tenant['instance_path'], tenant['vessel_slug'] + '.db'))
    row = vdb.execute(f"SELECT must_change_password FROM {prefix}_clients WHERE email = ?",
                      (email,)).fetchone()
    vdb.close()
    return bool(row[0])


def _login(client, email, password):
    return client.post('/login', data={'email': email, 'password': password}, headers=HOST)


class TestLoginFlag:
    def test_default_password_raises_flag_even_in_other_casing(self, client, member, provisioned_vessel):
        # stored hash is of the exact string typed, so a "YesAnd123" account is also caught
        member('chris@studiogokko.jp', 'YesAnd123', flag=0)
        resp = _login(client, 'chris@studiogokko.jp', 'YesAnd123')
        assert resp.status_code == 302
        assert _flag(provisioned_vessel, 'chris@studiogokko.jp') is True

    def test_flag_comes_back_after_being_cleared(self, client, member, provisioned_vessel):
        member('again@studiogokko.jp', 'yesand123', flag=0)
        _login(client, 'again@studiogokko.jp', 'yesand123')
        import sqlite3, os
        tenant, prefix = provisioned_vessel
        vdb = sqlite3.connect(os.path.join(tenant['instance_path'], tenant['vessel_slug'] + '.db'))
        vdb.execute(f"UPDATE {prefix}_clients SET must_change_password = 0 WHERE email = ?",
                    ('again@studiogokko.jp',))
        vdb.commit(); vdb.close()
        client.get('/logout', headers=HOST)
        _login(client, 'again@studiogokko.jp', 'yesand123')
        assert _flag(provisioned_vessel, 'again@studiogokko.jp') is True

    def test_example_com_is_exempt(self, client, member, provisioned_vessel):
        member('zz-qa@example.com', 'yesand123', flag=0)
        _login(client, 'zz-qa@example.com', 'yesand123')
        assert _flag(provisioned_vessel, 'zz-qa@example.com') is False

    def test_real_password_does_not_raise_flag(self, client, member, provisioned_vessel):
        member('ok@studiogokko.jp', 'GokkoTokyo99', flag=0)
        _login(client, 'ok@studiogokko.jp', 'GokkoTokyo99')
        assert _flag(provisioned_vessel, 'ok@studiogokko.jp') is False


class TestChangeEndpoints:
    def _in(self, client, member, email, pw, flag=1):
        member(email, pw, flag=flag)
        _login(client, email, pw)

    def test_forced_change_accepts_modal_key_and_clears_flag(self, client, member, provisioned_vessel):
        self._in(client, member, 'a@studiogokko.jp', 'yesand123')
        assert _flag(provisioned_vessel, 'a@studiogokko.jp') is True
        r = client.post('/api/profile/forced-password-change',
                        json={'new_password': 'MyOwnPass42'}, headers=HOST)
        assert r.status_code == 200 and r.get_json()['ok'] is True
        assert _flag(provisioned_vessel, 'a@studiogokko.jp') is False

    def test_forced_change_still_accepts_legacy_key(self, client, member, provisioned_vessel):
        self._in(client, member, 'b@studiogokko.jp', 'yesand123')
        r = client.post('/api/profile/forced-password-change',
                        json={'password': 'MyOwnPass42'}, headers=HOST)
        assert r.status_code == 200

    @pytest.mark.parametrize("pw,code", [
        ("YesAnd123", "is_default"), ("short1", "too_short"), ("allletters", "needs_mix"),
    ])
    def test_forced_change_rejects_policy_violations(self, client, member, provisioned_vessel, pw, code):
        self._in(client, member, 'c@studiogokko.jp', 'yesand123')
        r = client.post('/api/profile/forced-password-change', json={'new_password': pw}, headers=HOST)
        assert r.status_code == 400 and r.get_json()['code'] == code
        assert _flag(provisioned_vessel, 'c@studiogokko.jp') is True

    def test_voluntary_change_enforces_policy_and_clears_flag(self, client, member, provisioned_vessel):
        self._in(client, member, 'd@studiogokko.jp', 'yesand123')
        bad = client.post('/api/profile/change-password',
                          json={'current_password': 'yesand123', 'new_password': 'YESAND123'}, headers=HOST)
        assert bad.status_code == 400 and bad.get_json()['code'] == 'is_default'
        good = client.post('/api/profile/change-password',
                           json={'current_password': 'yesand123', 'new_password': 'Fresh2024pw'}, headers=HOST)
        assert good.status_code == 200
        assert _flag(provisioned_vessel, 'd@studiogokko.jp') is False

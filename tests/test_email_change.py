"""Changing a member's email (2026-12-17): the person themself with their password, admin staff for students and
teachers. Sign-in, member row and every email link move together; taken addresses and shared accounts are refused."""
import pytest

from vessel_engine import email_change as ec
from vessel_engine.modules.showcases.tests.test_routes import HOST, OWNER_EMAIL, PASSWORD, _post

DOMAIN = "mail.local"


@pytest.fixture()
def school(vessel_owner, flask_app, provisioned_vessel, monkeypatch):
    """Aya (student), Tess (teacher), Sam and Sue (stage managers). Notices are captured, not sent."""
    sent = []
    monkeypatch.setattr(ec, "notify_changed", lambda tenant, change, by_staff, vessel_config=None:
                        sent.append((change["old"], change["new"], by_staff)))
    owner = flask_app.test_client()
    owner.post("/login", data={"email": OWNER_EMAIL, "password": vessel_owner[2]}, headers=HOST)
    for name, identity in (("Aya", "student"), ("Tess", "teacher"), ("Sam", "stage_manager"), ("Sue", "stage_manager")):
        assert _post(owner, "/api/person/create", name=name, email=f"{name.lower()}@{DOMAIN}",
                     identity=identity, password=PASSWORD).status_code == 200
    return {"tenant": provisioned_vessel[0], "owner": owner, "sent": sent}


def _login(flask_app, email, password=PASSWORD):
    client = flask_app.test_client()
    assert client.post("/login", data={"email": email, "password": password}, headers=HOST).status_code in (200, 302)
    return client


def _client_id(flask_app, tenant, email):
    with flask_app.app_context():
        from vessel_engine.db import _db, _p
        row = _db(tenant).execute(f"SELECT id FROM {_p(tenant)}_clients WHERE LOWER(email) = ?", (email,)).fetchone()
        return row[0] if row else None


def _person_exists(email):
    from database import open_platform_db
    db = open_platform_db()
    try:
        return db.execute("SELECT 1 FROM persons WHERE LOWER(email) = ?", (email,)).fetchone() is not None
    finally:
        db.close()


def _signs_in(flask_app, email):
    client = flask_app.test_client()
    client.post("/login", data={"email": email, "password": PASSWORD}, headers=HOST)
    return client.post("/api/profile/change-email", headers=HOST, json={}).status_code != 401


# ── the person themself ─────────────────────────────────────────────────────────

def test_student_changes_own_email_with_password_and_signs_in_with_the_new_one(school, flask_app):
    aya = _login(flask_app, f"aya@{DOMAIN}")
    r = aya.post("/api/profile/change-email", headers=HOST, json={"new_email": " Aya.New@Mail.Local ", "current_password": PASSWORD})
    assert r.status_code == 200 and r.get_json()["email"] == "aya.new@mail.local"
    assert _client_id(flask_app, school["tenant"], "aya.new@mail.local")
    assert _person_exists("aya.new@mail.local") and not _person_exists(f"aya@{DOMAIN}")
    assert school["sent"] == [(f"aya@{DOMAIN}", "aya.new@mail.local", False)]
    assert _signs_in(flask_app, "aya.new@mail.local")


def test_wrong_password_changes_nothing(school, flask_app):
    aya = _login(flask_app, f"aya@{DOMAIN}")
    r = aya.post("/api/profile/change-email", headers=HOST, json={"new_email": "x@mail.local", "current_password": "nope"})
    assert r.status_code == 400 and r.get_json()["code"] == "wrong_password"
    assert _person_exists(f"aya@{DOMAIN}") and not school["sent"]


@pytest.mark.parametrize("new,code", [("not-an-email", ec.INVALID), (f"tess@{DOMAIN}", ec.TAKEN), (f"aya@{DOMAIN}", ec.SAME)])
def test_refusals(school, flask_app, new, code):
    aya = _login(flask_app, f"aya@{DOMAIN}")
    r = aya.post("/api/profile/change-email", headers=HOST, json={"new_email": new, "current_password": PASSWORD})
    assert r.status_code == 400 and r.get_json()["code"] == code
    assert _person_exists(f"aya@{DOMAIN}") and _person_exists(f"tess@{DOMAIN}")


# ── admin staff ─────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("target", ["aya", "tess"])
def test_stage_manager_changes_a_students_or_teachers_email(school, flask_app, target):
    sam = _login(flask_app, f"sam@{DOMAIN}")
    cid = _client_id(flask_app, school["tenant"], f"{target}@{DOMAIN}")
    r = _post(sam, "/api/person/change-email", person_id=cid, email=f"{target}2@{DOMAIN}")
    assert r.status_code == 200, r.get_json()
    assert _client_id(flask_app, school["tenant"], f"{target}2@{DOMAIN}") == cid
    assert _person_exists(f"{target}2@{DOMAIN}") and school["sent"] == [(f"{target}@{DOMAIN}", f"{target}2@{DOMAIN}", True)]


def test_stage_manager_cannot_change_another_stage_manager_or_the_owner(school, flask_app):
    sam = _login(flask_app, f"sam@{DOMAIN}")
    for email in (f"sue@{DOMAIN}", OWNER_EMAIL):
        cid = _client_id(flask_app, school["tenant"], email)
        if cid is None:
            continue                                     # the owner may have no member row: nothing to change then
        r = _post(sam, "/api/person/change-email", person_id=cid, email="hijack@mail.local")
        assert r.status_code == 403
    assert not _person_exists("hijack@mail.local")


def test_owner_may_change_a_stage_managers_email(school, flask_app):
    cid = _client_id(flask_app, school["tenant"], f"sue@{DOMAIN}")
    r = _post(school["owner"], "/api/person/change-email", person_id=cid, email=f"sue2@{DOMAIN}")
    assert r.status_code == 200 and _person_exists(f"sue2@{DOMAIN}")


def test_students_and_teachers_cannot_change_other_peoples_email(school, flask_app):
    cid = _client_id(flask_app, school["tenant"], f"aya@{DOMAIN}")
    for who in ("aya", "tess"):
        r = _post(_login(flask_app, f"{who}@{DOMAIN}"), "/api/person/change-email", person_id=cid, email="x@mail.local")
        assert r.status_code == 403
    assert not _person_exists("x@mail.local")


# ── the service ─────────────────────────────────────────────────────────────────

def test_email_links_move_but_logs_stay(school, flask_app):
    tenant = school["tenant"]
    with flask_app.app_context():
        from vessel_engine.db import _db, _p
        db, p = _db(tenant), _p(tenant)
        db.execute(f"CREATE TABLE IF NOT EXISTS {p}_zz_links (id INTEGER PRIMARY KEY, student_email TEXT)")
        db.execute(f"CREATE TABLE IF NOT EXISTS {p}_zz_log (id INTEGER PRIMARY KEY, actor_email TEXT)")
        db.execute(f"INSERT INTO {p}_zz_links (student_email) VALUES (?)", (f"AYA@{DOMAIN}",))
        db.execute(f"INSERT INTO {p}_zz_log (actor_email) VALUES (?)", (f"aya@{DOMAIN}",))
        db.commit()
        cid = db.execute(f"SELECT id FROM {p}_clients WHERE email = ?", (f"aya@{DOMAIN}",)).fetchone()[0]
        ec.change_email(tenant, cid, f"aya3@{DOMAIN}")
        assert db.execute(f"SELECT student_email FROM {p}_zz_links").fetchone()[0] == f"aya3@{DOMAIN}"
        assert db.execute(f"SELECT actor_email FROM {p}_zz_log").fetchone()[0] == f"aya@{DOMAIN}"


def test_account_shared_with_another_vessel_is_refused(school, flask_app):
    from database import open_platform_db
    pdb = open_platform_db()
    pid = pdb.execute("SELECT id FROM persons WHERE email = ?", (f"aya@{DOMAIN}",)).fetchone()[0]
    pdb.execute("INSERT INTO identities (id, person_id, tenant_slug, identity_type) VALUES ('zz-other', ?, 'otherschool', 'student')", (pid,))
    pdb.commit()
    pdb.close()
    aya = _login(flask_app, f"aya@{DOMAIN}")
    r = aya.post("/api/profile/change-email", headers=HOST, json={"new_email": "aya9@mail.local", "current_password": PASSWORD})
    assert r.status_code == 400 and r.get_json()["code"] == ec.OTHER_VESSEL
    assert _person_exists(f"aya@{DOMAIN}") and not _client_id(flask_app, school["tenant"], "aya9@mail.local")


def test_account_without_a_usable_password_hash_is_a_wrong_password_not_a_crash(school, flask_app):
    aya = _login(flask_app, f"aya@{DOMAIN}")
    from database import open_platform_db
    pdb = open_platform_db()
    pdb.execute("UPDATE persons SET password_hash = 'not-a-hash' WHERE email = ?", (f"aya@{DOMAIN}",))
    pdb.commit()
    pdb.close()
    r = aya.post("/api/profile/change-email", headers=HOST, json={"new_email": "aya8@mail.local", "current_password": "x"})
    assert r.status_code == 400 and r.get_json()["code"] == "wrong_password"

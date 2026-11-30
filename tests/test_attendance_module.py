"""Student attendance module (19.7-19.13): who may read/write, the profile count, roll call, own history, school date."""
from datetime import datetime, timezone

import pytest

from vessel_engine.modules.showcases.tests.test_routes import HOST, OWNER_EMAIL, PASSWORD, _post

DAY = "2026-11-10"                                    # a Tuesday in the past
NEXT_WEEK = "2026-11-17"


def _db_p(tenant):
    from vessel_engine.db import _db, _p
    return _db(tenant), _p(tenant)


@pytest.fixture()
def school(vessel_owner, flask_app, provisioned_vessel):
    """Two classes of two teachers; Aya enrolled in the first, Ben in neither."""
    from vessel_engine.db import create_class
    from vessel_engine.db.meetup_attendees import _enroll
    tenant = provisioned_vessel[0]
    owner = flask_app.test_client()    # plain clients: the `client` fixture keeps a context that closes the db
    owner.post("/login", data={"email": OWNER_EMAIL, "password": vessel_owner[2]}, headers=HOST)
    for name, identity in (("Aya", "student"), ("Ben", "student"), ("Tess", "teacher")):
        reply = _post(owner, "/api/person/create", name=name, email=f"{name.lower()}@testschool.local",
                      identity=identity, password=PASSWORD)
        assert reply.status_code == 200
    with flask_app.app_context():
        mine = create_class(tenant, name="Mine", instructor="Tess", schedule_day="Tuesday", schedule_time="19:00")
        other = create_class(tenant, name="Other", instructor="Someone Else", schedule_day="Tuesday",
                             schedule_time="19:00")
        db, p = _db_p(tenant)
        ids = {n: db.execute(f"SELECT id FROM {p}_clients WHERE email = ?", (f"{n.lower()}@testschool.local",)
                             ).fetchone()[0] for n in ("Aya", "Ben")}
        _enroll(db, p, ids["Aya"], mine)
        db.commit()
    return {"tenant": tenant, "mine": mine, "other": other, "aya": ids["Aya"], "ben": ids["Ben"], "owner": owner}


def _login(flask_app, name):
    client = flask_app.test_client()
    reply = client.post("/login", data={"email": f"{name}@testschool.local", "password": PASSWORD}, headers=HOST)
    assert reply.status_code in (200, 302)
    return client


def _mark(client, class_id, student_id, status="present", day=DAY):
    return _post(client, "/api/attendance", student_id=student_id, class_id=class_id, status=status, date=day)


def _marks(flask_app, school, class_id, day=DAY):
    from vessel_engine.db.attendance_state import get_attendance_for_day
    with flask_app.app_context():
        return get_attendance_for_day(school["tenant"], class_id, day)


class TestPermissions:
    def test_students_cannot_read_or_write_attendance(self, school, flask_app):
        aya = _login(flask_app, "aya")
        for who in (school["aya"], school["ben"]):
            assert _mark(aya, school["mine"], who).status_code == 403
        assert aya.get(f"/api/attendance/day?class_id={school['mine']}&date={DAY}", headers=HOST).status_code == 403
        form = {"client_id": school["ben"], "class_id": school["mine"]}
        assert aya.post("/attendance", headers=HOST, data=form).status_code == 403
        assert aya.get("/attendance", headers=HOST).status_code == 403
        assert _marks(flask_app, school, school["mine"]) == {}

    def test_teacher_is_limited_to_their_own_classes(self, school, flask_app):
        tess = _login(flask_app, "tess")
        assert _mark(tess, school["mine"], school["aya"]).status_code == 200
        assert _mark(tess, school["other"], school["aya"]).status_code == 403
        assert tess.get(f"/api/attendance/day?class_id={school['other']}&date={DAY}", headers=HOST).status_code == 403
        assert _marks(flask_app, school, school["other"]) == {}

    def test_owner_may_mark_any_class(self, school, flask_app):
        assert _mark(school["owner"], school["other"], school["aya"]).status_code == 200


class TestHistory:
    def test_own_records_only_and_absences_do_not_count(self, school, flask_app):
        _mark(school["owner"], school["mine"], school["aya"], "late", DAY)
        _mark(school["owner"], school["mine"], school["aya"], "absent", NEXT_WEEK)
        _mark(school["owner"], school["mine"], school["ben"], "present", DAY)
        body = _login(flask_app, "aya").get("/api/my/attendance", headers=HOST).get_json()
        assert body["attended"] == 1
        assert [(e["date"], e["status"], e["class_name"]) for e in body["history"]] == [
            (NEXT_WEEK, "absent", "Mine"), (DAY, "late", "Mine")]

    def test_correcting_a_mark_keeps_one_entry_per_day(self, school, flask_app):
        from vessel_engine.db.attendance_history import sessions_attended
        _mark(school["owner"], school["mine"], school["aya"], "present")
        _mark(school["owner"], school["mine"], school["aya"], "absent")
        with flask_app.app_context():
            assert sessions_attended(school["tenant"], school["aya"]) == 0

    def test_signed_out_visitor_gets_nothing(self, flask_app, provisioned_vessel):
        assert flask_app.test_client().get("/api/my/attendance", headers=HOST).status_code != 200


class TestRollCall:
    def _signup(self, flask_app, school, client_id, name):
        from vessel_engine.db.meetup_attendees import ensure_schema
        with flask_app.app_context():
            db, p = _db_p(school["tenant"])
            ensure_schema(db, p)
            db.execute(f"INSERT INTO {p}_session_attendees (id, class_id, session_date, meetup_name, name_key, client_id) "
                       f"VALUES (?, ?, ?, ?, ?, ?)", (name, school["mine"], DAY, name, name.lower(), client_id))
            db.commit()

    def _roster(self, flask_app, school):
        from vessel_engine.db.roll_call import day_roster
        with flask_app.app_context():
            return day_roster(school["tenant"], school["mine"], DAY)

    def test_without_sign_ups_it_lists_the_enrolled(self, school, flask_app):
        people, source = self._roster(flask_app, school)
        assert source == "enrolled" and [a["client_id"] for a in people] == [school["aya"]]

    def test_sign_ups_then_enrolled_then_walk_ins(self, school, flask_app):
        from vessel_engine.db import create_client
        with flask_app.app_context():
            walker = create_client(school["tenant"], full_name="Walker", email="walker@testschool.local")
        self._signup(flask_app, school, school["ben"], "Ben")
        _mark(school["owner"], school["mine"], walker)
        people, source = self._roster(flask_app, school)
        assert source == "signups"
        assert [(a["client_id"], a["signed_up"], a["walk_in"]) for a in people] == [
            (school["ben"], True, False), (school["aya"], False, False), (walker, False, True)]
        reply = school["owner"].get(f"/api/class/{school['mine']}/summary?date={DAY}", headers=HOST).get_json()
        assert reply["headcount"] == 1 and len(reply["attendees"]) == 3


class TestSchoolDate:
    def test_a_tokyo_school_is_already_on_the_next_day(self, monkeypatch):
        from vessel_engine import vessel_clock
        evening_utc = datetime(2026, 11, 10, 16, 0, tzinfo=timezone.utc)      # 01:00 on the 11th in Tokyo
        monkeypatch.setattr(vessel_clock, "get_tenant_config", lambda t: {"features": {"self_checkin": True}})
        assert vessel_clock.vessel_today({}, now=evening_utc).isoformat() == "2026-11-11"
        monkeypatch.setattr(vessel_clock, "get_tenant_config", lambda t: {"timezone": "Europe/Madrid"})
        assert vessel_clock.vessel_today({}, now=evening_utc).isoformat() == "2026-11-10"

    def test_other_vessels_keep_the_server_date(self, monkeypatch):
        from vessel_engine import vessel_clock
        monkeypatch.setattr(vessel_clock, "get_tenant_config", lambda t: {})
        assert vessel_clock.vessel_timezone({}) is None

    def test_future_days_follow_the_school(self):
        from datetime import date
        from vessel_engine.db.attendance_week import is_future_day
        assert is_future_day("2026-11-11", date(2026, 11, 10))
        assert not is_future_day("2026-11-11", date(2026, 11, 11))

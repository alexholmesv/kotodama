"""The demo owner (ImprovazApp's KamiSama) can run the whole showcase workflow through all three views."""
import pytest

from vessel_engine.modules.showcases.tests.test_routes import (  # noqa: F401 - fixtures + helpers
    HOST, OWNER_EMAIL, _create, _feature_on, _post, class_id, owner)

FIRST_SATURDAY = "2026-01-03"


@pytest.fixture()
def demo(monkeypatch):
    """Register the test vessel's owner as a test account, which makes it the demo owner."""
    monkeypatch.setenv("TEST_ACCOUNT_EMAILS", OWNER_EMAIL)


def _new_class(flask_app, tenant, name, instructor="Someone Else"):
    from vessel_engine.db import create_class
    with flask_app.app_context():
        return create_class(tenant, name=name, instructor=instructor, schedule_day="Saturday",
                            schedule_time="10:00")


def _member(flask_app, tenant, email=OWNER_EMAIL):
    """(client id, identity, is_active, set of enrolled class ids) for a roster email."""
    from vessel_engine.db import _db, _p
    with flask_app.app_context():
        db, p = _db(tenant), _p(tenant)
        row = db.execute(f"SELECT id, identity, is_active FROM {p}_clients WHERE email = ?", (email,)).fetchone()
        classes = {r[0] for r in db.execute(f"SELECT class_id FROM {p}_enrollments WHERE client_id = ?", (row[0],))}
        return row[0], row[1], row[2], classes


def _view(client, role):
    assert client.get(f"/switch-role/{role}", headers=HOST).status_code == 302


class TestEnrolment:
    def test_first_visit_enrols_the_demo_owner_in_every_class(self, demo, owner, class_id, flask_app, provisioned_vessel):
        tenant = provisioned_vessel[0]
        other = _new_class(flask_app, tenant, "Short Form")
        owner.get("/api/scenes", headers=HOST)
        assert _member(flask_app, tenant)[3] == {class_id, other}

    def test_each_view_switch_sets_the_identity_and_picks_up_new_classes(self, demo, owner, class_id, flask_app,
                                                                        provisioned_vessel):
        tenant = provisioned_vessel[0]
        # A new vessel has no stage_manager rows, so admin views store the generic "manager" (Phase 22.2.0c).
        for role, identity in (("student", "student"), ("teacher", "teacher"), ("stage_manager", "manager"),
                               ("owner", "manager")):
            added = _new_class(flask_app, tenant, f"Added before {role}")
            _view(owner, role)
            _, now, active, classes = _member(flask_app, tenant)
            assert (now, active) == (identity, 1) and {class_id, added} <= classes

    def test_a_deactivated_demo_row_is_revived(self, demo, owner, class_id, flask_app, provisioned_vessel):
        from vessel_engine.db import _db, _p
        tenant = provisioned_vessel[0]
        _view(owner, "student")
        with flask_app.app_context():
            _db(tenant).execute(f"UPDATE {_p(tenant)}_clients SET is_active = 0 WHERE email = ?", (OWNER_EMAIL,))
            _db(tenant).commit()
        _view(owner, "student")
        assert _member(flask_app, tenant)[2] == 1

    def test_an_ordinary_owner_is_not_enrolled(self, owner, class_id, flask_app, provisioned_vessel):
        _view(owner, "student")
        assert _member(flask_app, provisioned_vessel[0])[3] == set()


class TestTeacherView:
    def _contacts(self, client):
        return [s["email"] for s in client.get("/api/student/contacts", headers=HOST).get_json()["students"]]

    def _student_in(self, owner, flask_app, tenant, cid):
        from vessel_engine.db import _db, _p
        assert _post(owner, "/api/person/create", name="Aya Sato", email="aya@testschool.local",
                     identity="student", password="StaffPassword123!").status_code == 200
        client_id = _member(flask_app, tenant, "aya@testschool.local")[0]
        with flask_app.app_context():
            _db(tenant).execute(f"INSERT INTO {_p(tenant)}_enrollments (id, client_id, class_id) VALUES (?, ?, ?)",
                                ("enr-aya", client_id, cid))
            _db(tenant).commit()

    def test_demo_owner_reaches_students_of_classes_taught_by_others(self, demo, owner, flask_app, provisioned_vessel):
        tenant = provisioned_vessel[0]
        cid = _new_class(flask_app, tenant, "Short Form")
        self._student_in(owner, flask_app, tenant, cid)
        _view(owner, "teacher")
        assert "aya@testschool.local" in self._contacts(owner)
        sent = owner.post("/api/student/message/send", headers=HOST,
                          json={"recipient_email": "aya@testschool.local", "subject": "Hi", "body": "See you"})
        assert sent.status_code == 200

    def test_an_ordinary_owner_previewing_teacher_stays_scoped_by_name(self, owner, flask_app, provisioned_vessel):
        tenant = provisioned_vessel[0]
        cid = _new_class(flask_app, tenant, "Short Form")
        self._student_in(owner, flask_app, tenant, cid)
        _view(owner, "teacher")
        assert "aya@testschool.local" not in self._contacts(owner)


class TestShowcaseDemo:
    def test_whole_workflow_stage_manager_teacher_student(self, demo, owner, class_id, flask_app, provisioned_vessel):
        # Stage Manager: switch showcases on, set a unit and its showcase.
        _view(owner, "stage_manager")
        assert _post(owner, f"/api/class/{class_id}/showcases/switch", enabled=True).status_code == 200
        unit = _create(owner, class_id, name="January", start_date="2026-01-01", end_date="2026-01-31",
                       threshold_type="sessions", threshold_value=1).get_json()["unit"]
        base = f"/api/showcase-units/{unit['id']}"
        assert _post(owner, f"{base}/showcase", show_date="2026-04-05", venue="Studio").status_code == 200
        client_id = _member(flask_app, provisioned_vessel[0])[0]

        # Student: not eligible yet.
        _view(owner, "student")
        assert _post(owner, f"{base}/signup").status_code == 400

        # Teacher: take attendance.
        _view(owner, "teacher")
        marked = _post(owner, "/api/attendance-sheet/bulk", class_id=class_id, date=FIRST_SATURDAY,
                       student_ids=[client_id], status="present")
        assert marked.get_json()["marked"] == 1

        # Student: eligible, sees the card, signs up.
        _view(owner, "student")
        cards = owner.get("/api/my/showcases", headers=HOST).get_json()
        assert cards["enabled"] is True and len(cards["cards"]) == 1
        assert _post(owner, f"{base}/signup").get_json()["changed"] is True

        # Stage Manager: sees the sign-up and closes the list.
        _view(owner, "stage_manager")
        assert owner.get(f"{base}/overview", headers=HOST).get_json()["counts"]["signed_up"] == 1
        assert _post(owner, f"{base}/signups/close", closed=True).status_code == 200

        # Student: cannot withdraw any more.
        _view(owner, "student")
        assert _post(owner, f"{base}/withdraw").status_code == 400

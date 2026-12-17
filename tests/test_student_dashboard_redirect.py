"""A student who reaches /dashboard in a vessel with its own staff dashboard (admin.html) is sent to their own page.

Alex, 2026-12-17: the student's dashboard is their profile page. Login sends everyone but stage managers to
/dashboard, so without this a student landed on the staff dashboard (school stats, "STAGE MANAGER").
"""
import os

import pytest

from vessel_engine.modules.showcases.tests.test_routes import HOST, OWNER_EMAIL, PASSWORD, _post


@pytest.fixture()
def staff_dashboard_vessel(vessel_owner, flask_app, provisioned_vessel):
    """The test vessel ships its own admin.html, like ImprovazApp and BigYes; Aya is a student, Tess a teacher."""
    tenant = provisioned_vessel[0]
    with open(os.path.join(tenant["instance_path"], "templates", "admin.html"), "w", encoding="utf-8") as fh:
        fh.write("STAFF DASHBOARD")
    owner = flask_app.test_client()
    owner.post("/login", data={"email": OWNER_EMAIL, "password": vessel_owner[2]}, headers=HOST)
    for name, identity in (("Aya", "student"), ("Tess", "teacher")):
        assert _post(owner, "/api/person/create", name=name, email=f"{name.lower()}@dash.local",
                     identity=identity, password=PASSWORD).status_code == 200
    return owner


def _signed_in(flask_app, name):
    client = flask_app.test_client()
    client.post("/login", data={"email": f"{name}@dash.local", "password": PASSWORD}, headers=HOST)
    return client


def test_student_is_sent_from_the_staff_dashboard_to_their_profile(staff_dashboard_vessel, flask_app):
    resp = _signed_in(flask_app, "aya").get("/dashboard", headers=HOST)
    assert resp.status_code == 302 and resp.headers["Location"].endswith("/profile")


def test_student_login_ends_on_their_profile(staff_dashboard_vessel, flask_app):
    client = flask_app.test_client()
    resp = client.post("/login", data={"email": "aya@dash.local", "password": PASSWORD}, headers=HOST,
                       follow_redirects=True)
    assert resp.request.path == "/profile" and b"STAFF DASHBOARD" not in resp.data


def test_owner_and_teacher_still_get_the_dashboard(staff_dashboard_vessel, flask_app):
    assert b"STAFF DASHBOARD" in staff_dashboard_vessel.get("/dashboard", headers=HOST).data
    assert b"STAFF DASHBOARD" in _signed_in(flask_app, "tess").get("/dashboard", headers=HOST).data

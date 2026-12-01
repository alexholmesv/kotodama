"""Students of one class: list, enrol / remove in bulk, capacity warning and who may do it."""
import pytest

from vessel_engine.modules.showcases.tests.test_routes import (  # noqa: F401 - fixtures + helpers
    HOST, PASSWORD, _post, _sign_in_as, owner)


def _new_class(flask_app, tenant, capacity=None):
    from vessel_engine.db import create_class
    with flask_app.app_context():
        return create_class(tenant, name="Long Form", schedule_day="Saturday", schedule_time="14:00",
                            capacity=capacity)


@pytest.fixture()
def klass(flask_app, provisioned_vessel):
    return _new_class(flask_app, provisioned_vessel[0])


@pytest.fixture()
def small_klass(flask_app, provisioned_vessel):
    return _new_class(flask_app, provisioned_vessel[0], capacity=1)


def _person(client, name, identity="student"):
    """Create a roster member and return their email."""
    email = f"{name.lower()}@testschool.local"
    reply = _post(client, "/api/person/create", name=name, email=email, identity=identity, password=PASSWORD)
    assert reply.status_code == 200
    return email


def _ids(flask_app, tenant, *emails):
    from vessel_engine.db import _db, _p
    with flask_app.app_context():
        db, p = _db(tenant), _p(tenant)
        return [db.execute(f"SELECT id FROM {p}_clients WHERE email = ?", (e,)).fetchone()[0] for e in emails]


@pytest.fixture()
def pair(owner, flask_app, provisioned_vessel):
    """Ids of two students, Ana and Ben."""
    emails = [_person(owner, "Ana"), _person(owner, "Ben")]
    return _ids(flask_app, provisioned_vessel[0], *emails)


def _url(class_id, action=""):
    return f"/api/classes/{class_id}/students{action}"


def _enroll(client, class_id, ids, **extra):
    return _post(client, _url(class_id, "/enroll"), student_ids=ids, **extra)


def _names(reply, key="enrolled"):
    return [s["name"] for s in reply.get_json()[key]]


class TestList:
    def test_splits_the_roster(self, owner, klass, pair):
        reply = owner.get(_url(klass), headers=HOST)
        assert _names(reply) == [] and {"Ana", "Ben"} <= set(_names(reply, "available"))

    def test_unknown_class_is_404(self, owner):
        assert owner.get(_url("missing"), headers=HOST).status_code == 404


class TestEnroll:
    def test_many_at_once(self, owner, klass, pair):
        reply = _enroll(owner, klass, pair)
        assert reply.get_json()["changed"] == 2 and _names(reply) == ["Ana", "Ben"]
        assert not {"Ana", "Ben"} & set(_names(reply, "available"))

    def test_repeats_and_already_enrolled_are_not_added_twice(self, owner, klass, pair):
        _enroll(owner, klass, [pair[0]])
        reply = _enroll(owner, klass, [pair[0], pair[1], pair[1]])
        assert reply.get_json()["changed"] == 1 and _names(reply) == ["Ana", "Ben"]

    def test_one_unknown_id_enrolls_nobody(self, owner, klass, pair):
        assert _enroll(owner, klass, [pair[0], "ghost"]).status_code == 400
        assert _names(owner.get(_url(klass), headers=HOST)) == []

    @pytest.mark.parametrize("bad", [None, [], "abc", [1], [""], ["x"] * 501])
    def test_malformed_lists_are_rejected(self, owner, klass, bad):
        assert _enroll(owner, klass, bad).status_code == 400

    def test_is_written_to_the_activity_log(self, owner, klass, pair, flask_app, provisioned_vessel):
        _enroll(owner, klass, pair)
        from vessel_engine.db import get_activity_log
        with flask_app.app_context():
            assert "Ana, Ben" in str(get_activity_log(provisioned_vessel[0]))


class TestCapacity:
    def test_going_over_asks_first_and_changes_nothing(self, owner, small_klass, pair):
        reply = _enroll(owner, small_klass, pair)
        body = reply.get_json()
        assert (reply.status_code, body["code"], body["over"], body["capacity"]) == (409, "over_capacity", 1, 1)
        assert _names(owner.get(_url(small_klass), headers=HOST)) == []

    def test_confirmed_goes_over(self, owner, small_klass, pair):
        reply = _enroll(owner, small_klass, pair, allow_over_capacity=True)
        assert reply.status_code == 200 and len(reply.get_json()["enrolled"]) == 2

    def test_filling_exactly_needs_no_confirmation(self, owner, small_klass, pair):
        assert _enroll(owner, small_klass, [pair[0]]).status_code == 200

    def test_resending_an_enrolled_student_to_a_full_class_is_harmless(self, owner, small_klass, pair):
        _enroll(owner, small_klass, [pair[0]])
        assert _enroll(owner, small_klass, [pair[0]]).get_json()["changed"] == 0


class TestRemove:
    def test_many_at_once(self, owner, klass, pair):
        _enroll(owner, klass, pair)
        reply = _post(owner, _url(klass, "/remove"), student_ids=pair)
        assert reply.get_json()["changed"] == 2 and _names(reply) == []

    def test_someone_not_in_the_class_is_ignored(self, owner, klass, pair):
        _enroll(owner, klass, [pair[0]])
        reply = _post(owner, _url(klass, "/remove"), student_ids=[pair[1]])
        assert reply.get_json()["changed"] == 0 and _names(reply) == ["Ana"]

    def test_other_classes_are_untouched(self, owner, klass, small_klass, pair):
        _enroll(owner, klass, [pair[0]])
        _enroll(owner, small_klass, [pair[0]])
        _post(owner, _url(klass, "/remove"), student_ids=[pair[0]])
        assert _names(owner.get(_url(small_klass), headers=HOST)) == ["Ana"]


class TestAccess:
    @pytest.mark.parametrize("identity", ["student", "teacher"])
    def test_only_stage_managers_and_owners(self, owner, klass, identity):
        _sign_in_as(owner, identity)
        assert owner.get(_url(klass), headers=HOST).status_code == 403
        assert _enroll(owner, klass, ["x"]).status_code == 403
        assert _post(owner, _url(klass, "/remove"), student_ids=["x"]).status_code == 403

    def test_signed_out_gets_nothing(self, client, klass):
        assert client.get(_url(klass), headers=HOST).status_code in (302, 401, 403)

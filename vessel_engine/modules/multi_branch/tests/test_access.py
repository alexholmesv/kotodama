"""Which branches owners, staff and students may see and run (access.py), against a real vessel DB."""
import uuid

import pytest

from vessel_engine.modules.multi_branch import access
from vessel_engine.modules.multi_branch import db as bdb
from vessel_engine.modules.multi_branch import membership as m

OWNER = {"identity_type": "owner", "is_owner": 1}
MANAGER = {"identity_type": "manager", "is_owner": 0}
STAGE_MANAGER = {"identity_type": "stage_manager", "is_owner": 0}
STUDENT = {"identity_type": "student", "is_owner": 0}


@pytest.fixture()
def dojos(provisioned_vessel, flask_app):
    """Three dojos (one inactive), a manager running karate, a student training in both active ones."""
    from vessel_engine.db import create_client
    tenant = provisioned_vessel[0]
    with flask_app.app_context():
        karate = bdb.create_branch(tenant, "Ranai Karate")
        jojutsu = bdb.create_branch(tenant, "Ranai Jojutsu")
        closed = bdb.create_branch(tenant, "Closed Dojo")
        bdb.set_branch_active(tenant, closed["id"], False)
        people = {name: create_client(tenant, full_name=name, email=f"{uuid.uuid4().hex[:8]}@test.local")
                  for name in ("manager", "student", "newcomer")}
        m.add_link(tenant, m.STAFF, karate["id"], people["manager"])
        m.add_link(tenant, m.MEMBERS, karate["id"], people["student"])
        m.add_link(tenant, m.MEMBERS, jojutsu["id"], people["student"])
        yield tenant, {"karate": karate, "jojutsu": jojutsu, "closed": closed}, people


def _names(branches):
    return [b["name"] for b in branches]


class TestVisibility:
    def test_owner_sees_and_runs_every_active_dojo(self, dojos):
        tenant, d, _ = dojos
        assert _names(access.visible_branches(tenant, OWNER, "")) == ["Ranai Jojutsu", "Ranai Karate"]
        assert access.can_manage(tenant, OWNER, "", d["jojutsu"]["id"])
        assert not access.can_see(tenant, OWNER, "", d["closed"]["id"])

    def test_manager_runs_only_assigned_dojo(self, dojos):
        tenant, d, people = dojos
        for identity in (MANAGER, STAGE_MANAGER):
            assert _names(access.managed_branches(tenant, identity, people["manager"])) == ["Ranai Karate"]
            assert access.can_manage(tenant, identity, people["manager"], d["karate"]["id"])
            assert not access.can_manage(tenant, identity, people["manager"], d["jojutsu"]["id"])
            assert not access.can_see(tenant, identity, people["manager"], d["jojutsu"]["id"])

    def test_manager_also_sees_where_they_train_but_cannot_run_it(self, dojos):
        tenant, d, people = dojos
        m.add_link(tenant, m.MEMBERS, d["jojutsu"]["id"], people["manager"])
        assert _names(access.visible_branches(tenant, MANAGER, people["manager"])) == ["Ranai Jojutsu", "Ranai Karate"]
        assert not access.can_manage(tenant, MANAGER, people["manager"], d["jojutsu"]["id"])

    def test_student_sees_own_dojos_and_runs_none(self, dojos):
        tenant, d, people = dojos
        assert _names(access.visible_branches(tenant, STUDENT, people["student"])) == ["Ranai Jojutsu", "Ranai Karate"]
        assert access.managed_branches(tenant, STUDENT, people["student"]) == []
        assert not access.can_manage(tenant, STUDENT, people["student"], d["karate"]["id"])

    def test_staff_link_ignored_for_a_student(self, dojos):
        tenant, d, people = dojos
        m.add_link(tenant, m.STAFF, d["jojutsu"]["id"], people["student"])
        assert not access.can_manage(tenant, STUDENT, people["student"], d["jojutsu"]["id"])

    def test_role_preview_keeps_real_staff_rights(self, dojos):
        tenant, d, people = dojos
        assert access.can_manage(tenant, STUDENT, people["manager"], d["karate"]["id"], original_type="stage_manager")

    def test_newcomer_and_missing_client_see_nothing(self, dojos):
        tenant, _, people = dojos
        assert access.visible_branches(tenant, STUDENT, people["newcomer"]) == []
        assert access.visible_branches(tenant, MANAGER, "") == []


class TestResolveCurrent:
    def test_choice_kept_when_allowed_else_first(self):
        visible = [{"id": "a", "name": "A"}, {"id": "b", "name": "B"}]
        assert access.resolve_current(visible, "b")["id"] == "b"
        assert access.resolve_current(visible, "gone")["id"] == "a"
        assert access.resolve_current(visible)["id"] == "a"
        assert access.resolve_current([], "a") is None

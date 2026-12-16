"""Branches schema, CRUD and membership against a real provisioned vessel database."""
import uuid

import pytest

from vessel_engine.modules.multi_branch import db as bdb
from vessel_engine.modules.multi_branch import membership as m
from vessel_engine.modules.multi_branch import validation as v


@pytest.fixture()
def world(provisioned_vessel, flask_app):
    """(tenant, client_id) inside an app context."""
    from vessel_engine.db import create_client
    tenant = provisioned_vessel[0]
    with flask_app.app_context():
        yield tenant, create_client(tenant, full_name="Kenji Mori", email=f"{uuid.uuid4().hex[:8]}@test.local")


def _new_client(tenant, name):
    from vessel_engine.db import create_client
    return create_client(tenant, full_name=name, email=f"{uuid.uuid4().hex[:8]}@test.local")


class TestValidation:
    @pytest.mark.parametrize("name, slug", [("Ranai Dojo – Karate", "ranai-dojo-karate"),
                                            ("  Jōjutsu  Club ", "jojutsu-club"), ("柔術", "")])
    def test_slug_from_name(self, name, slug):
        assert v.slug_from_name(name) == slug

    @pytest.mark.parametrize("raw", ["Bad Slug", "a--b", "-a", "ä"])
    def test_clean_slug_rejects(self, raw):
        with pytest.raises(v.BranchError):
            v.clean_slug(raw, "Name")

    def test_kanji_only_name_needs_a_slug(self):
        with pytest.raises(v.BranchError):
            v.clean_slug("", "柔術")
        assert v.clean_slug("jojutsu", "柔術") == "jojutsu"


class TestBranches:
    def test_schema_is_idempotent(self, world):
        tenant, _ = world
        bdb.ensure_schema(tenant)
        bdb.ensure_schema(tenant)
        assert bdb.list_branches(tenant) == []

    def test_create_and_read(self, world):
        tenant, _ = world
        branch = bdb.create_branch(tenant, " Ranai Karate ", federation="HDKI", city="Barcelona",
                                   watermark="空手道")
        assert (branch["name"], branch["slug"], branch["watermark"]) == ("Ranai Karate", "ranai-karate", "空手道")
        assert (branch["active"], branch["member_count"]) == (1, 0)
        assert bdb.get_branch_by_slug(tenant, "ranai-karate")["id"] == branch["id"]

    def test_create_rejects_blank_name_and_duplicate_slug(self, world):
        tenant, _ = world
        with pytest.raises(v.BranchError):
            bdb.create_branch(tenant, "  ")
        bdb.create_branch(tenant, "Ranai Karate")
        with pytest.raises(v.BranchError):
            bdb.create_branch(tenant, "Ranai karate")
        with pytest.raises(v.BranchError):
            bdb.create_branch(tenant, "Too long watermark", watermark="空手道空手道空手道")
        assert len(bdb.list_branches(tenant)) == 1

    def test_update_and_slug_clash(self, world):
        tenant, _ = world
        karate = bdb.create_branch(tenant, "Ranai Karate")
        jojutsu = bdb.create_branch(tenant, "柔術", slug="jojutsu")
        updated = bdb.update_branch(tenant, jojutsu["id"], name="Ranai Jojutsu", watermark="柔術")
        assert (updated["name"], updated["slug"], updated["watermark"]) == ("Ranai Jojutsu", "jojutsu", "柔術")
        with pytest.raises(v.BranchError):
            bdb.update_branch(tenant, jojutsu["id"], slug=karate["slug"])
        with pytest.raises(v.BranchError):
            bdb.update_branch(tenant, jojutsu["id"], active=0)  # not an editable field

    def test_deactivate_and_lists(self, world):
        tenant, _ = world
        a = bdb.create_branch(tenant, "Beta Dojo")
        bdb.create_branch(tenant, "alpha dojo")
        bdb.set_branch_active(tenant, a["id"], False)
        assert [b["name"] for b in bdb.list_branches(tenant)] == ["alpha dojo", "Beta Dojo"]
        assert [b["name"] for b in bdb.list_branches(tenant, active_only=True)] == ["alpha dojo"]

    def test_unknown_branch(self, world):
        tenant, _ = world
        for call in (lambda: bdb.get_branch(tenant, "nope"), lambda: bdb.get_branch_by_slug(tenant, "nope"),
                     lambda: bdb.set_branch_active(tenant, "nope", True)):
            with pytest.raises(v.BranchNotFoundError):
                call()


class TestMembership:
    def test_member_in_two_branches(self, world):
        tenant, client_id = world
        karate = bdb.create_branch(tenant, "Ranai Karate")
        jojutsu = bdb.create_branch(tenant, "Ranai Jojutsu")
        m.add_link(tenant, m.MEMBERS, karate["id"], client_id, added_by="owner")
        m.add_link(tenant, m.MEMBERS, jojutsu["id"], client_id)
        m.add_link(tenant, m.MEMBERS, jojutsu["id"], client_id)  # repeat is a no-op
        assert [b["name"] for b in m.branches_of(tenant, m.MEMBERS, client_id)] == ["Ranai Jojutsu", "Ranai Karate"]
        assert bdb.get_branch(tenant, karate["id"])["member_count"] == 1
        assert [c["id"] for c in m.clients_of(tenant, m.MEMBERS, karate["id"])] == [client_id]
        m.remove_link(tenant, m.MEMBERS, karate["id"], client_id)
        m.remove_link(tenant, m.MEMBERS, karate["id"], client_id)  # missing link is ignored
        assert [b["name"] for b in m.branches_of(tenant, m.MEMBERS, client_id)] == ["Ranai Jojutsu"]

    def test_staff_kept_apart_from_members(self, world):
        tenant, client_id = world
        branch = bdb.create_branch(tenant, "Ranai Karate")
        manager = _new_client(tenant, "Admin Aoki")
        m.add_link(tenant, m.STAFF, branch["id"], manager)
        m.add_link(tenant, m.MEMBERS, branch["id"], client_id)
        assert [c["full_name"] for c in m.clients_of(tenant, m.STAFF, branch["id"])] == ["Admin Aoki"]
        assert m.branches_of(tenant, m.STAFF, client_id) == []
        assert bdb.get_branch(tenant, branch["id"])["member_count"] == 1

    def test_inactive_branch_hidden_and_closed(self, world):
        tenant, client_id = world
        branch = bdb.create_branch(tenant, "Old Dojo")
        m.add_link(tenant, m.MEMBERS, branch["id"], client_id)
        bdb.set_branch_active(tenant, branch["id"], False)
        assert m.branches_of(tenant, m.MEMBERS, client_id) == []
        assert len(m.branches_of(tenant, m.MEMBERS, client_id, active_only=False)) == 1
        with pytest.raises(v.BranchError):
            m.add_link(tenant, m.MEMBERS, branch["id"], _new_client(tenant, "New Student"))

    def test_rejects_unknown_or_deleted_client_and_bad_link(self, world):
        from vessel_engine.db import _db, _p
        tenant, client_id = world
        branch = bdb.create_branch(tenant, "Ranai Karate")
        with pytest.raises(v.BranchNotFoundError):
            m.add_link(tenant, m.MEMBERS, branch["id"], "nope")
        db = _db(tenant)
        db.execute(f"UPDATE {_p(tenant)}_clients SET deleted_at = CURRENT_TIMESTAMP WHERE id = ?", (client_id,))
        db.commit()
        with pytest.raises(v.BranchNotFoundError):
            m.add_link(tenant, m.MEMBERS, branch["id"], client_id)
        with pytest.raises(ValueError):
            m.add_link(tenant, "owners", branch["id"], client_id)

    def test_deleted_client_not_listed(self, world):
        from vessel_engine.db import _db, _p
        tenant, client_id = world
        branch = bdb.create_branch(tenant, "Ranai Karate")
        m.add_link(tenant, m.MEMBERS, branch["id"], client_id)
        db = _db(tenant)
        db.execute(f"UPDATE {_p(tenant)}_clients SET deleted_at = CURRENT_TIMESTAMP WHERE id = ?", (client_id,))
        db.commit()
        assert m.clients_of(tenant, m.MEMBERS, branch["id"]) == []

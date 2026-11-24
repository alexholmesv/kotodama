"""Promotions CRUD and redemption reads against a real provisioned vessel database."""
import uuid

import pytest

from vessel_engine.modules.promotions import db as pdb
from vessel_engine.modules.promotions.validation import PromotionError, PromotionNotFoundError


@pytest.fixture()
def world(provisioned_vessel, flask_app):
    """(tenant, client_id) inside an app context."""
    from vessel_engine.db import create_client
    tenant = provisioned_vessel[0]
    with flask_app.app_context():
        yield tenant, create_client(tenant, full_name="Aya Sato", email=f"{uuid.uuid4().hex[:8]}@test.local")


def _record_redemption(tenant, promotion, client_id, cost=None):
    from vessel_engine.db import _db, _p
    db = _db(tenant)
    db.execute(f"INSERT INTO {_p(tenant)}_promotion_redemptions (id, promotion_id, client_id, title, badge, icon, cost) "
               f"VALUES (?, ?, ?, ?, ?, ?, ?)", (str(uuid.uuid4()), promotion["id"], client_id, promotion["title"],
                                                  promotion["badge"], promotion["icon"], cost or promotion["cost"]))
    db.commit()


class TestPromotions:
    def test_create_stores_validated_values_with_defaults(self, world):
        tenant, _ = world
        promotion = pdb.create_promotion(tenant, "  Ticket discount ", "10% OFF", "50")
        assert (promotion["title"], promotion["badge"], promotion["cost"]) == ("Ticket discount", "10% OFF", 50)
        assert (promotion["icon"], promotion["limit_type"], promotion["stock"], promotion["active"]) == ("ticket", "once", None, 1)
        assert promotion["redeemed_count"] == 0

    def test_create_rejects_bad_input_and_stores_nothing(self, world):
        tenant, _ = world
        with pytest.raises(PromotionError):
            pdb.create_promotion(tenant, "Free drink", "", 10)
        with pytest.raises(PromotionError):
            pdb.create_promotion(tenant, "Free drink", "DRINK", 0)
        assert pdb.list_promotions(tenant) == []

    def test_list_is_cheapest_first_and_can_hide_inactive(self, world):
        tenant, _ = world
        dear = pdb.create_promotion(tenant, "Bring a friend", "FRIEND FREE", 100)
        cheap = pdb.create_promotion(tenant, "Sticker", "STICKER", 5)
        pdb.set_active(tenant, dear["id"], False)
        assert [p["id"] for p in pdb.list_promotions(tenant)] == [cheap["id"], dear["id"]]
        assert [p["id"] for p in pdb.list_promotions(tenant, active_only=True)] == [cheap["id"]]

    def test_update_changes_only_the_given_fields_and_validates(self, world):
        tenant, _ = world
        promotion = pdb.create_promotion(tenant, "Old", "OLD", 10)
        updated = pdb.update_promotion(tenant, promotion["id"], title="New", cost="20", stock="5", limit_type="repeat")
        assert (updated["title"], updated["badge"], updated["cost"], updated["stock"], updated["limit_type"]) == \
            ("New", "OLD", 20, 5, "repeat")
        with pytest.raises(PromotionError):
            pdb.update_promotion(tenant, promotion["id"], cost=-1)
        with pytest.raises(PromotionError):
            pdb.update_promotion(tenant, promotion["id"], active=0)  # only set_active changes visibility
        assert pdb.get_promotion(tenant, promotion["id"])["cost"] == 20

    def test_unknown_promotion_is_not_found(self, world):
        tenant, _ = world
        for call in (lambda: pdb.get_promotion(tenant, "nope"), lambda: pdb.update_promotion(tenant, "nope", title="x"),
                     lambda: pdb.set_active(tenant, "nope", True), lambda: pdb.delete_promotion(tenant, "nope")):
            with pytest.raises(PromotionNotFoundError):
                call()

    def test_delete_keeps_the_redemption_history(self, world):
        tenant, client_id = world
        promotion = pdb.create_promotion(tenant, "Ticket discount", "10% OFF", 50)
        _record_redemption(tenant, promotion, client_id)
        pdb.delete_promotion(tenant, promotion["id"])
        assert pdb.list_promotions(tenant) == []
        rows = pdb.list_redemptions(tenant)
        assert [(r["title"], r["badge"], r["cost"], r["student_name"]) for r in rows] == \
            [("Ticket discount", "10% OFF", 50, "Aya Sato")]


class TestRedemptionReads:
    def test_counts_overall_and_per_student(self, world):
        tenant, client_id = world
        promotion = pdb.create_promotion(tenant, "Bring a friend", "FRIEND FREE", 30, limit_type="repeat")
        _record_redemption(tenant, promotion, client_id)
        _record_redemption(tenant, promotion, client_id)
        assert pdb.redemption_count(tenant, promotion["id"]) == 2
        assert pdb.redemption_count(tenant, promotion["id"], client_id) == 2
        assert pdb.redemption_count(tenant, promotion["id"], "someone-else") == 0
        assert pdb.get_promotion(tenant, promotion["id"])["redeemed_count"] == 2

    def test_lifetime_points_are_balance_plus_spent(self, world):
        from vessel_engine.db import _db, _p
        tenant, client_id = world
        _db(tenant).execute(f"UPDATE {_p(tenant)}_clients SET points = 40 WHERE id = ?", (client_id,))
        _db(tenant).commit()
        promotion = pdb.create_promotion(tenant, "Sticker", "STICKER", 15)
        assert (pdb.total_spent(tenant, client_id), pdb.lifetime_points(tenant, client_id)) == (0, 40)
        _record_redemption(tenant, promotion, client_id)
        assert (pdb.total_spent(tenant, client_id), pdb.lifetime_points(tenant, client_id)) == (15, 55)

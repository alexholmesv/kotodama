"""Prize tickets: code format/uniqueness, lookup by code, mark-used (atomic), old-table migration."""
import re
import uuid

import pytest

from vessel_engine.modules.promotions import db as pdb
from vessel_engine.modules.promotions import redeem as rd
from vessel_engine.modules.promotions import validation as v
from vessel_engine.modules.promotions.config import TICKET_CODE_ALPHABET


@pytest.fixture()
def world(provisioned_vessel, flask_app):
    from vessel_engine.db import _db, _p, create_client
    tenant = provisioned_vessel[0]
    with flask_app.app_context():
        cid = create_client(tenant, full_name="Aya Sato", email=f"{uuid.uuid4().hex[:8]}@test.local")
        _db(tenant).execute(f"UPDATE {_p(tenant)}_clients SET points = 1000 WHERE id = ?", (cid,))
        _db(tenant).commit()
        yield tenant, cid


def _win(tenant, cid):
    pdb.create_promotion(tenant, "Sticker", "STICKER", 10, limit_type="repeat")
    return rd.redeem_random(tenant, cid)["ticket"]


def test_draw_returns_a_ticket_with_a_clean_code(world):
    tenant, cid = world
    ticket = _win(tenant, cid)
    assert re.fullmatch(f"[{TICKET_CODE_ALPHABET}]{{6}}", ticket["code"])
    assert (ticket["student_name"], ticket["title"], ticket["badge"], ticket["cost"], ticket["used_at"]) == \
        ("Aya Sato", "Sticker", "STICKER", 10, None)


def test_codes_are_unique_across_wins(world):
    tenant, cid = world
    pdb.create_promotion(tenant, "Sticker", "STICKER", 10, limit_type="repeat")
    codes = {rd.redeem_random(tenant, cid)["ticket"]["code"] for _ in range(30)}
    assert len(codes) == 30


def test_lookup_by_code_ignores_case_spaces_and_hyphens(world):
    tenant, cid = world
    ticket = _win(tenant, cid)
    typed = f" {ticket['code'][:3].lower()}-{ticket['code'][3:].lower()} "
    assert pdb.get_redemption_by_code(tenant, typed)["id"] == ticket["id"]
    with pytest.raises(v.RedemptionNotFoundError):
        pdb.get_redemption_by_code(tenant, "NOPE00")
    assert pdb.format_code("KQ7M2P") == "KQ7-M2P"


def test_mark_used_once_then_refuses_then_can_be_undone(world):
    tenant, cid = world
    ticket = _win(tenant, cid)
    assert pdb.set_used(tenant, ticket["id"], True, by="sm@test.local") is True
    used = pdb.get_redemption(tenant, ticket["id"])
    assert used["used_at"] and used["used_by"] == "sm@test.local"
    assert pdb.set_used(tenant, ticket["id"], True, by="other@test.local") is False   # second desk cannot cash it again
    assert pdb.get_redemption(tenant, ticket["id"])["used_by"] == "sm@test.local"
    assert pdb.set_used(tenant, ticket["id"], False) is True                          # undo a mistake
    assert pdb.get_redemption(tenant, ticket["id"])["used_at"] is None
    assert pdb.set_used(tenant, ticket["id"], False) is False


def test_unknown_ticket_is_not_found(world):
    tenant, _ = world
    with pytest.raises(v.RedemptionNotFoundError):
        pdb.set_used(tenant, "nope", True)
    with pytest.raises(v.RedemptionNotFoundError):
        pdb.get_redemption(tenant, "nope")


def test_list_redemptions_shows_code_and_used_status(world):
    tenant, cid = world
    ticket = _win(tenant, cid)
    pdb.set_used(tenant, ticket["id"], True, by="sm")
    row = pdb.list_redemptions(tenant)[0]
    assert (row["code"], bool(row["used_at"]), row["student_name"]) == (ticket["code"], True, "Aya Sato")


def test_table_created_before_tickets_gets_the_new_columns(world):
    from vessel_engine.db import _db, _p
    tenant, cid = world
    p, db = _p(tenant), _db(tenant)
    db.execute(f"DROP TABLE IF EXISTS {p}_promotion_redemptions")
    db.execute(f"""CREATE TABLE {p}_promotion_redemptions (
        id TEXT PRIMARY KEY, promotion_id TEXT NOT NULL, client_id TEXT NOT NULL, title TEXT NOT NULL,
        badge TEXT NOT NULL, icon TEXT NOT NULL, cost INTEGER NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
    db.commit()
    pdb.ensure_schema(tenant)
    columns = {row[1] for row in db.execute(f"PRAGMA table_info({p}_promotion_redemptions)").fetchall()}
    assert {"code", "used_at", "used_by"} <= columns
    assert _win(tenant, cid)["code"]

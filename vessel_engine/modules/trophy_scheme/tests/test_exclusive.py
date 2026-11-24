"""Exclusive trophies (18.4): one winner per moment, earliest wins, points each time, repeats counted, off = no-op."""
import uuid

import pytest

import vessel_engine.modules._registry as registry
from vessel_engine.modules.trophy_scheme import config as cfg
from vessel_engine.modules.trophy_scheme import exclusive as ex


@pytest.fixture()
def world(provisioned_vessel, flask_app, monkeypatch):
    """(tenant, create_student) with trophy_scheme on and the challenge + showcase tables ready."""
    from vessel_engine.db import _db, _p, create_class, create_client
    from vessel_engine.modules.challenges import run_migrations
    tenant = provisioned_vessel[0]
    monkeypatch.setattr(registry, "feature_enabled", lambda t, f: f == "trophy_scheme")
    with flask_app.app_context():
        run_migrations(tenant)
        from vessel_engine.modules.showcases.showcase_db import ensure_showcase_schema
        ensure_showcase_schema(tenant)
        from vessel_engine.modules.trophy_scheme.db import ensure_baseline
        ensure_baseline(tenant)

        def student(name="Aya"):
            email = f"{uuid.uuid4().hex[:8]}@test.local"
            return create_client(tenant, full_name=name, email=email), email

        def points(client_id):
            return _db(tenant).execute(f"SELECT points FROM {_p(tenant)}_clients WHERE id = ?",
                                       (client_id,)).fetchone()[0] or 0

        yield tenant, student, points, create_class


def _unit(tenant, create_class, name="Spring Show"):
    from vessel_engine.modules.showcases.db import create_unit, set_has_showcases
    class_id = create_class(tenant, name="Long Form", schedule_day="Saturday", schedule_time="14:00")
    set_has_showcases(tenant, class_id, True)
    return create_unit(tenant, class_id, name, "2026-03-01", "2026-04-01")["id"]


def _challenge(tenant, title="Hat scene"):
    from vessel_engine.modules.challenges.db import post_challenge
    return post_challenge(tenant, title=title, description="d", posted_by="t@test.local", posted_by_name="T",
                          points=20, class_id="")


def _respond(tenant, challenge_id, email, name="S"):
    from vessel_engine.modules.challenges.db import accept_challenge, submit_challenge_response
    assert accept_challenge(tenant, challenge_id, email, name)
    assert submit_challenge_response(tenant, challenge_id, email, name, "yes and")


def test_catalog_decisions():
    pts = {t["slug"]: t["points"] for t in cfg.EXCLUSIVES}
    assert pts == {"early_bird": 5, "first_responder": 5, "challenge_champion": 10, "front_row": 5}
    icons = [t["icon"] for t in cfg.TROPHIES + cfg.EXCLUSIVES]
    assert len(set(icons)) == len(icons), "every trophy, exclusive included, needs its own icon"
    assert not {t["slug"] for t in cfg.EXCLUSIVES} & {t["slug"] for t in cfg.TROPHIES}


def test_early_bird_goes_to_first_signup_only(world):
    from vessel_engine.modules.showcases.showcase_db import add_signup
    tenant, student, points, create_class = world
    unit = _unit(tenant, create_class)
    (a, _), (b, _) = student("A"), student("B")
    add_signup(tenant, unit, a)
    add_signup(tenant, unit, b)
    wins = ex.holders(tenant, "early_bird")
    assert [w["client_id"] for w in wins] == [a] and points(a) == 5 and points(b) == 0
    assert wins[0]["moment_label"] == "Spring Show"


def test_early_bird_again_for_the_next_showcase_and_counted(world):
    from vessel_engine.modules.showcases.showcase_db import add_signup
    tenant, student, points, create_class = world
    u1, u2 = _unit(tenant, create_class, "One"), _unit(tenant, create_class, "Two")
    a, _ = student()
    add_signup(tenant, u1, a)
    add_signup(tenant, u2, a)
    assert ex.counts_for(tenant, a) == {"early_bird": 2} and points(a) == 10


def test_withdraw_and_resign_does_not_pay_twice_or_pass_it_on(world):
    from vessel_engine.modules.showcases.showcase_db import add_signup, remove_signup
    tenant, student, points, create_class = world
    unit = _unit(tenant, create_class)
    (a, _), (b, _) = student("A"), student("B")
    add_signup(tenant, unit, a)
    remove_signup(tenant, unit, a)
    add_signup(tenant, unit, b)          # A already took the slot; B is not "first ever"
    add_signup(tenant, unit, a)
    assert [w["client_id"] for w in ex.holders(tenant, "early_bird")] == [a] and points(a) == 5 and points(b) == 0


def test_first_responder_is_first_response_per_challenge(world):
    tenant, student, points, _ = world
    (a, ea), (b, eb) = student("A"), student("B")
    c1, c2 = _challenge(tenant, "One"), _challenge(tenant, "Two")
    _respond(tenant, c1, ea)
    _respond(tenant, c1, eb)
    _respond(tenant, c2, eb)
    by_moment = {w["moment_key"]: w["client_id"] for w in ex.holders(tenant, "first_responder")}
    assert by_moment == {c1: a, c2: b}
    assert {w['client_id']: w['points_awarded'] for w in ex.holders(tenant, 'first_responder')} == {a: 5, b: 5}


def test_challenge_champion_most_votes_earliest_response_wins_ties(world):
    from vessel_engine.db import _db, _p
    from vessel_engine.modules.challenges import voting
    tenant, student, points, _ = world
    (a, ea), (b, eb), (c, ec) = student("A"), student("B"), student("C")
    ch = _challenge(tenant)
    for email in (ea, eb, ec):
        _respond(tenant, ch, email)
    db, p = _db(tenant), _p(tenant)
    db.execute(f"UPDATE {p}_challenge_responses SET created_at = '2026-01-01 10:00:05' WHERE student_email = ?", (eb,))
    db.execute(f"UPDATE {p}_challenge_responses SET created_at = '2026-01-01 10:00:09' WHERE student_email = ?", (ea,))
    db.commit()
    from vessel_engine.modules.challenges.db import rate_challenge_response
    for voter, target in ((ea, eb), (eb, ea)):   # A and B each get one favorite: a tie; C gets none
        rid = db.execute(f"SELECT id FROM {p}_challenge_responses WHERE student_email = ?", (target,)).fetchone()[0]
        assert rate_challenge_response(tenant, ch, voter, rid, True)
    result = voting.resolve(tenant, ch, force=True)
    assert {w["email"] for w in result["winners"]} == {ea, eb}           # co-winners keep the challenge points
    champs = ex.holders(tenant, "challenge_champion")
    assert [w["client_id"] for w in champs] == [b] and champs[0]["points_awarded"] == 10   # earlier responder


def test_off_when_module_disabled(world, monkeypatch):
    from vessel_engine.modules.showcases.showcase_db import add_signup
    tenant, student, points, create_class = world
    monkeypatch.setattr(registry, "feature_enabled", lambda t, f: False)
    unit = _unit(tenant, create_class)
    a, _ = student()
    add_signup(tenant, unit, a)
    assert ex.holders(tenant) == [] and points(a) == 0


def test_a_failure_never_breaks_the_signup(world, monkeypatch):
    from vessel_engine.modules.showcases.showcase_db import add_signup
    tenant, student, _, create_class = world
    monkeypatch.setattr(ex, "award_exclusive", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    unit = _unit(tenant, create_class)
    a, _ = student()
    assert add_signup(tenant, unit, a) is True

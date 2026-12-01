"""Exclusive trophies: one winner per moment, awarded again for each new showcase / challenge / session (18.4).

`{p}_exclusive_trophies` has UNIQUE(slug, moment_key), so "one winner" is atomic: the points are paid only when
the INSERT OR IGNORE really created the row. Everything is a no-op unless the trophy_scheme module is on, and
nothing here ever raises into the action (sign-up, response, vote resolution) that triggered it.
"""
import logging
import uuid

from database import fetch_all, fetch_one
import vessel_engine.modules._registry as registry
from vessel_engine.db._helpers import _db, _p
from vessel_engine.modules.trophy_scheme.config import EXCLUSIVE_BY_SLUG, MODULE_ID
from vessel_engine.test_accounts import client_is_configured_test

log = logging.getLogger(__name__)


def ensure_exclusive_schema(tenant: dict) -> None:
    p, db = _p(tenant), _db(tenant)
    db.execute(f"""CREATE TABLE IF NOT EXISTS {p}_exclusive_trophies (
        id TEXT PRIMARY KEY, slug TEXT NOT NULL, moment_key TEXT NOT NULL, moment_label TEXT NOT NULL DEFAULT '',
        client_id TEXT NOT NULL, points_awarded INTEGER NOT NULL DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, UNIQUE (slug, moment_key))""")
    db.commit()


def award_exclusive(tenant: dict, slug: str, moment_key: str, client_id: str, moment_label: str = "") -> dict | None:
    """Give `client_id` the exclusive for this moment unless someone already holds it. Returns the win or None.

    Registered test accounts (TEST_ACCOUNT_EMAILS) never win: they must not use up a real student's slot."""
    if client_is_configured_test(tenant, client_id):
        return None
    trophy = EXCLUSIVE_BY_SLUG[slug]
    ensure_exclusive_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    win_id = str(uuid.uuid4())
    cur = db.execute(f"INSERT OR IGNORE INTO {p}_exclusive_trophies "
                     f"(id, slug, moment_key, moment_label, client_id, points_awarded) VALUES (?, ?, ?, ?, ?, ?)",
                     (win_id, slug, str(moment_key), moment_label, client_id, trophy["points"]))
    if cur.rowcount != 1:
        db.commit()
        return None
    if trophy["points"]:
        db.execute(f"UPDATE {p}_clients SET points = COALESCE(points, 0) + ? WHERE id = ?",
                   (trophy["points"], client_id))
    db.commit()
    try:  # points raise lifetime points, which can unlock a milestone trophy
        from vessel_engine.modules.trophy_scheme.service import award_trophies
        award_trophies(tenant, client_id)
    except Exception:  # noqa: BLE001
        log.exception("trophy_scheme: milestone check failed after exclusive %s", slug)
    return {"id": win_id, "slug": slug, "name": trophy["name"], "icon": trophy["icon"], "points": trophy["points"],
            "moment_key": str(moment_key), "client_id": client_id}


def holders(tenant: dict, slug: str | None = None) -> list[dict]:
    """Every exclusive win, newest first: [{slug, moment_key, moment_label, client_id, full_name, created_at}]."""
    ensure_exclusive_schema(tenant)
    p = _p(tenant)
    where, args = ("WHERE x.slug = ?", (slug,)) if slug else ("", ())
    return fetch_all(
        f"SELECT x.slug, x.moment_key, x.moment_label, x.client_id, x.points_awarded, x.created_at, c.full_name "
        f"FROM {p}_exclusive_trophies x LEFT JOIN {p}_clients c ON c.id = x.client_id {where} "
        f"ORDER BY x.created_at DESC, x.rowid DESC", args, db=_db(tenant))


def counts_for(tenant: dict, client_id: str) -> dict[str, int]:
    """{slug: times this student has won it}."""
    ensure_exclusive_schema(tenant)
    rows = fetch_all(f"SELECT slug, COUNT(*) AS n FROM {_p(tenant)}_exclusive_trophies WHERE client_id = ? "
                     f"GROUP BY slug", (client_id,), db=_db(tenant))
    return {r["slug"]: r["n"] for r in rows}


def _safely(name):
    def wrap(fn):
        def inner(tenant, *a, **k):
            try:
                if not registry.feature_enabled(tenant, MODULE_ID):
                    return None
                return fn(tenant, *a, **k)
            except Exception:  # noqa: BLE001
                log.exception("trophy_scheme: %s failed", name)
                return None
        inner.__name__ = fn.__name__
        inner.__doc__ = fn.__doc__
        return inner
    return wrap


def _client_id_for_email(tenant: dict, email: str) -> str | None:
    row = fetch_one(f"SELECT id FROM {_p(tenant)}_clients WHERE email = ?", (email,), db=_db(tenant))
    return row["id"] if row else None


@_safely("early bird")
def on_showcase_signup(tenant: dict, unit_id: str, client_id: str) -> dict | None:
    """Early Bird: the earliest sign-up for a showcase unit wins it, only if that is this student."""
    first = fetch_one(f"SELECT client_id FROM {_p(tenant)}_showcase_signups WHERE unit_id = ? "
                      f"ORDER BY created_at, rowid LIMIT 1", (unit_id,), db=_db(tenant))
    if not first or first["client_id"] != client_id:
        return None
    unit = fetch_one(f"SELECT name FROM {_p(tenant)}_showcase_units WHERE id = ?", (unit_id,), db=_db(tenant))
    return award_exclusive(tenant, "early_bird", unit_id, client_id, (unit or {}).get("name", ""))


@_safely("first responder")
def on_challenge_response(tenant: dict, challenge_id: str, student_email: str) -> dict | None:
    """First Responder: the earliest response to a challenge wins it, only if that is this student."""
    p, db = _p(tenant), _db(tenant)
    first = fetch_one(f"SELECT student_email FROM {p}_challenge_responses WHERE challenge_id = ? "
                      f"ORDER BY created_at, rowid LIMIT 1", (challenge_id,), db=db)
    if not first or first["student_email"] != student_email:
        return None
    client_id = _client_id_for_email(tenant, student_email)
    if not client_id:
        return None
    ch = fetch_one(f"SELECT title FROM {p}_challenges WHERE id = ?", (challenge_id,), db=db)
    return award_exclusive(tenant, "first_responder", challenge_id, client_id, (ch or {}).get("title", ""))


@_safely("challenge champion")
def on_challenge_resolved(tenant: dict, challenge_id: str, winner_emails: list[str]) -> dict | None:
    """Challenge Champion: among the top-voted students, the one who responded first wins it (ties by earliest)."""
    if not winner_emails:
        return None
    p, db = _p(tenant), _db(tenant)
    marks = ",".join("?" * len(winner_emails))
    first = fetch_one(f"SELECT student_email FROM {p}_challenge_responses WHERE challenge_id = ? "
                      f"AND student_email IN ({marks}) ORDER BY created_at, rowid LIMIT 1",
                      (challenge_id, *winner_emails), db=db)
    client_id = _client_id_for_email(tenant, (first or {}).get("student_email", winner_emails[0]))
    if not client_id:
        return None
    ch = fetch_one(f"SELECT title FROM {p}_challenges WHERE id = ?", (challenge_id,), db=db)
    return award_exclusive(tenant, "challenge_champion", challenge_id, client_id, (ch or {}).get("title", ""))


@_safely("front row")
def on_self_checkin(tenant: dict, client_id: str, class_id: str, day: str, class_name: str = "") -> dict | None:
    """Front Row: the class's earliest self check-in of the day wins it, only if that is this student.
    Walk-ins (not enrolled) and registered test accounts never hold the place."""
    p = _p(tenant)
    rows = fetch_all(f"SELECT s.client_id FROM {p}_self_checkins s JOIN {p}_enrollments e "
                     f"ON e.client_id = s.client_id AND e.class_id = s.class_id "
                     f"WHERE s.class_id = ? AND s.session_date = ? ORDER BY s.checked_in_at, s.rowid",
                     (class_id, day), db=_db(tenant))
    first = next((r["client_id"] for r in rows if not client_is_configured_test(tenant, r["client_id"])), None)
    if first != client_id:
        return None
    return award_exclusive(tenant, "front_row", f"{class_id}:{day}", client_id, f"{class_name} \u00b7 {day}".strip(" \u00b7"))

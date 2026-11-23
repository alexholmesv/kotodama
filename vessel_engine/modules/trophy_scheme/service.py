"""Award trophies and their points, once each (Phase 18.3).

`INSERT OR IGNORE` on the trophies table's UNIQUE(client_email, slug) is what makes "once" atomic:
the points are added only when that insert really created a row, so a repeated or concurrent call
can never pay twice. Trophies are never taken back.
"""
import uuid

from database import fetch_all, fetch_one
from vessel_engine.db._helpers import _db, _p
from vessel_engine.modules.trophy_scheme.config import TROPHIES
from vessel_engine.modules.trophy_scheme.db import baseline_slugs, ensure_baseline, ensure_schema
from vessel_engine.modules.trophy_scheme.metrics import student_metrics

MAX_PASSES = 3   # trophy points raise lifetime points, which can unlock a milestone trophy in the same call


def award_trophies(tenant: dict, client_id: str, today: str | None = None) -> list[dict]:
    """Give a student every catalog trophy they now qualify for (and not yet hold or baselined).

    Returns:
        The newly awarded trophies as [{id, slug, name, description, icon, points}] (empty if none).
    """
    ensure_schema(tenant)
    ensure_baseline(tenant, today)
    p, db = _p(tenant), _db(tenant)
    client = fetch_one(f"SELECT id, email FROM {p}_clients WHERE id = ?", (client_id,), db=db)
    if not client or not client["email"]:
        return []
    email = client["email"]
    skip = baseline_slugs(tenant, client_id) | {
        r["slug"] for r in fetch_all(f"SELECT slug FROM {p}_trophies WHERE client_email = ?", (email,), db=db)}
    newly: list[dict] = []
    for _ in range(MAX_PASSES):
        metrics = student_metrics(tenant, client_id, today)
        fresh = [t for t in TROPHIES if t["slug"] not in skip and metrics[t["metric"]] >= t["target"]]
        if not fresh:
            break
        gave_points = False
        for trophy in fresh:
            skip.add(trophy["slug"])
            trophy_id = str(uuid.uuid4())
            cur = db.execute(
                f"INSERT OR IGNORE INTO {p}_trophies (id, client_email, slug, name, description, icon, points_awarded) "
                f"VALUES (?, ?, ?, ?, ?, ?, ?)",
                (trophy_id, email, trophy["slug"], trophy["name"], trophy["description"], trophy["icon"],
                 trophy["points"]))
            if cur.rowcount != 1:
                continue
            if trophy["points"]:
                db.execute(f"UPDATE {p}_clients SET points = COALESCE(points, 0) + ? WHERE id = ?",
                           (trophy["points"], client_id))
                gave_points = True
            newly.append({"id": trophy_id, "slug": trophy["slug"], "name": trophy["name"],
                          "description": trophy["description"], "icon": trophy["icon"], "points": trophy["points"]})
        db.commit()
        if not gave_points:
            break
    return newly

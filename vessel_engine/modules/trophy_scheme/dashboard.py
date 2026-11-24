"""What a student sees in their Trophies section (Phase 18.5): earned, "up for grabs", and who took the exclusives.

Pure read model. "Up for grabs" = 3 random picks from the unearned trophies the student is closest to earning,
plus any exclusive whose moment is still open (an open showcase nobody signed up for, a live challenge nobody
answered yet...). Exclusives are only offered while available. Each pick carries its trigger and progress.
"""
import random
from datetime import datetime, timezone

from database import fetch_all
from vessel_engine.db._helpers import _db, _p, _table_exists
from vessel_engine.modules.trophy_scheme.config import EXCLUSIVES, TROPHIES
from vessel_engine.modules.trophy_scheme.db import baseline_slugs, ensure_baseline
from vessel_engine.modules.trophy_scheme.i18n import tr
from vessel_engine.modules.trophy_scheme.exclusive import counts_for, ensure_exclusive_schema, holders
from vessel_engine.modules.trophy_scheme.metrics import student_metrics

PICKS = 3          # how many cards "up for grabs" shows
CLOSEST_POOL = 6   # random picks are drawn from this many closest-to-earning open trophies


def open_moments(tenant: dict, slug: str, today: str | None = None) -> list[str]:
    """Labels of the moments an exclusive can still be won in right now ([] = not available)."""
    ensure_exclusive_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    day = today or datetime.now(timezone.utc).date().isoformat()
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    taken = {r["moment_key"] for r in fetch_all(
        f"SELECT moment_key FROM {p}_exclusive_trophies WHERE slug = ?", (slug,), db=db)}
    if slug == "early_bird" and _table_exists(db, f"{p}_showcase_units") and _table_exists(db, f"{p}_showcase_signups"):
        rows = fetch_all(
            f"SELECT u.id, u.name FROM {p}_showcase_units u "
            f"LEFT JOIN {p}_showcases s ON s.unit_id = u.id "
            f"WHERE u.end_date >= ? AND COALESCE(s.signups_closed, 0) = 0 "
            f"AND NOT EXISTS (SELECT 1 FROM {p}_showcase_signups g WHERE g.unit_id = u.id)", (day,), db=db)
        return [r["name"] for r in rows if r["id"] not in taken]
    if slug in ("first_responder", "challenge_champion") and _table_exists(db, f"{p}_challenges"):
        if slug == "first_responder":
            rows = fetch_all(
                f"SELECT c.id, c.title FROM {p}_challenges c WHERE c.is_resolved = 0 AND c.expires_at > ? "
                f"AND NOT EXISTS (SELECT 1 FROM {p}_challenge_responses r WHERE r.challenge_id = c.id)", (now,), db=db)
        else:
            rows = fetch_all(f"SELECT c.id, c.title FROM {p}_challenges c WHERE c.is_resolved = 0", db=db)
        return [r["title"] for r in rows if r["id"] not in taken]
    if slug == "front_row":
        return _front_row_moments(tenant, taken)
    return []


def _front_row_moments(tenant: dict, taken: set) -> list[str]:
    """Names of classes whose self check-in is open right now and whose Front Row nobody has taken yet."""
    try:
        from vessel_engine.modules import _registry
        if not _registry.feature_enabled(tenant, "self_checkin"):
            return []
        from vessel_engine.modules.class_tracker.session_dates import is_real_session
        from vessel_engine.modules.self_checkin import service as sc
        local = sc.now_local()
        day = local.date().isoformat()
        out = []
        for c in fetch_all(f"SELECT * FROM {_p(tenant)}_classes", db=_db(tenant)):
            if c.get("deleted_at"):
                continue
            w = sc.window(c["schedule_time"], day)
            if w and w[0] <= local <= w[1] and f"{c['id']}:{day}" not in taken and is_real_session(tenant, c["id"], day):
                out.append(c["name"])
        return out
    except Exception:  # noqa: BLE001 - a missing table or module just means nothing is up for grabs
        return []


def _progress(trophy: dict, metrics: dict) -> dict:
    need = max(int(trophy["target"]), 1)
    have = min(int(metrics.get(trophy["metric"], 0)), need)
    return {"have": have, "need": need, "ratio": have / need}


def student_trophies(tenant: dict, client_id: str, today: str | None = None, rng: random.Random | None = None) -> dict:
    """Everything the Trophies section needs for one student.

    Returns:
        {earned: [...], up_for_grabs: [...], taken: [...]}; every item has slug, name, description, icon, points.
        earned items add `count` (exclusives: how many times won) and `kind`; up_for_grabs items add `trigger`
        (the description) and `progress` {have, need} for open trophies or `moments` for exclusives.
    """
    rng = rng or random.Random()
    ensure_baseline(tenant, today)
    ensure_exclusive_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    email = (fetch_all(f"SELECT email FROM {p}_clients WHERE id = ?", (client_id,), db=db) or [{}])[0].get("email") or ""
    rows = fetch_all(f"SELECT slug, name, description, icon, points_awarded, awarded_at FROM {p}_trophies "
                     f"WHERE client_email = ? ORDER BY awarded_at DESC", (email,), db=db)
    earned = [{"slug": r["slug"], "name": tr(r["name"]), "description": tr(r["description"]), "icon": r["icon"],
               "points": r["points_awarded"], "count": 1, "kind": "open"} for r in rows]
    counts = counts_for(tenant, client_id)
    for x in EXCLUSIVES:
        if counts.get(x["slug"]):
            earned.append({"slug": x["slug"], "name": tr(x["name"]), "description": tr(x["description"]), "icon": x["icon"],
                           "points": x["points"], "count": counts[x["slug"]], "kind": "exclusive"})
    have_slugs = {r["slug"] for r in rows} | baseline_slugs(tenant, client_id)
    metrics = student_metrics(tenant, client_id, today)
    candidates = []
    for t in TROPHIES:
        if t["slug"] in have_slugs:
            continue
        prog = _progress(t, metrics)
        candidates.append({"slug": t["slug"], "name": tr(t["name"]), "trigger": tr(t["description"]), "icon": t["icon"],
                           "points": t["points"], "kind": "open",
                           "progress": {"have": prog["have"], "need": prog["need"]}, "_ratio": prog["ratio"]})
    candidates.sort(key=lambda c: -c["_ratio"])
    pool = candidates[:CLOSEST_POOL]
    for x in EXCLUSIVES:
        moments = open_moments(tenant, x["slug"], today)
        if moments:
            pool.append({"slug": x["slug"], "name": tr(x["name"]), "trigger": tr(x["description"]), "icon": x["icon"],
                         "points": x["points"], "kind": "exclusive", "moments": moments[:3]})
    picks = rng.sample(pool, min(PICKS, len(pool)))
    for c in picks:
        c.pop("_ratio", None)
    taken = [{"slug": h["slug"], "name": tr(next(x["name"] for x in EXCLUSIVES if x["slug"] == h["slug"])),
              "icon": next(x["icon"] for x in EXCLUSIVES if x["slug"] == h["slug"]),
              "moment": h["moment_label"], "holder": h["full_name"] or "", "when": h["created_at"]}
             for h in holders(tenant)[:6]]
    return {"earned": earned, "up_for_grabs": picks, "taken": taken}

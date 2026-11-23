"""Schema and the one-time baseline for the trophy scheme (additive, idempotent)."""
from datetime import datetime, timezone

from database import fetch_all, fetch_one
from vessel_engine.db._helpers import _db, _p
from vessel_engine.db.bigyes.trophies import _ensure_trophy_schema

BASELINED_KEY = "baselined_at"


def ensure_schema(tenant: dict) -> None:
    """Make sure the trophies table (+ its points_awarded column), the baseline and state tables exist."""
    _ensure_trophy_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    columns = {r["name"] for r in db.execute(f"PRAGMA table_info({p}_trophies)")}
    if "points_awarded" not in columns:
        db.execute(f"ALTER TABLE {p}_trophies ADD COLUMN points_awarded INTEGER NOT NULL DEFAULT 0")
    db.execute(f"CREATE TABLE IF NOT EXISTS {p}_trophy_baseline "
               f"(client_id TEXT NOT NULL, slug TEXT NOT NULL, PRIMARY KEY (client_id, slug))")
    db.execute(f"CREATE TABLE IF NOT EXISTS {p}_trophy_scheme_state (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    db.commit()


def baseline_slugs(tenant: dict, client_id: str) -> set[str]:
    """Trophies this student already qualified for before the scheme started (never awarded, no backfill)."""
    rows = fetch_all(f"SELECT slug FROM {_p(tenant)}_trophy_baseline WHERE client_id = ?", (client_id,), db=_db(tenant))
    return {r["slug"] for r in rows}


def is_baselined(tenant: dict) -> bool:
    row = fetch_one(f"SELECT value FROM {_p(tenant)}_trophy_scheme_state WHERE key = ?", (BASELINED_KEY,),
                    db=_db(tenant))
    return row is not None


def ensure_baseline(tenant: dict, today: str | None = None) -> int:
    """Run once per vessel: record everything each current student already qualifies for.

    Alex's rule (2026-11-20): new trophies are awarded from now on only, with no backfill.
    So at first use every existing student's already-met trophies are recorded here and skipped
    by the awarding code; progress made after this moment is what earns trophies and points.
    Returns the number of students baselined (0 when it had already run).
    """
    ensure_schema(tenant)
    if is_baselined(tenant):
        return 0
    from vessel_engine.modules.trophy_scheme.config import TROPHIES
    from vessel_engine.modules.trophy_scheme.metrics import student_metrics
    p, db = _p(tenant), _db(tenant)
    clients = fetch_all(f"SELECT id FROM {p}_clients", db=db)
    for client in clients:
        metrics = student_metrics(tenant, client["id"], today)
        for trophy in TROPHIES:
            if metrics[trophy["metric"]] >= trophy["target"]:
                db.execute(f"INSERT OR IGNORE INTO {p}_trophy_baseline (client_id, slug) VALUES (?, ?)",
                           (client["id"], trophy["slug"]))
    db.execute(f"INSERT OR IGNORE INTO {p}_trophy_scheme_state (key, value) VALUES (?, ?)",
               (BASELINED_KEY, datetime.now(timezone.utc).isoformat()))
    db.commit()
    return len(clients)

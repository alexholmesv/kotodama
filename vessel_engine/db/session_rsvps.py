"""vessel_engine/db/session_rsvps.py — read side of externally synced class sessions.

Sessions synced from an outside source (Improvazilla: Meetup, see
scripts/scrape_improvazilla.py) carry rsvp_count / rsvp_limit / synced_at columns.
Those columns only exist after a first sync, so every helper here checks for them
and returns an empty result on vessels that never synced — callers need no guard.
"""
from database import fetch_all, fetch_one
from vessel_engine.db._helpers import _db, _p, _table_exists


def _has_rsvp_cols(tenant: dict) -> bool:
    """True when {prefix}_class_sessions exists and has the synced columns."""
    p, db = _p(tenant), _db(tenant)
    if not _table_exists(db, f"{p}_class_sessions"):
        return False
    cols = {r["name"] for r in db.execute(f"PRAGMA table_info({p}_class_sessions)")}
    return {"rsvp_count", "rsvp_limit", "synced_at"} <= cols


def confirmation(rsvp, minimum) -> dict | None:
    """Progress toward a class's minimum sign-ups, or None when no minimum applies.

    Returns {"min", "rsvp", "pct" (0-100, capped), "confirmed"}. A class runs only when
    `rsvp >= minimum`; below that it is "confirmation pending".
    """
    if not minimum:
        return None
    count = int(rsvp or 0)
    return {"min": int(minimum), "rsvp": count,
            "pct": min(100, round(100 * count / int(minimum))), "confirmed": count >= int(minimum)}


def get_session_rsvps(tenant: dict, start_iso: str, end_iso: str) -> dict:
    """Map (class_id, 'YYYY-MM-DD') -> {rsvp, limit, status, url} for synced sessions in range."""
    if not _has_rsvp_cols(tenant):
        return {}
    p, db = _p(tenant), _db(tenant)
    rows = fetch_all(
        f"SELECT class_id, session_date, status, rsvp_count, rsvp_limit, external_url "
        f"FROM {p}_class_sessions WHERE external_id IS NOT NULL "
        f"AND session_date BETWEEN ? AND ?", (start_iso, end_iso), db=db)
    return {(r["class_id"], r["session_date"]): {
        "rsvp": r["rsvp_count"], "limit": r["rsvp_limit"],
        "status": r["status"], "url": r["external_url"]} for r in rows}


def get_next_sessions(tenant: dict, today_iso: str) -> dict:
    """Map class_id -> next non-cancelled synced session on/after today."""
    if not _has_rsvp_cols(tenant):
        return {}
    p, db = _p(tenant), _db(tenant)
    rows = fetch_all(
        f"SELECT class_id, session_date, rsvp_count, rsvp_limit FROM {p}_class_sessions "
        f"WHERE external_id IS NOT NULL AND status != 'cancelled' AND session_date >= ? "
        f"ORDER BY session_date", (today_iso,), db=db)
    out: dict = {}
    for r in rows:
        out.setdefault(r["class_id"], {"date": r["session_date"],
                                       "rsvp": r["rsvp_count"], "limit": r["rsvp_limit"]})
    return out


def get_sessions_by_class(tenant: dict, today_iso: str, past: int = 6) -> dict:
    """Map class_id -> its sessions: every upcoming one plus the last `past` (oldest first).

    Each: {date, status, rsvp, limit, upcoming}. One class (e.g. a weekly workshop) owns many
    sessions; this is what the classes list shows under the class. Returns {} without the table.
    """
    if not _has_rsvp_cols(tenant):
        return {}
    p, db = _p(tenant), _db(tenant)
    rows = fetch_all(
        f"SELECT class_id, session_date, status, rsvp_count, rsvp_limit FROM {p}_class_sessions "
        f"ORDER BY session_date", db=db)
    grouped: dict = {}
    for r in rows:
        grouped.setdefault(r["class_id"], []).append({
            "date": r["session_date"], "status": r["status"] or "scheduled",
            "rsvp": r["rsvp_count"], "limit": r["rsvp_limit"],
            "upcoming": r["session_date"] >= today_iso})
    out: dict = {}
    for cid, items in grouped.items():
        before = [i for i in items if not i["upcoming"]][-past:]
        out[cid] = before + [i for i in items if i["upcoming"]]
    return out


def get_last_sync(tenant: dict) -> str | None:
    """ISO timestamp (UTC) of the most recent sync, or None if never synced."""
    if not _has_rsvp_cols(tenant):
        return None
    p, db = _p(tenant), _db(tenant)
    row = fetch_one(f"SELECT MAX(synced_at) AS t FROM {p}_class_sessions", db=db)
    return row["t"] if row else None


def get_calendar_sessions(tenant: dict, start_iso: str, end_iso: str) -> list[dict]:
    """Every class session row in [start, end] for the dashboard calendar (any source).

    Returns [] when the sessions table does not exist yet.
    """
    p, db = _p(tenant), _db(tenant)
    try:
        has_rsvp = _has_rsvp_cols(tenant)
        cols = "class_id, session_date, status" + (", rsvp_count, rsvp_limit" if has_rsvp else "")
        rows = fetch_all(f"SELECT {cols} FROM {p}_class_sessions WHERE session_date BETWEEN ? AND ? "
                         f"ORDER BY session_date", (start_iso, end_iso), db=db)
    except Exception:
        return []
    return [{"class_id": r["class_id"], "date": r["session_date"], "status": r["status"],
             "rsvp": r["rsvp_count"] if has_rsvp else None,
             "limit": r["rsvp_limit"] if has_rsvp else None} for r in rows]

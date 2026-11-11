"""
Sync Improvazilla classes, sessions and RSVP counts from the Meetup group
"The Improvazilla Improv Dojo" (tcs-in-the-moment-improv-program) into the
Improvazilla vessel database.

Same shape as scripts/scrape_bigyes.py (and wired through the same
POST /api/backstage/sync-classes endpoint), different source: Meetup embeds the
whole event list as Apollo state inside the page's __NEXT_DATA__ JSON, so there
is no HTML scraping — we read that JSON.

Model:
  - Every Meetup event with the same title is ONE class (a weekly series).
    One row in {p}_classes, one row per date in {p}_class_sessions.
  - Each session stores the Meetup attendee count (rsvp_count), the ticket
    limit (rsvp_limit), the Meetup URL and when it was last synced.
  - Events that look like shows (SHOW_TITLE_PATTERN) go to {p}_shows instead,
    but only when the shows module has created that table; otherwise skipped.

Usage:  python scripts/scrape_improvazilla.py [--dry-run]
Requires: requests (python-dotenv via scrape_bigyes helpers)
"""
import argparse
import json
import re
import sys
import uuid
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scrape_bigyes import _db, _ensure_soft_delete_cols, _prefix  # noqa: E402
from vessel_engine.db import meetup_attendees  # noqa: E402

GROUP_URL = "https://www.meetup.com/tcs-in-the-moment-improv-program/events/"
HEADERS = {"User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                          "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")}
# ASSUMPTION (flag to owner): an event is a show, not a class, when its title matches this.
SHOW_TITLE_PATTERN = re.compile(r"\bshows?\b|table reservation", re.I)
# A class only runs when this many people have signed up (owner rule, 2026-11-09).
MIN_ATTENDEES = 6
CURRENCY = {"JPY": "¥", "USD": "$", "EUR": "€", "GBP": "£"}
# Full attendee list per event: Meetup's public GraphQL endpoint (the events page only embeds the
# first 5 RSVPs). Read anonymously, no login. Unofficial: if it breaks, the CSV import is the fallback.
GQL_URL = "https://www.meetup.com/gql2"
RSVP_PAGE_SIZE = 100
MAX_RSVP_PAGES = 10
RSVP_TIMEOUT_SECONDS = 10
RSVP_YES = "YES"
RSVP_QUERY = ("query($id: ID!, $after: String) { event(id: $id) { rsvps(first: %d, after: $after) "
              "{ pageInfo { hasNextPage endCursor } edges { node { status guestsCount "
              "member { name } } } } } }" % RSVP_PAGE_SIZE)
_NEXT_DATA = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)


# ── Parsing (pure; no network, no DB) ───────────────────────────────────────

def parse_events(html: str) -> list[dict]:
    """Extract normalised event dicts from a Meetup group events page.

    Raises:
        ValueError: when the page has no __NEXT_DATA__ blob (blocked / layout changed).
    """
    match = _NEXT_DATA.search(html or "")
    if not match:
        raise ValueError("Meetup page had no __NEXT_DATA__ data (blocked or layout changed).")
    state = json.loads(match.group(1))["props"]["pageProps"]["__APOLLO_STATE__"]

    def ref(value):
        return state.get(value["__ref"], {}) if isinstance(value, dict) and "__ref" in value else (value or {})

    members = {str(n["id"]): n.get("name") for n in state.values()
               if isinstance(n, dict) and n.get("__typename") == "Member" and n.get("id")}

    def host_name(node):
        """First event host's name (eventHosts only carries memberId), else the creator."""
        for h in node.get("eventHosts") or []:
            name = members.get(str(ref(h).get("memberId") or ""))
            if name:
                return name
        return ref(node.get("creatorMember")).get("name") or None

    def attendee_names(node, rsvp_key):
        """Best effort: member names in the event's RSVP list. Meetup often hides this from
        public pages, in which case this returns [] and the CSV import is the fallback."""
        names = []
        for edge in ((node.get(rsvp_key) or {}).get("edges") or []) if rsvp_key else []:
            n = ref(edge.get("node") if isinstance(edge, dict) else None)
            resp = str(n.get("response") or n.get("status") or "YES").upper()
            member = ref(n.get("member")) if n.get("member") else n
            name = member.get("name")
            if name and resp in ("YES", "ATTENDING", "GOING"):
                names.append(name)
        return names

    out = []
    for node in state.values():
        if not isinstance(node, dict) or node.get("__typename") != "Event" or not node.get("dateTime"):
            continue
        rsvp_key = next((k for k in node if k.startswith("rsvps")), None)
        going = (node.get("going") or {}).get("totalCount")
        if going is None and rsvp_key:
            going = (node.get(rsvp_key) or {}).get("totalCount")
        fee = node.get("feeSettings") or {}
        out.append({
            "id": str(node["id"]), "title": (node.get("title") or "").strip(),
            "url": node.get("eventUrl"), "status": node.get("status") or "ACTIVE",
            "date": node["dateTime"][:10], "time": node["dateTime"][11:16],
            "going": int(going or 0), "limit": int(node.get("maxTickets") or 0) or None,
            "fee_amount": fee.get("amount"), "fee_currency": fee.get("currency"),
            "venue": (ref(node.get("venue")).get("name") or None), "host": host_name(node),
            "description": (node.get("description") or "").strip()[:600] or None,
            "attendees": attendee_names(node, rsvp_key),
        })
    return sorted(out, key=lambda e: (e["title"], e["date"]))


def format_fee(amount, currency) -> str | None:
    """Return '¥3,000'-style text (matches how this vessel stores class fees)."""
    if amount in (None, 0, 0.0):
        return None
    symbol = CURRENCY.get(currency or "", (currency or "") + " ")
    return f"{symbol}{float(amount):,.0f}"


def series_key(title: str) -> str:
    """Normalised grouping key: same title (case/space-insensitive) = same series."""
    return re.sub(r"\s+", " ", title).strip().casefold()


def group_series(events: list[dict]) -> tuple[dict, dict]:
    """Split events into (class_series, show_series), each keyed by series_key."""
    classes, shows = {}, {}
    for event in events:
        bucket = shows if SHOW_TITLE_PATTERN.search(event["title"]) else classes
        bucket.setdefault(series_key(event["title"]), []).append(event)
    return classes, shows


# ── Database writes ─────────────────────────────────────────────────────────

def _add_col(db, table: str, col: str, ddl: str) -> None:
    if col not in {r["name"] for r in db.execute(f"PRAGMA table_info({table})")}:
        db.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")


def ensure_columns(db, p: str) -> None:
    """Additive, idempotent migration for the Meetup-sourced columns."""
    _ensure_soft_delete_cols(db, f"{p}_classes")
    # Same DDL as the class_tracker module, so whichever runs first wins harmlessly.
    db.execute(f"""CREATE TABLE IF NOT EXISTS {p}_class_sessions (
        id TEXT PRIMARY KEY, class_id TEXT NOT NULL, session_date TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'scheduled', substitute_teacher_id TEXT, room TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, UNIQUE(class_id, session_date))""")
    _add_col(db, f"{p}_classes", "external_key", "TEXT")
    _add_col(db, f"{p}_classes", "min_attendees", "INTEGER")
    for col, ddl in (("external_id", "TEXT"), ("external_url", "TEXT"), ("rsvp_count", "INTEGER"),
                     ("rsvp_limit", "INTEGER"), ("synced_at", "TIMESTAMP")):
        _add_col(db, f"{p}_class_sessions", col, ddl)
    db.execute(f"CREATE UNIQUE INDEX IF NOT EXISTS idx_{p}_sessions_ext "
               f"ON {p}_class_sessions(external_id) WHERE external_id IS NOT NULL")


def _upsert_class(db, p: str, key: str, events: list[dict], stats: dict):
    """Find-or-create the class for a series (a soft-deleted one is restored). Returns its id."""
    latest = max(events, key=lambda e: e["date"])
    row = db.execute(f"SELECT id, deleted_at FROM {p}_classes WHERE external_key = ? "
                     f"OR (external_key IS NULL AND name = ?)", (key, latest["title"])).fetchone()
    fee = format_fee(latest["fee_amount"], latest["fee_currency"])
    weekday = datetime.fromisoformat(latest["date"]).strftime("%A")
    if row and row["deleted_at"]:
        # Deleted in the app but still listed on Meetup: the sync brings it back (owner, 2026-11-09).
        db.execute(f"UPDATE {p}_classes SET deleted_at = NULL, restorable_until = NULL, is_active = 1 "
                   f"WHERE id = ?", (row["id"],))
        stats["restored_classes"] += 1
    if row:
        # Instructor / minimum only fill gaps, so manual edits in the app are never overwritten.
        db.execute(f"UPDATE {p}_classes SET external_key = ?, schedule_day = ?, schedule_time = ?, "
                   f"fee = COALESCE(?, fee), capacity = COALESCE(?, capacity), "
                   f"instructor = COALESCE(NULLIF(instructor, ''), ?), "
                   f"min_attendees = COALESCE(min_attendees, ?) WHERE id = ?",
                   (key, weekday, latest["time"], fee, latest["limit"], latest["host"],
                    MIN_ATTENDEES, row["id"]))
        stats["updated_classes"] += 1
        return row["id"]
    class_id = f"cls_{uuid.uuid4().hex[:8]}"
    db.execute(f"INSERT INTO {p}_classes (id, name, instructor, schedule_day, schedule_time, fee, "
               f"capacity, min_attendees, is_active, created_at, external_key) VALUES (?,?,?,?,?,?,?,?,1,?,?)",
               (class_id, latest["title"], latest["host"], weekday, latest["time"], fee,
                latest["limit"], MIN_ATTENDEES, datetime.utcnow().isoformat(), key))
    stats["new_classes"] += 1
    return class_id


def _upsert_sessions(db, p: str, class_id: str, events: list[dict], stats: dict, now: str) -> None:
    for ev in events:
        status = "cancelled" if ev["status"] == "CANCELLED" else "scheduled"
        row = db.execute(f"SELECT id FROM {p}_class_sessions WHERE external_id = ? "
                         f"OR (class_id = ? AND session_date = ?)", (ev["id"], class_id, ev["date"])).fetchone()
        if row:
            db.execute(f"UPDATE {p}_class_sessions SET session_date = ?, status = ?, external_id = ?, "
                       f"external_url = ?, rsvp_count = ?, rsvp_limit = ?, synced_at = ? WHERE id = ?",
                       (ev["date"], status, ev["id"], ev["url"], ev["going"], ev["limit"], now, row["id"]))
            stats["updated_sessions"] += 1
        else:
            db.execute(f"INSERT INTO {p}_class_sessions (id, class_id, session_date, status, room, "
                       f"external_id, external_url, rsvp_count, rsvp_limit, synced_at) "
                       f"VALUES (?,?,?,?,?,?,?,?,?,?)",
                       (str(uuid.uuid4()), class_id, ev["date"], status, ev["venue"], ev["id"],
                        ev["url"], ev["going"], ev["limit"], now))
            stats["new_sessions"] += 1


def _upsert_shows(db, p: str, shows: dict, stats: dict) -> None:
    """Import show events when the shows module's tables exist; otherwise just count them."""
    has_tables = db.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (f"{p}_shows",)).fetchone()
    for events in shows.values():
        if not has_tables:
            stats["skipped_shows"] += len(events)
            continue
        title = events[0]["title"]
        type_row = db.execute(f"SELECT id FROM {p}_show_types WHERE title = ?", (title,)).fetchone()
        type_id = type_row["id"] if type_row else f"st_{uuid.uuid4().hex[:8]}"
        if not type_row:
            db.execute(f"INSERT INTO {p}_show_types (id, title, description, created_at) VALUES (?,?,?,?)",
                       (type_id, title, events[0]["description"], datetime.utcnow().isoformat()))
        for ev in events:
            row = db.execute(f"SELECT id FROM {p}_shows WHERE show_type_id = ? AND date = ?",
                             (type_id, ev["date"])).fetchone()
            day = datetime.fromisoformat(ev["date"]).strftime("%A")
            cost = format_fee(ev["fee_amount"], ev["fee_currency"])
            if row:
                db.execute(f"UPDATE {p}_shows SET tickets_sold = ?, capacity = COALESCE(?, capacity) "
                           f"WHERE id = ?", (ev["going"], ev["limit"], row["id"]))
                stats["updated_shows"] += 1
            else:
                db.execute(f"INSERT INTO {p}_shows (id, title, day, time, show_type_id, date, cost, "
                           f"capacity, tickets_sold, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                           (f"sh_{uuid.uuid4().hex[:8]}", title, day, ev["time"], type_id, ev["date"],
                            cost, ev["limit"] or 0, ev["going"], datetime.utcnow().isoformat()))
                stats["new_shows"] += 1


def _record_signups(db, p: str, class_id: str, ev: dict, stats: dict) -> None:
    """Store one event's sign-ups. The full list mirrors Meetup (cancellations removed); the
    few names embedded in the page are only a fallback and never remove anyone."""
    full = ev.get("rsvps")
    names = full if full is not None else ev.get("attendees")
    if not names:
        return
    r = meetup_attendees.record_attendees(db, p, class_id, ev["date"], names, prune=full is not None)
    stats["signups_matched"] += r["matched"]
    stats["signups_unmatched"] += r["unmatched"]
    stats["signups_removed"] += r["removed"]


def sync_events_into(tenant: dict, events: list[dict]) -> dict:
    """Write parsed events into the vessel DB in one transaction. Idempotent."""
    p = _prefix(tenant)
    stats = dict.fromkeys(("new_classes", "updated_classes", "new_sessions", "updated_sessions",
                           "new_shows", "updated_shows", "skipped_shows", "restored_classes",
                           "ignored_past", "signups_matched", "signups_unmatched", "signups_removed"), 0)
    # Past events are not wanted for now (owner, 2026-11-09): only upcoming + cancelled upcoming.
    upcoming = [e for e in events if e["status"] != "PAST"]
    stats["ignored_past"] = len(events) - len(upcoming)
    class_series, show_series = group_series(upcoming)
    now = datetime.utcnow().isoformat(timespec="seconds")
    db = _db(tenant)
    try:
        ensure_columns(db, p)
        meetup_attendees.ensure_schema(db, p)
        for key, evs in class_series.items():
            class_id = _upsert_class(db, p, key, evs, stats)
            if class_id:
                _upsert_sessions(db, p, class_id, evs, stats, now)
                for ev in evs:
                    _record_signups(db, p, class_id, ev, stats)
        _upsert_shows(db, p, show_series, stats)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
    return {"ok": True, "events_found": len(events), "synced_at": now, **stats}


def fetch_event_rsvps(event_id: str, post=None) -> list[dict]:
    """Everyone going to one Meetup event: [{"name", "guests"}], guests = extra seats they booked.

    Pages through the whole list. Raises on HTTP errors or GraphQL errors so the caller can fall
    back (never returns a silently partial list).
    """
    if post is None:
        import requests
        post = requests.post
    entries, cursor = [], None
    for _ in range(MAX_RSVP_PAGES):
        resp = post(GQL_URL, json={"query": RSVP_QUERY, "variables": {"id": event_id, "after": cursor}},
                    headers=HEADERS, timeout=RSVP_TIMEOUT_SECONDS)
        resp.raise_for_status()
        payload = resp.json()
        if payload.get("errors"):
            raise ValueError(f"Meetup RSVP query failed: {payload['errors'][0].get('message')}")
        rsvps = (((payload.get("data") or {}).get("event") or {}).get("rsvps")) or {}
        for edge in rsvps.get("edges") or []:
            node = edge.get("node") or {}
            name = (node.get("member") or {}).get("name")
            if name and str(node.get("status") or RSVP_YES).upper() == RSVP_YES:
                entries.append({"name": name.strip(), "guests": int(node.get("guestsCount") or 0)})
        page = rsvps.get("pageInfo") or {}
        if not page.get("hasNextPage"):
            return entries
        cursor = page.get("endCursor")
    raise ValueError("Meetup RSVP list has too many pages to read safely.")


def attach_rsvps(events: list[dict], fetch=fetch_event_rsvps) -> int:
    """Set ev["rsvps"] (full list) on every active class event. Returns how many fetches failed.

    A failed fetch leaves ev["rsvps"] = None, so the sync keeps what it already has and falls
    back to the few names embedded in the page.
    """
    failures = 0
    for ev in events:
        if ev["status"] != "ACTIVE" or SHOW_TITLE_PATTERN.search(ev["title"]):
            continue
        try:
            ev["rsvps"] = fetch(ev["id"])
        except Exception:  # network, blocked, or Meetup changed the interface
            ev["rsvps"] = None
            failures += 1
    return failures


def fetch_html(url: str = GROUP_URL) -> str:
    import requests
    resp = requests.get(url, timeout=20, headers=HEADERS)
    resp.raise_for_status()
    return resp.text


def scrape_classes_into(tenant: dict) -> dict:
    """Entry point used by POST /api/backstage/sync-classes (same name as BigYes)."""
    try:
        events = parse_events(fetch_html())
    except Exception as exc:  # network error, 403/blocked, layout change
        return {"ok": False, "error": f"Could not read Meetup: {exc}"}
    failures = attach_rsvps(events)
    result = sync_events_into(tenant, events)
    result["attendee_fetch_failed"] = failures
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--dry-run", action="store_true", help="fetch + parse only, no DB writes")
    args = parser.parse_args()
    tenant = {"vessel_slug": "improvazilla", "schema_prefix": "improvazilla"}
    if args.dry_run:
        classes, shows = group_series(parse_events(fetch_html()))
        print(f"{len(classes)} class series, {len(shows)} show series")
        for key, evs in {**classes, **shows}.items():
            print(f"  {evs[0]['title']}: {len(evs)} events, next RSVPs "
                  f"{[e['going'] for e in evs if e['status'] == 'ACTIVE'][:5]}")
        return
    print(json.dumps(scrape_classes_into(tenant), indent=2))


if __name__ == "__main__":
    main()

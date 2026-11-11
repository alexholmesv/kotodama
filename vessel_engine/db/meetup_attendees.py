"""vessel_engine/db/meetup_attendees.py — who signed up on Meetup, matched to backend members.

People often RSVP with a nickname/handle. Matching order (owner's choice 2026-11-09):
  1. the member's optional `meetup_name` alias, 2. their full name; both compared accent-,
  case- and punctuation-insensitively. Anything else lands in the review queue (client_id NULL)
  where an admin links it once; linking also saves the handle as that member's alias, so the next
  sync matches automatically. A matched sign-up enrolls the member in the class (roll call).

All functions take an open sqlite connection `db` and prefix `p`, so the scraper (own connection)
and the Flask routes (flask-g connection) share them. Callers commit.
"""
import csv
import io
import re
import unicodedata
import uuid


def norm(name: str | None) -> str:
    """Comparison key: NFKD, accents stripped, casefolded, punctuation -> single spaces."""
    text = unicodedata.normalize("NFKD", name or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).casefold()
    return re.sub(r"[\W_]+", " ", text).strip()


def ensure_schema(db, p: str) -> None:
    """Additive, idempotent: attendees table + clients.meetup_name alias column."""
    db.execute(f"""CREATE TABLE IF NOT EXISTS {p}_session_attendees (
        id TEXT PRIMARY KEY, class_id TEXT NOT NULL, session_date TEXT NOT NULL,
        meetup_name TEXT NOT NULL, name_key TEXT NOT NULL, client_id TEXT,
        source TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP, guests INTEGER NOT NULL DEFAULT 0,
        UNIQUE (class_id, session_date, name_key))""")
    attendee_cols = {r[1] for r in db.execute(f"PRAGMA table_info({p}_session_attendees)")}
    if "guests" not in attendee_cols:
        db.execute(f"ALTER TABLE {p}_session_attendees ADD COLUMN guests INTEGER NOT NULL DEFAULT 0")
    cols = {r[1] for r in db.execute(f"PRAGMA table_info({p}_clients)")}
    if "meetup_name" not in cols:
        db.execute(f"ALTER TABLE {p}_clients ADD COLUMN meetup_name TEXT")


def alive(db, p: str, alias: str = "") -> str:
    """SQL fragment hiding soft-deleted members; empty when the column does not exist."""
    cols = {r[1] for r in db.execute(f"PRAGMA table_info({p}_clients)")}
    return f" AND {alias}deleted_at IS NULL" if "deleted_at" in cols else ""


def _lookup(db, p: str) -> dict:
    """name_key -> client_id. Aliases win over full names on a clash."""
    out: dict = {}
    where = f"WHERE 1=1{alive(db, p)}"
    for cid, full, alias in db.execute(
            f"SELECT id, full_name, meetup_name FROM {p}_clients {where}"):
        if norm(full):
            out.setdefault(norm(full), cid)
    for cid, full, alias in db.execute(
            f"SELECT id, full_name, meetup_name FROM {p}_clients {where}"):
        if norm(alias):
            out[norm(alias)] = cid
    return out


def _enroll(db, p: str, client_id: str, class_id: str) -> None:
    if not db.execute(f"SELECT 1 FROM {p}_enrollments WHERE client_id = ? AND class_id = ?",
                      (client_id, class_id)).fetchone():
        db.execute(f"INSERT INTO {p}_enrollments (id, client_id, class_id) VALUES (?, ?, ?)",
                   (str(uuid.uuid4()), client_id, class_id))


def _entry(raw) -> tuple[str, int]:
    """(name, guests) from a plain name or a {"name", "guests"} dict."""
    if isinstance(raw, dict):
        return (raw.get("name") or "").strip(), max(int(raw.get("guests") or 0), 0)
    return (raw or "").strip(), 0


def _prune_missing(db, p: str, class_id: str, session_date: str, keep_keys: set) -> int:
    """Drop Meetup-sourced sign-ups for this session that are no longer on Meetup (cancelled RSVPs).

    CSV / manual rows are never touched. Returns how many were removed.
    """
    removed = 0
    for row_id, key in db.execute(
            f"SELECT id, name_key FROM {p}_session_attendees "
            f"WHERE class_id = ? AND session_date = ? AND source = 'meetup'",
            (class_id, session_date)).fetchall():
        if key not in keep_keys:
            db.execute(f"DELETE FROM {p}_session_attendees WHERE id = ?", (row_id,))
            removed += 1
    return removed


def record_attendees(db, p: str, class_id: str, session_date: str, names: list,
                     source: str = "meetup", prune: bool = False) -> dict:
    """Upsert sign-ups for one session and match them. Existing manual links are kept.

    Args:
        names: plain names, or {"name", "guests"} dicts (guests = extra seats the person booked).
        prune: when True, Meetup-sourced rows missing from `names` are removed (use only
               after a complete, successful fetch).

    Returns:
        {"added": int, "matched": int, "unmatched": int, "removed": int} for the names passed in.
    """
    ensure_schema(db, p)
    lookup = _lookup(db, p)
    stats = {"added": 0, "matched": 0, "unmatched": 0, "removed": 0}
    seen_keys = set()
    for raw in names:
        name, guests = _entry(raw)
        key = norm(name)
        if not key:
            continue
        seen_keys.add(key)
        row = db.execute(f"SELECT id, client_id FROM {p}_session_attendees "
                         f"WHERE class_id = ? AND session_date = ? AND name_key = ?",
                         (class_id, session_date, key)).fetchone()
        client_id = (row[1] if row else None) or lookup.get(key)
        if row:
            db.execute(f"UPDATE {p}_session_attendees SET guests = ? WHERE id = ?", (guests, row[0]))
            if client_id and not row[1]:
                db.execute(f"UPDATE {p}_session_attendees SET client_id = ? WHERE id = ?", (client_id, row[0]))
        else:
            db.execute(f"INSERT INTO {p}_session_attendees (id, class_id, session_date, meetup_name, "
                       f"name_key, client_id, source, guests) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                       (str(uuid.uuid4()), class_id, session_date, name, key, client_id, source, guests))
            stats["added"] += 1
        if client_id:
            _enroll(db, p, client_id, class_id)
            stats["matched"] += 1
        else:
            stats["unmatched"] += 1
    if prune:
        stats["removed"] = _prune_missing(db, p, class_id, session_date, seen_keys)
    return stats


def get_unmatched(db, p: str) -> list[dict]:
    """Sign-ups nobody is linked to yet (one row per distinct handle, with class/date context)."""
    ensure_schema(db, p)
    rows = db.execute(
        f"SELECT a.id, a.meetup_name, a.name_key, a.class_id, a.session_date, c.name "
        f"FROM {p}_session_attendees a LEFT JOIN {p}_classes c ON c.id = a.class_id "
        f"WHERE a.client_id IS NULL ORDER BY a.session_date, a.meetup_name").fetchall()
    return [{"id": r[0], "meetup_name": r[1], "name_key": r[2], "class_id": r[3],
             "session_date": r[4], "class_name": r[5] or ""} for r in rows]


def link_attendee(db, p: str, attendee_id: str, client_id: str) -> bool:
    """Link a handle to a member everywhere it appears; save it as the member's alias.

    Returns False when the sign-up or member does not exist.
    """
    ensure_schema(db, p)
    row = db.execute(f"SELECT name_key, meetup_name FROM {p}_session_attendees WHERE id = ?",
                     (attendee_id,)).fetchone()
    if not row or not db.execute(f"SELECT 1 FROM {p}_clients WHERE id = ?{alive(db, p)}",
                                 (client_id,)).fetchone():
        return False
    key, handle = row
    for aid, class_id in db.execute(
            f"SELECT id, class_id FROM {p}_session_attendees WHERE name_key = ? AND client_id IS NULL",
            (key,)).fetchall():
        db.execute(f"UPDATE {p}_session_attendees SET client_id = ? WHERE id = ?", (client_id, aid))
        _enroll(db, p, client_id, class_id)
    cur = db.execute(f"SELECT meetup_name FROM {p}_clients WHERE id = ?", (client_id,)).fetchone()
    if not (cur and (cur[0] or "").strip()):
        db.execute(f"UPDATE {p}_clients SET meetup_name = ? WHERE id = ?", (handle, client_id))
    return True


def set_alias(db, p: str, client_id: str, alias: str, release: bool = False) -> dict:
    """Set (or, if blank, clear) a member's Meetup alias and re-match waiting sign-ups.

    Blank = unlink; `release` frees every sign-up of the member. Returns {"matched": n sign-ups newly linked, "detached": n sign-ups sent back to review}.
    """
    ensure_schema(db, p)
    alias = (alias or "").strip()
    old = db.execute(f"SELECT meetup_name, full_name FROM {p}_clients WHERE id = ?", (client_id,)).fetchone()
    out = {"matched": 0, "detached": 0}
    if old and release and not alias:
        # Explicit release (UNLINK on a member with no alias): every sign-up held by this member goes back
        # to review, whatever name it carries (the member may have been renamed since it was matched).
        for aid, in db.execute(f"SELECT id FROM {p}_session_attendees WHERE client_id = ?", (client_id,)).fetchall():
            db.execute(f"UPDATE {p}_session_attendees SET client_id = NULL WHERE id = ?", (aid,))
            out["detached"] += 1
    else:
        keys = set()
        if old and not alias and (old[0] or "").strip():
            # Unlink: sign-ups held by the old alias OR the member's real name go back to review.
            keys = {norm(old[0]), norm(old[1])} - {""}
        elif old and (old[0] or "").strip() and norm(old[0]) != norm(alias):
            # Alias changed: only sign-ups linked by the old alias (not by the real name) go back to the queue.
            keys = {norm(old[0])} - {norm(old[1])}
        for key in keys:
            for aid, in db.execute(f"SELECT id FROM {p}_session_attendees WHERE client_id = ? AND name_key = ?",
                                   (client_id, key)).fetchall():
                db.execute(f"UPDATE {p}_session_attendees SET client_id = NULL WHERE id = ?", (aid,))
                out["detached"] += 1
    db.execute(f"UPDATE {p}_clients SET meetup_name = ? WHERE id = ?", (alias or None, client_id))
    if alias:
        for aid, class_id in db.execute(
                f"SELECT id, class_id FROM {p}_session_attendees WHERE client_id IS NULL AND name_key = ?",
                (norm(alias),)).fetchall():
            db.execute(f"UPDATE {p}_session_attendees SET client_id = ? WHERE id = ?", (client_id, aid))
            _enroll(db, p, client_id, class_id)
            out["matched"] += 1
    return out


def alias_overview(db, p: str) -> list[dict]:
    """Every active member with their alias (or None) and how many sign-ups are linked to them."""
    ensure_schema(db, p)
    return [{"id": r[0], "name": r[1], "alias": (r[2] or "").strip() or None, "signups": r[3]} for r in db.execute(
        f"SELECT c.id, c.full_name, c.meetup_name, (SELECT COUNT(*) FROM {p}_session_attendees a "
        f"WHERE a.client_id = c.id) FROM {p}_clients c WHERE c.is_active = 1{alive(db, p, 'c.')} "
        f"ORDER BY c.full_name").fetchall()]


def entries_from_csv(text: str) -> list[dict]:
    """{"name", "guests"} rows from a Meetup attendee export (a 'Name' column, optional
    'Guests' column) or a plain one-name-per-line list (no guests)."""
    text = (text or "").lstrip("\ufeff")
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return []
    header = [h.strip().casefold() for h in rows[0]]
    if "name" not in header:
        return [{"name": r[0].strip(), "guests": 0} for r in rows if r and r[0].strip()]
    name_col = header.index("name")
    guest_col = header.index("guests") if "guests" in header else None
    out = []
    for r in rows[1:]:
        if len(r) <= name_col or not r[name_col].strip():
            continue
        raw_guests = r[guest_col].strip() if guest_col is not None and len(r) > guest_col else ""
        out.append({"name": r[name_col].strip(), "guests": int(raw_guests) if raw_guests.isdigit() else 0})
    return out


def names_from_csv(text: str) -> list[str]:
    """Names only, from a Meetup attendee export or a plain one-name-per-line list."""
    return [e["name"] for e in entries_from_csv(text)]

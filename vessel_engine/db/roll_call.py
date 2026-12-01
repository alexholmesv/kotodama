"""Who appears on one class day's roll call (19.9, 2026-11-30, Claude).

Order: that day's Meetup sign-ups, then enrolled members who did not sign up, then anyone else with a mark
for the day (walk-ins who checked themselves in).
"""
from database import fetch_all
from vessel_engine.db import meetup_attendees as ma
from vessel_engine.db._helpers import _db, _p
from vessel_engine.db.attendance_state import get_attendance_for_day
from vessel_engine.db.schedule import get_enrolled_members_for_class


def _entry(client_id: str, name: str, status: str, signed_up=False, walk_in=False, handle="", guests=0) -> dict:
    return {"client_id": client_id, "name": name, "matched": bool(client_id), "status": status,
            "signed_up": signed_up, "walk_in": walk_in, "handle": handle, "guests": guests}


def _signups(tenant: dict, class_id: str, day: str, marks: dict) -> list[dict]:
    p, db = _p(tenant), _db(tenant)
    ma.ensure_schema(db, p)
    rows = db.execute(
        f"SELECT a.meetup_name, a.client_id, a.guests, c.full_name FROM {p}_session_attendees a "
        f"LEFT JOIN {p}_clients c ON c.id = a.client_id "
        f"WHERE a.class_id = ? AND a.session_date = ? ORDER BY COALESCE(c.full_name, a.meetup_name)",
        (class_id, day))
    return [_entry(r["client_id"] or "", r["full_name"] or r["meetup_name"], marks.get(r["client_id"], ""),
                   signed_up=True, guests=r["guests"] or 0,
                   handle=r["meetup_name"] if r["client_id"] and r["full_name"] != r["meetup_name"] else "")
            for r in rows]


def _walk_ins(tenant: dict, marks: dict, listed: set) -> list[dict]:
    extra = [cid for cid in marks if cid not in listed]
    if not extra:
        return []
    rows = fetch_all(f"SELECT id, full_name FROM {_p(tenant)}_clients WHERE id IN ({','.join('?' * len(extra))}) "
                     f"ORDER BY full_name", tuple(extra), db=_db(tenant))
    return [_entry(r["id"], r["full_name"], marks[r["id"]], walk_in=True) for r in rows]


def day_roster(tenant: dict, class_id: str, day: str) -> tuple[list[dict], str]:
    """(people, source). `source` is 'signups' when the day has sign-ups, else 'enrolled'.

    With no `day`, only the enrolled members are returned, unmarked.
    """
    marks = get_attendance_for_day(tenant, class_id, day) if day else {}
    people = _signups(tenant, class_id, day, marks) if day else []
    source = "signups" if people else "enrolled"
    listed = {a["client_id"] for a in people if a["client_id"]}
    for m in get_enrolled_members_for_class(tenant, class_id):
        if m["id"] not in listed:
            listed.add(m["id"])
            people.append(_entry(m["id"], m["full_name"], marks.get(m["id"], "")))
    return people + _walk_ins(tenant, marks, listed), source

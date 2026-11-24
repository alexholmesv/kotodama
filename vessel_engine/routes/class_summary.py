"""Class summary for the dashboard / classes-list modal (staff only).

  GET /api/class/<class_id>/summary?date=YYYY-MM-DD
      -> {ok, class: {...}, session: {...}, attendees: [...], notes_url}

Attendees for a date are the Meetup sign-ups recorded for that session (matched ones show the
member's name and attendance mark; unmatched show the Meetup handle). A class with no sign-ups for
that date falls back to its enrolled members.
"""
import re
from urllib.parse import quote

from flask import g, jsonify, request

from vessel_engine.auth import require_vessel_auth
from vessel_engine.db import _db, _p, get_class
from vessel_engine.db import meetup_attendees as ma
from vessel_engine.db.attendance_state import get_attendance_for_day
from vessel_engine.db.session_rsvps import confirmation
from vessel_engine.modules.class_tracker.routes import _is_staff, _teacher_owns_class
from vessel_engine.modules.showcases.summary import class_showcase_summary
from vessel_engine.routes import vessel_bp

_DATE = re.compile(r'^\d{4}-\d{2}-\d{2}$')


@vessel_bp.route('/api/class/<class_id>/summary', methods=['GET'])
@require_vessel_auth
def api_class_summary(class_id):
    if not _is_staff():
        return jsonify({"ok": False, "error": "Staff only."}), 403
    day = (request.args.get('date') or '').strip()
    if day and not _DATE.match(day):
        return jsonify({"ok": False, "error": "date must be YYYY-MM-DD"}), 400
    cls = get_class(g.tenant, class_id)
    if not cls or cls.get('deleted_at'):
        return jsonify({"ok": False, "error": "Class not found."}), 404
    if not _teacher_owns_class(class_id):
        return jsonify({"ok": False, "error": "Not your class."}), 403

    p, db = _p(g.tenant), _db(g.tenant)
    minimum = cls.get('min_attendees') or None
    session = None
    if day:
        cols = {r[1] for r in db.execute(f"PRAGMA table_info({p}_class_sessions)")}
        if cols:
            sel = "status" + (", rsvp_count, rsvp_limit, external_url" if "rsvp_count" in cols else "")
            row = db.execute(f"SELECT {sel} FROM {p}_class_sessions WHERE class_id = ? AND session_date = ?",
                             (class_id, day)).fetchone()
            if row:
                rsvp = row["rsvp_count"] if "rsvp_count" in cols else None
                session = {"date": day, "status": row["status"], "rsvp": rsvp,
                           "limit": row["rsvp_limit"] if "rsvp_count" in cols else None,
                           "url": row["external_url"] if "rsvp_count" in cols else None,
                           "confirm": confirmation(rsvp, minimum) if rsvp is not None else None}

    marks = get_attendance_for_day(g.tenant, class_id, day) if day else {}
    attendees = []
    if day:
        ma.ensure_schema(db, p)
        for r in db.execute(
                f"SELECT a.meetup_name, a.client_id, a.guests, c.full_name FROM {p}_session_attendees a "
                f"LEFT JOIN {p}_clients c ON c.id = a.client_id "
                f"WHERE a.class_id = ? AND a.session_date = ? ORDER BY COALESCE(c.full_name, a.meetup_name)",
                (class_id, day)):
            attendees.append({"client_id": r["client_id"] or "", "name": r["full_name"] or r["meetup_name"], "matched": bool(r["client_id"]), "guests": r["guests"] or 0,
                              "handle": r["meetup_name"] if r["client_id"] and r["full_name"] != r["meetup_name"] else "",
                              "status": marks.get(r["client_id"], "") if r["client_id"] else ""})
    source = "signups"
    if not attendees:
        source = "enrolled"
        for r in db.execute(
                f"SELECT c.id, c.full_name FROM {p}_enrollments e JOIN {p}_clients c ON c.id = e.client_id "
                f"WHERE e.class_id = ? ORDER BY c.full_name", (class_id,)):
            attendees.append({"client_id": r["id"], "name": r["full_name"], "matched": True, "handle": "", "status": marks.get(r["id"], "")})

    headcount = sum(1 + a.get("guests", 0) for a in attendees)
    return jsonify({
        "ok": True,
        "headcount": headcount,
        "class": {"id": class_id, "name": cls.get("name") or "", "instructor": cls.get("instructor") or "",
                  "day": cls.get("schedule_day") or "", "time": cls.get("schedule_time") or "",
                  "capacity": cls.get("capacity") or None, "min_attendees": minimum,
                  "fee": cls.get("fee") or "", "is_active": bool(cls.get("is_active", 1))},
        "session": session, "attendees": attendees, "attendee_source": source,
        "showcase": class_showcase_summary(g.tenant, class_id, day),
        "notes_url": f"/ensemble-room?class_id={quote(class_id)}&date={quote(day)}#class-notes",
    })

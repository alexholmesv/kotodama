"""Class summary for the dashboard / classes-list modal (staff only).

  GET /api/class/<class_id>/summary?date=YYYY-MM-DD
      -> {ok, class: {...}, session: {...}, attendees: [...], notes_url}

Attendees for a date are the Meetup sign-ups recorded for that session (matched ones show the
member's name and attendance mark; unmatched show the Meetup handle), then enrolled members without a
sign-up, then walk-ins (see db/roll_call.py). `headcount` counts the sign-ups and their guests, or
everyone listed when the date has no sign-ups.
"""
import re
from urllib.parse import quote

from flask import g, jsonify, request

from vessel_engine.auth import require_vessel_auth
from vessel_engine.db import _db, _p, get_class
from vessel_engine.db.roll_call import day_roster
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

    attendees, source = day_roster(g.tenant, class_id, day)

    counted = [a for a in attendees if a["signed_up"]] if source == "signups" else attendees
    headcount = sum(1 + a["guests"] for a in counted)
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

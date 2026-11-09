"""Meetup sign-up matching (admin only).

  GET  /api/backstage/rsvp-review   — unmatched sign-ups + member list to link them to
  POST /api/backstage/rsvp-link     — {attendee_id, client_id}: link a handle to a member
  POST /api/backstage/rsvp-import   — {class_id, date, csv}: attendee export (fallback to scraping)
  POST /api/person/meetup-name      — {person_id, meetup_name}: set/clear a member's alias
"""
from flask import g, jsonify, request

from vessel_engine.auth import require_sm_access
from vessel_engine.db import _db, _p, log_action
from vessel_engine.db import meetup_attendees as ma
from vessel_engine.routes import vessel_bp
from vessel_engine.routes._helpers import _actor


@vessel_bp.route('/api/backstage/rsvp-review', methods=['GET'])
@require_sm_access
def api_rsvp_review():
    p, db = _p(g.tenant), _db(g.tenant)
    ma.ensure_schema(db, p)
    members = [{"id": r[0], "name": r[1]} for r in db.execute(
        f"SELECT id, full_name FROM {p}_clients WHERE is_active = 1{ma.alive(db, p)} "
        f"ORDER BY full_name")]
    return jsonify({"ok": True, "unmatched": ma.get_unmatched(db, p), "members": members})


@vessel_bp.route('/api/backstage/rsvp-link', methods=['POST'])
@require_sm_access
def api_rsvp_link():
    data = request.get_json(silent=True) or {}
    p, db = _p(g.tenant), _db(g.tenant)
    if not ma.link_attendee(db, p, (data.get('attendee_id') or '').strip(), (data.get('client_id') or '').strip()):
        return jsonify({"ok": False, "error": "Sign-up or member not found."}), 404
    db.commit()
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'rsvp_linked', f'Meetup sign-up {data.get("attendee_id")} linked', request.remote_addr)
    return jsonify({"ok": True})


@vessel_bp.route('/api/backstage/rsvp-import', methods=['POST'])
@require_sm_access
def api_rsvp_import():
    data = request.get_json(silent=True) or {}
    class_id, day = (data.get('class_id') or '').strip(), (data.get('date') or '').strip()
    if not class_id or not day:
        return jsonify({"ok": False, "error": "class_id and date required"}), 400
    names = ma.names_from_csv(data.get('csv') or '')
    if not names:
        return jsonify({"ok": False, "error": "No names found in that file."}), 400
    p, db = _p(g.tenant), _db(g.tenant)
    stats = ma.record_attendees(db, p, class_id, day, names, source='csv')
    db.commit()
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'rsvp_imported', f'{len(names)} sign-ups imported for {class_id} {day}', request.remote_addr)
    return jsonify({"ok": True, **stats})


@vessel_bp.route('/api/person/meetup-name', methods=['POST'])
@require_sm_access
def api_person_meetup_name():
    data = request.get_json(silent=True) or {}
    pid = (data.get('person_id') or '').strip()
    if not pid:
        return jsonify({"ok": False, "error": "person_id required"}), 400
    p, db = _p(g.tenant), _db(g.tenant)
    ma.ensure_schema(db, p)
    db.execute(f"UPDATE {p}_clients SET meetup_name = ? WHERE id = ?",
               ((data.get('meetup_name') or '').strip() or None, pid))
    db.commit()
    return jsonify({"ok": True})

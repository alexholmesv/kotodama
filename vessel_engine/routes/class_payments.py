"""Who paid what, per student per class session (owner/finance access only).

  GET  /api/class-payments?class_id=&date=      — fee + each student's payments for that session
  POST /api/class-payments/add                   — {class_id, session_date, client_id, amount, paid_on, note, is_comp,
                                                    kind: 'member'|'guest', seats}  (guest = seats the member brought)
  POST /api/class-payments/<id>/update           — {amount, paid_on, note, is_comp}
  POST /api/class-payments/<id>/delete
  GET  /api/backstage/balances                   — {client_id: {paid, owed, balance}} (performer rows, reports)

Rules live in vessel_engine/db/class_payments.py (owed = fee x attended sessions, comps waive a session).
"""
import re

from flask import Response, g, jsonify, request

from vessel_engine.auth import require_finance_access, require_vessel_auth
from vessel_engine.db import _db, _p, get_class, log_action
from vessel_engine.db import class_guest_payments as cg
from vessel_engine.db import class_payments as cp
from vessel_engine.db.staff_exempt import exempt_client_ids
from vessel_engine.routes import vessel_bp
from vessel_engine.routes._helpers import _actor

_DATE = re.compile(r'^\d{4}-\d{2}-\d{2}$')


def _err(msg, code=400):
    return jsonify({"ok": False, "error": msg}), code


@vessel_bp.route('/api/class-payments', methods=['GET'])
@require_vessel_auth
@require_finance_access
def api_class_payments():
    class_id = (request.args.get('class_id') or '').strip()
    day = (request.args.get('date') or '').strip()
    if not class_id or not _DATE.match(day):
        return _err("class_id and date (YYYY-MM-DD) required")
    cls = get_class(g.tenant, class_id)
    if not cls or cls.get('deleted_at'):
        return _err("Class not found.", 404)
    p, db = _p(g.tenant), _db(g.tenant)
    fee = cp.parse_fee(cls.get('fee'))
    return jsonify({"ok": True, "fee": fee, "fee_text": cls.get('fee') or '',
                    "by_client": cp.session_payments(db, p, class_id, day),
                    "guests_by_client": cg.session_guests(db, p, class_id, day, fee),
                    "exempt": sorted(exempt_client_ids(g.tenant)),
                    "session": cp.session_finance(db, p, class_id, day)})


@vessel_bp.route('/api/class-payments/add', methods=['POST'])
@require_vessel_auth
@require_finance_access
def api_class_payment_add():
    d = request.get_json(silent=True) or {}
    class_id, day, client_id = (d.get('class_id') or '').strip(), (d.get('session_date') or '').strip(), (d.get('client_id') or '').strip()
    if not (class_id and client_id and _DATE.match(day)):
        return _err("class_id, client_id and session_date (YYYY-MM-DD) required")
    if not get_class(g.tenant, class_id):
        return _err("Class not found.", 404)
    p, db = _p(g.tenant), _db(g.tenant)
    if not db.execute(f"SELECT 1 FROM {p}_clients WHERE id = ?", (client_id,)).fetchone():
        return _err("Student not found.", 404)
    kind = (d.get('kind') or cp.KIND_MEMBER).strip()
    seats = d.get('seats') or 1
    if kind == cp.KIND_GUEST:
        try:
            problem = cg.guest_seat_check(db, p, class_id, day, client_id, int(seats))
        except (TypeError, ValueError):
            problem = "Seats must be a whole number."
        if problem:
            return _err(problem)
    ae, an, ar = _actor()
    try:
        pid = cp.add_payment(db, p, class_id, day, client_id, d.get('amount'), d.get('paid_on'),
                             d.get('note') or '', bool(d.get('is_comp')), created_by=ae, kind=kind, seats=seats)
    except ValueError as exc:
        return _err(str(exc))
    log_action(g.tenant, ae, an, ar, 'class_payment_added',
               f"Payment {pid}: {kind} {client_id} {class_id} {day} amount={d.get('amount')} "
               f"seats={seats} comp={bool(d.get('is_comp'))}", request.remote_addr)
    return jsonify({"ok": True, "id": pid})


@vessel_bp.route('/api/class-payments/<payment_id>/update', methods=['POST'])
@require_vessel_auth
@require_finance_access
def api_class_payment_update(payment_id):
    p, db = _p(g.tenant), _db(g.tenant)
    if not cp.get_payment(db, p, payment_id):
        return _err("Payment not found.", 404)
    d = request.get_json(silent=True) or {}
    try:
        cp.update_payment(db, p, payment_id, d.get('amount'), d.get('paid_on'), d.get('note') or '',
                          bool(d.get('is_comp')))
    except ValueError as exc:
        return _err(str(exc))
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'class_payment_updated', f"Payment {payment_id} updated", request.remote_addr)
    return jsonify({"ok": True})


@vessel_bp.route('/api/class-payments/<payment_id>/delete', methods=['POST'])
@require_vessel_auth
@require_finance_access
def api_class_payment_delete(payment_id):
    p, db = _p(g.tenant), _db(g.tenant)
    if not cp.get_payment(db, p, payment_id):
        return _err("Payment not found.", 404)
    cp.delete_payment(db, p, payment_id)
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'class_payment_deleted', f"Payment {payment_id} deleted", request.remote_addr)
    return jsonify({"ok": True})


@vessel_bp.route('/api/class-payments/session', methods=['POST'])
@require_vessel_auth
@require_finance_access
def api_class_session_finance():
    """Manual takings (when per-student data is missing) and expenses for one session."""
    d = request.get_json(silent=True) or {}
    class_id, day = (d.get('class_id') or '').strip(), (d.get('session_date') or '').strip()
    if not class_id or not _DATE.match(day):
        return _err("class_id and session_date (YYYY-MM-DD) required")
    if not get_class(g.tenant, class_id):
        return _err("Class not found.", 404)
    p, db = _p(g.tenant), _db(g.tenant)
    ae, an, ar = _actor()
    try:
        cp.set_session_finance(db, p, class_id, day, d.get('manual_revenue'), d.get('expenses'),
                               d.get('expense_note') or '', updated_by=ae)
    except ValueError as exc:
        return _err(str(exc))
    log_action(g.tenant, ae, an, ar, 'session_finance_set',
               f"{class_id} {day} takings={d.get('manual_revenue')} expenses={d.get('expenses')}", request.remote_addr)
    return jsonify({"ok": True, "session": cp.session_finance(db, p, class_id, day)})


@vessel_bp.route('/api/class-payments/session/delete', methods=['POST'])
@require_vessel_auth
@require_finance_access
def api_class_session_finance_delete():
    """Clear the manual takings + expenses entry for one session (payments are untouched)."""
    d = request.get_json(silent=True) or {}
    class_id, day = (d.get('class_id') or '').strip(), (d.get('session_date') or '').strip()
    if not class_id or not _DATE.match(day):
        return _err("class_id and session_date (YYYY-MM-DD) required")
    p, db = _p(g.tenant), _db(g.tenant)
    if not cp.delete_session_finance(db, p, class_id, day):
        return _err("Nothing to clear for that session.", 404)
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'session_finance_cleared', f"{class_id} {day}", request.remote_addr)
    return jsonify({"ok": True, "session": cp.session_finance(db, p, class_id, day)})


@vessel_bp.route('/api/backstage/balances', methods=['GET'])
@require_vessel_auth
@require_finance_access
def api_balances():
    return jsonify({"ok": True, "balances": cp.balances(g.tenant)})


@vessel_bp.route('/api/class-payments/export.csv', methods=['GET'])
@require_vessel_auth
@require_finance_access
def api_class_payments_export():
    """Whole ledger (payments, manual session takings, expenses) as a CSV download."""
    return Response('\ufeff' + cp.ledger_csv(g.tenant), mimetype='text/csv; charset=utf-8',
                    headers={'Content-Disposition': 'attachment; filename="improvazilla-ledger.csv"'})

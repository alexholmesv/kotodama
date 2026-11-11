"""Data the Finances ND home needs to record a payment: active classes with fee, roster and sessions."""
from database import fetch_all
from vessel_engine.db._helpers import _db, _p
from vessel_engine.db.class_payments import parse_fee
from vessel_engine.db.session_rsvps import get_sessions_by_class


def _alive(db, table: str, alias: str) -> str:
    """' AND <alias>.deleted_at IS NULL' when the soft-delete column exists (older vessels lack it)."""
    cols = {r[1] for r in db.execute(f"PRAGMA table_info({table})")}
    return f" AND {alias}.deleted_at IS NULL" if 'deleted_at' in cols else ""


def nd_classes(tenant: dict, today_iso: str) -> list[dict]:
    """[{id, title, fee, students:[{id,name}], sessions:[{date,status}]}] for every live class."""
    p, db = _p(tenant), _db(tenant)
    sessions = get_sessions_by_class(tenant, today_iso)
    out = []
    live_class, live_client = _alive(db, f"{p}_classes", "c"), _alive(db, f"{p}_clients", "cl")
    for c in fetch_all(f"SELECT c.id AS id, c.name AS name, c.fee AS fee FROM {p}_classes c "
                       f"WHERE COALESCE(c.is_active, 1) = 1{live_class} ORDER BY c.name", db=db):
        students = fetch_all(
            f"SELECT cl.id AS id, cl.full_name AS name FROM {p}_enrollments e JOIN {p}_clients cl ON cl.id = e.client_id "
            f"WHERE e.class_id = ?{live_client} AND COALESCE(cl.is_active, 1) = 1 "
            f"ORDER BY cl.full_name", (c['id'],), db=db)
        out.append({'id': c['id'], 'title': c['name'], 'fee': parse_fee(c['fee']),
                    'students': [{'id': s['id'], 'name': s['name']} for s in students],
                    'sessions': [{'date': s['date'], 'status': s['status']} for s in sessions.get(c['id'], [])]})
    return out

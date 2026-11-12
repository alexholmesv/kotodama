"""Stage Managers and owners never owe for their own seat; guests keep paying (owner rule, 2026-11-12)."""
from datetime import date

HOST = {'Host': 'testschool.localhost'}
OWNER = 'owner@testschool.local'
DAY = date.today().isoformat()


def test_owner_attending_owes_nothing_but_a_student_does(vessel_owner, provisioned_vessel, flask_app):
    from vessel_engine.db import create_class, create_client, _db, _p
    from vessel_engine.db import class_payments as cp
    from vessel_engine.db.owner_clients import ensure_vessel_owners_listed
    tenant = provisioned_vessel[0]
    with flask_app.app_context():
        cid = create_class(tenant, name='Fee Lab', schedule_day='Thursday', schedule_time='19:30')
        ensure_vessel_owners_listed(tenant)
        db, p = _db(tenant), _p(tenant)
        db.execute(f"UPDATE {p}_classes SET fee = '¥3,000' WHERE id = ?", (cid,))
        owner_id = db.execute(f"SELECT id FROM {p}_clients WHERE lower(email) = ?", (OWNER,)).fetchone()['id']
        student = create_client(tenant, full_name='Pat Student', email='pat@test.local')
        for who in (owner_id, student):
            db.execute(f"INSERT INTO {p}_attendance (id, client_id, class_id, notes) VALUES (?,?,?,?)",
                       (f'att-{who[:6]}', who, cid, 'present'))
        db.commit()
        bal = cp.balances(tenant)
    assert bal[owner_id]['owed'] == 0 and bal[owner_id]['balance'] == 0 and bal[owner_id].get('exempt') is True
    assert bal[student]['owed'] == 3000 and not bal[student].get('exempt')


def test_payments_api_lists_exempt_ids(client, vessel_owner, provisioned_vessel, flask_app):
    from vessel_engine.db import create_class
    tenant = provisioned_vessel[0]
    with flask_app.app_context():
        cid = create_class(tenant, name='Fee Lab 2', schedule_day='Friday', schedule_time='19:30')
    _, _, pw = vessel_owner
    client.post('/login', data={'email': OWNER, 'password': pw}, headers=HOST)
    client.get('/api/scenes', headers=HOST)        # first request lists the owner on the roster
    data = client.get(f'/api/class-payments?class_id={cid}&date={DAY}', headers=HOST).get_json()
    assert data['ok'] and len(data['exempt']) == 1


def test_dashboard_calendar_chips_open_the_class_summary():
    """Owner request 2026-11-12: classes on the dashboard calendar are clickable like on Classes & Cohorts."""
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    admin = (root / 'instances/improvazilla/templates/admin.html').read_text()
    assert admin.count('imClassSummary(this.dataset.class, this.dataset.date)') >= 2     # normal + cancelled chips
    assert "partials/_class_summary_modal.html" in admin
    assert '"iso":      cls_day.isoformat()' in (root / 'vessel_engine/context.py').read_text()

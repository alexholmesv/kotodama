"""Class payments: ledger rules (owed = fee x attended, comps waive), validation, balances, churn flags, routes."""
from datetime import date, timedelta

import pytest

from vessel_engine.db import class_payments as cp


def test_parse_fee():
    assert cp.parse_fee('¥3,000') == 3000.0
    assert cp.parse_fee(None) == 0.0 and cp.parse_fee('free') == 0.0


@pytest.fixture()
def world(provisioned_vessel, flask_app):
    from vessel_engine.db import _db, _p, create_class, create_client
    from vessel_engine.db.attendance_state import set_attendance
    t = provisioned_vessel[0]
    with flask_app.app_context():
        cid = create_class(t, name='Pay Lab', schedule_day='Saturday', schedule_time='18:00')
        _d, _pp = _db(t), _p(t)
        _d.execute(f"UPDATE {_pp}_classes SET fee = '¥3,000' WHERE id = ?", (cid,)); _d.commit()
        aya = create_client(t, full_name='Aya Sato', email='aya.pay@test.local')
        ben = create_client(t, full_name='Ben Ito', email='ben.pay@test.local')
    return t, cid, aya, ben, set_attendance


def test_balances_comp_and_validation(world, flask_app):
    from vessel_engine.db import _db, _p
    t, cid, aya, ben, set_attendance = world
    with flask_app.app_context():
        for d in ('2026-10-03', '2026-10-10', '2026-10-17'):
            set_attendance(t, aya, cid, 'present', d)
        set_attendance(t, ben, cid, 'absent', '2026-10-03')
        db, p = _db(t), _p(t)
        assert cp.balances(t)[aya]['owed'] == 9000 and cp.balances(t)[aya]['balance'] == 9000
        cp.add_payment(db, p, cid, '2026-10-03', aya, 3000, '2026-10-03')
        cp.add_payment(db, p, cid, '2026-10-10', aya, 0, '2026-10-10', is_comp=True)
        b = cp.balances(t)[aya]
        assert (b['owed'], b['paid'], b['balance']) == (6000, 3000, 3000)
        assert ben not in cp.balances(t)           # absent, never paid
        with pytest.raises(ValueError):
            cp.add_payment(db, p, cid, '2026-10-17', aya, 0)       # zero, not comped
        with pytest.raises(ValueError):
            cp.add_payment(db, p, cid, '2026-10-17', aya, 100, 'not-a-date')
        assert cp.collected_by_class(t)[cid] == 3000
        assert cp.ledger(t)[0]['student'] == 'Aya Sato'


def test_update_delete_and_session_view(world, flask_app):
    from vessel_engine.db import _db, _p
    t, cid, aya, ben, _ = world
    with flask_app.app_context():
        db, p = _db(t), _p(t)
        pid = cp.add_payment(db, p, cid, '2026-10-03', aya, 1000, '2026-10-03', note='half')
        cp.update_payment(db, p, pid, 3000, '2026-10-04', 'full', False)
        s = cp.session_payments(db, p, cid, '2026-10-03')[aya]
        assert s['paid'] == 3000 and s['payments'][0]['note'] == 'full'
        cp.delete_payment(db, p, pid)
        assert cp.session_payments(db, p, cid, '2026-10-03') == {}


def test_churn_flags(world, flask_app):
    t, cid, aya, ben, set_attendance = world
    today = date(2026, 11, 9)
    with flask_app.app_context():
        for d in ('2026-08-01', '2026-08-08'):                   # Aya: last seen long ago, owes
            set_attendance(t, aya, cid, 'present', d)
        set_attendance(t, ben, cid, 'present', '2026-10-31')      # Ben: recent, fine
        r = cp.churn_risk(t, today)
    names = {s['name']: s for s in r['students']}
    assert names['Ben Ito']['level'] == 'medium' and names['Ben Ito']['flags'] == ['Owes ¥3,000']   # recent, but unpaid
    assert names['Aya Sato']['level'] == 'high'
    assert any('No class in' in f for f in names['Aya Sato']['flags'])
    assert r['by_class'][0]['name'] == 'Pay Lab'


HOST = {'Host': 'testschool.localhost'}


@pytest.fixture()
def owner_client(client, vessel_owner, provisioned_vessel):
    _, _, temp_pw = vessel_owner
    client.post('/login', data={'email': 'owner@testschool.local', 'password': temp_pw}, headers=HOST)
    return client


def test_payment_routes_roundtrip(owner_client, world, flask_app):
    t, cid, aya, ben, _ = world
    r = owner_client.post('/api/class-payments/add', headers=HOST, json={
        'class_id': cid, 'session_date': '2026-10-03', 'client_id': aya, 'amount': 3000, 'note': 'cash'})
    assert r.get_json()['ok'] is True
    pid = r.get_json()['id']
    got = owner_client.get(f'/api/class-payments?class_id={cid}&date=2026-10-03', headers=HOST).get_json()
    assert got['fee'] == 3000 and got['by_client'][aya]['paid'] == 3000
    assert owner_client.post(f'/api/class-payments/{pid}/update', headers=HOST,
                             json={'amount': 2500, 'paid_on': '2026-10-05', 'note': 'x'}).get_json()['ok'] is True
    assert owner_client.post('/api/class-payments/add', headers=HOST, json={
        'class_id': cid, 'session_date': '2026-10-03', 'client_id': aya, 'amount': 0}).status_code == 400
    assert owner_client.get('/api/backstage/balances', headers=HOST).get_json()['balances'][aya]['paid'] == 2500
    assert owner_client.post(f'/api/class-payments/{pid}/delete', headers=HOST).get_json()['ok'] is True
    assert owner_client.post('/api/class-payments/nope/delete', headers=HOST).status_code == 404


def test_session_finance_manual_takings_and_expenses(owner_client, world, flask_app):
    t, cid, aya, ben, _ = world
    owner_client.post('/api/class-payments/add', headers=HOST, json={
        'class_id': cid, 'session_date': '2026-10-03', 'client_id': aya, 'amount': 3000})
    r = owner_client.post('/api/class-payments/session', headers=HOST, json={
        'class_id': cid, 'session_date': '2026-10-10', 'manual_revenue': 12000, 'expenses': 2000, 'expense_note': 'room'})
    assert r.get_json()['session']['revenue'] == 12000
    # session 10-03 has only a payment; 10-10 has manual takings: both count, expenses are tracked
    with flask_app.app_context():
        assert cp.collected_by_class(t)[cid] == 15000
        assert cp.expenses_by_class(t)[cid] == 2000
    # a manual figure replaces the payment sum for the same session; blank clears it
    owner_client.post('/api/class-payments/session', headers=HOST, json={
        'class_id': cid, 'session_date': '2026-10-03', 'manual_revenue': 5000, 'expenses': ''})
    with flask_app.app_context():
        assert cp.collected_by_class(t)[cid] == 17000
    owner_client.post('/api/class-payments/session', headers=HOST, json={
        'class_id': cid, 'session_date': '2026-10-03', 'manual_revenue': '', 'expenses': 0})
    with flask_app.app_context():
        assert cp.collected_by_class(t)[cid] == 15000
    assert owner_client.post('/api/class-payments/session', headers=HOST, json={
        'class_id': cid, 'session_date': '2026-10-03', 'manual_revenue': -5}).status_code == 400


def test_reporting_helpers_and_csv(owner_client, world, flask_app):
    t, cid, aya, ben, set_attendance = world
    with flask_app.app_context():
        set_attendance(t, aya, cid, 'present', '2026-10-03')
    owner_client.post('/api/class-payments/add', headers=HOST, json={
        'class_id': cid, 'session_date': '2026-10-03', 'client_id': aya, 'amount': 2000, 'note': 'half'})
    owner_client.post('/api/class-payments/session', headers=HOST, json={
        'class_id': cid, 'session_date': '2026-10-10', 'manual_revenue': 8000, 'expenses': 1500, 'expense_note': 'room'})
    with flask_app.app_context():
        h = cp.student_history(t, aya)
        m = cp.class_money(t)[cid]
    assert (h['paid'], h['owed'], h['balance']) == (2000, 3000, 1000) and h['payments'][0]['class_name'] == 'Pay Lab'
    assert (m['revenue'], m['expenses'], m['net']) == (10000, 1500, 8500)
    r = owner_client.get('/api/class-payments/export.csv', headers=HOST)
    body = r.get_data(as_text=True)
    assert r.status_code == 200 and 'text/csv' in r.headers['Content-Type']
    assert 'payment' in body and 'Aya Sato' in body and 'session_takings' in body and 'expense' in body


def test_churn_two_absences_in_a_row(world, flask_app):
    t, cid, aya, ben, set_attendance = world
    with flask_app.app_context():
        set_attendance(t, aya, cid, 'present', '2026-11-01')
        set_attendance(t, aya, cid, 'absent', '2026-11-03')
        set_attendance(t, aya, cid, 'absent', '2026-11-05')
        r = cp.churn_risk(t, date(2026, 11, 9))
    flags = next(s for s in r['students'] if s['name'] == 'Aya Sato')['flags']
    assert 'Missed their last 2 sessions' in flags


def test_session_finance_can_be_cleared(provisioned_vessel, flask_app):
    from vessel_engine.db import _db, _p
    from vessel_engine.db import class_payments as cp
    t = provisioned_vessel[0]
    with flask_app.app_context():
        db, p = _db(t), _p(t)
        cp.set_session_finance(db, p, 'c1', '2026-11-14', 5000, 1200, 'room')
        assert cp.session_finance(db, p, 'c1', '2026-11-14')['expenses'] == 1200
        assert cp.delete_session_finance(db, p, 'c1', '2026-11-14') is True
        sf = cp.session_finance(db, p, 'c1', '2026-11-14')
        assert sf['expenses'] == 0 and sf['manual_revenue'] is None
        assert cp.delete_session_finance(db, p, 'c1', '2026-11-14') is False


def test_balances_count_free_sessions(provisioned_vessel, flask_app):
    from vessel_engine.db import _db, _p
    from vessel_engine.db import class_payments as cp
    t = provisioned_vessel[0]
    with flask_app.app_context():
        db, p = _db(t), _p(t)
        cp.add_payment(db, p, 'c1', '2026-11-04', 'stu1', 0, None, '', True)
        cp.add_payment(db, p, 'c1', '2026-11-11', 'stu1', 0, None, '', True)
        cp.add_payment(db, p, 'c1', '2026-11-11', 'stu2', 3000)
        b = cp.balances(t)
    assert b['stu1']['free'] == 2 and b['stu2']['free'] == 0 and b['stu2']['paid'] == 3000


def test_sessions_summary_per_session(world, flask_app):
    """Fees are per session: expected = (attended - free) x fee; collected = manual takings else payments."""
    from vessel_engine.db import _db, _p
    t, cid, aya, ben, set_attendance = world
    with flask_app.app_context():
        db, p = _db(t), _p(t)
        for d in ('2026-10-03', '2026-10-10'):
            set_attendance(t, aya, cid, 'present', d)
        set_attendance(t, ben, cid, 'late', '2026-10-03')
        set_attendance(t, ben, cid, 'absent', '2026-10-10')
        cp.add_payment(db, p, cid, '2026-10-03', aya, 3000, '2026-10-03')
        cp.add_payment(db, p, cid, '2026-10-10', aya, 0, '2026-10-10', is_comp=True)
        cp.set_session_finance(db, p, cid, '2026-10-03', None, 500, 'room')
        out = cp.sessions_summary(t, '2026-10-01', '2026-10-31')
        assert len(out) == 1 and out[0]['class_id'] == cid
        s = {r['date']: r for r in out[0]['sessions']}
        assert s['2026-10-03']['attended'] == 2 and s['2026-10-03']['expected'] == 6000
        assert s['2026-10-03']['collected'] == 3000 and s['2026-10-03']['outstanding'] == 3000
        assert s['2026-10-03']['expenses'] == 500 and s['2026-10-03']['net'] == 2500
        assert s['2026-10-10']['attended'] == 1 and s['2026-10-10']['free'] == 1 and s['2026-10-10']['expected'] == 0
        assert out[0]['expected'] == 6000 and out[0]['collected'] == 3000
        assert [r['date'] for r in out[0]['sessions']] == ['2026-10-10', '2026-10-03']   # newest first
        assert cp.sessions_summary(t, '2026-11-01', '2026-11-30') == []                  # period filter
        cp.set_session_finance(db, p, cid, '2026-10-03', 5000, 500, 'room')              # manual takings win
        assert cp.sessions_summary(t, '2026-10-01', '2026-10-31')[0]['collected'] == 5000

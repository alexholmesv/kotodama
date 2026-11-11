"""Guest seats: separate fee, separate Free toggle, paid separately, split ledger lines, member balance untouched."""
import io
import csv

import pytest

HOST = {'Host': 'testschool.localhost'}
DAY = '2026-11-12'


@pytest.fixture()
def world(client, vessel_owner, provisioned_vessel, flask_app):
    from vessel_engine.db import _db, _p, create_class, create_client
    t = provisioned_vessel[0]
    with flask_app.app_context():
        cid = create_class(t, name='Guest Lab', schedule_day='Thursday', schedule_time='19:30')
        db, p = _db(t), _p(t)
        db.execute(f"UPDATE {p}_classes SET fee = '¥3,000' WHERE id = ?", (cid,)); db.commit()
        aya = create_client(t, full_name='Aya Sato', email='aya.guest@test.local')
    _, _, pw = vessel_owner
    client.post('/login', data={'email': 'owner@testschool.local', 'password': pw}, headers=HOST)
    # Aya signs up with two guests
    client.post('/api/backstage/rsvp-import', headers=HOST,
                json={'class_id': cid, 'date': DAY, 'csv': 'Name,Guests\nAya Sato,2\n'})
    return client, cid, aya


def _get(c, cid):
    return c.get(f'/api/class-payments?class_id={cid}&date={DAY}', headers=HOST).get_json()


def _add(c, cid, aya, **kw):
    body = {'class_id': cid, 'session_date': DAY, 'client_id': aya, 'paid_on': DAY, **kw}
    return c.post('/api/class-payments/add', headers=HOST, json=body)


def test_guest_seats_priced_at_class_fee(world):
    c, cid, aya = world
    g = _get(c, cid)['guests_by_client'][aya]
    assert (g['seats'], g['comp_seats'], g['paid'], g['due']) == (2, 0, 0.0, 6000.0)


def test_member_free_does_not_free_the_guests(world):
    c, cid, aya = world
    assert _add(c, cid, aya, amount=0, is_comp=True).get_json()['ok']
    data = _get(c, cid)
    assert data['by_client'][aya]['comp'] is True
    assert data['guests_by_client'][aya]['due'] == 6000.0       # guests still owe


def test_guests_have_their_own_free_toggle(world):
    c, cid, aya = world
    assert _add(c, cid, aya, amount=0, is_comp=True, kind='guest', seats=2).get_json()['ok']
    data = _get(c, cid)
    assert data['guests_by_client'][aya]['due'] == 0.0 and data['guests_by_client'][aya]['comp_seats'] == 2
    assert aya not in data['by_client'] or data['by_client'][aya]['comp'] is False   # member NOT comped


def test_guest_payment_is_separate_from_member_balance(world, flask_app, provisioned_vessel):
    from vessel_engine.db import class_payments as cp
    c, cid, aya = world
    _add(c, cid, aya, amount=3000, kind='guest', seats=1)
    assert _get(c, cid)['guests_by_client'][aya]['due'] == 3000.0
    with flask_app.app_context():
        assert aya not in cp.balances(provisioned_vessel[0]) or cp.balances(provisioned_vessel[0])[aya]['paid'] == 0.0


def test_cannot_charge_more_guest_seats_than_booked_or_for_no_guests(world):
    c, cid, aya = world
    assert _add(c, cid, aya, amount=9000, kind='guest', seats=3).status_code == 400
    assert _add(c, cid, 'nobody', amount=3000, kind='guest', seats=1).status_code in (400, 404)


def test_ledger_splits_member_and_guest_money(world):
    c, cid, aya = world
    _add(c, cid, aya, amount=3000)                              # member paid
    _add(c, cid, aya, amount=6000, kind='guest', seats=2)       # guests paid at the door
    sess = _get(c, cid)['session']
    assert (sess['member_total'], sess['guest_total'], sess['payments_total']) == (3000.0, 6000.0, 9000.0)
    rows = list(csv.DictReader(io.StringIO(c.get('/api/class-payments/export.csv', headers=HOST)
                                           .get_data(as_text=True).lstrip('﻿'))))
    kinds = {(r['kind'], r['amount'], r['seats']) for r in rows if r['type'] == 'payment'}
    assert ('member', '3000.0', '') in kinds and ('guest', '6000.0', '2') in kinds

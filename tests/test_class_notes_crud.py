"""Teacher class/student notes: create, edit, delete, visibility."""
import pytest

HOST = {'Host': 'testschool.localhost'}
DAY = '2026-11-10'


@pytest.fixture(autouse=True)
def _feature_on(monkeypatch):
    """The test vessel has no class_tracker flag; enable it for these tests."""
    import vessel_engine.modules._registry as reg
    monkeypatch.setattr(reg, 'feature_enabled', lambda tenant, fid: True)


@pytest.fixture()
def owner_client(client, vessel_owner, provisioned_vessel):
    _, _, temp_pw = vessel_owner
    client.post('/login', data={'email': 'owner@testschool.local', 'password': temp_pw}, headers=HOST)
    return client


@pytest.fixture()
def setup(provisioned_vessel, flask_app):
    from vessel_engine.db import create_class, create_client
    from vessel_engine.modules.class_tracker.db import get_or_create_session
    t = provisioned_vessel[0]
    with flask_app.app_context():
        cid = create_class(t, name='Notes Lab', schedule_day='Tuesday', schedule_time='19:30')
        get_or_create_session(t, cid, '2026-11-10')  # a real session, so notes/attendance are accepted
        sid = create_client(t, full_name='Aya Sato', email='aya.n@test.local')
    return {'class_id': cid, 'student_id': sid}


def _post(c, url, **json):
    return c.post(url, headers=HOST, json=json)


def _notes(c, s):
    return c.get(f"/api/class-tracker/class-notes?class_id={s['class_id']}&date={DAY}", headers=HOST).get_json()


def test_class_note_create_load_delete(owner_client, setup):
    r = _post(owner_client, '/api/class-tracker/session-note', class_id=setup['class_id'], session_date=DAY,
              went_well='Great energy', visibility='shared')
    assert r.get_json()['ok'] is True
    note = _notes(owner_client, setup)['session_note']
    assert note['went_well'] == 'Great energy' and note['visibility'] == 'shared' and note['mine'] is True
    assert _post(owner_client, f"/api/class-tracker/session-note/{note['id']}/delete").get_json()['ok'] is True
    assert _notes(owner_client, setup)['session_note'] is None


def test_student_note_edit_visibility_and_delete(owner_client, setup):
    nid = _post(owner_client, '/api/class-tracker/student-note', class_id=setup['class_id'],
                student_id=setup['student_id'], session_date=DAY, note_text='Shy today',
                visibility='private').get_json()['note_id']
    upd = _post(owner_client, f'/api/class-tracker/student-note/{nid}/update', note_text='Opened up', visibility='shared')
    assert upd.get_json()['ok'] is True
    got = _notes(owner_client, setup)['student_notes'][setup['student_id']][0]
    assert (got['note_text'], got['visibility']) == ('Opened up', 'shared')
    assert _post(owner_client, f'/api/class-tracker/student-note/{nid}/update', note_text=' ', visibility='shared').status_code == 400
    assert _post(owner_client, f'/api/class-tracker/student-note/{nid}/update', note_text='x', visibility='public').status_code == 400
    assert _post(owner_client, f'/api/class-tracker/student-note/{nid}/delete').get_json()['ok'] is True
    assert _notes(owner_client, setup)['student_notes'] == {}


def test_missing_note_404_and_params_400(owner_client, setup):
    assert _post(owner_client, '/api/class-tracker/student-note/nope/delete').status_code == 404
    assert _post(owner_client, '/api/class-tracker/session-note/nope/delete').status_code == 404
    assert owner_client.get('/api/class-tracker/class-notes', headers=HOST).status_code == 400

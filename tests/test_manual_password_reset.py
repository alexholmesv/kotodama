"""Stage-Manager-only password resets (Improvazilla): no public route, one button, one emailed link.

Covers POST /api/person/send-reset-link, the closed /forgot-password on manual-reset vessels,
and the flag being cleared once the member picks their own password from the link.
"""
import pytest

HOST = {'Host': 'testschool.localhost'}
SM_EMAIL = 'sm@testschool.local'
SM_PASSWORD = 'StageManagerPass123!'
STUDENT_EMAIL = 'lost.keys@testschool.local'
NEW_PASSWORD = 'Brand3NewScene'


def _login(client, email, password):
    client.post('/login', data={'email': email, 'password': password}, headers=HOST)


@pytest.fixture()
def mailbox(monkeypatch):
    """Capture reset emails instead of sending them."""
    sent = []

    def fake(to_email, full_name, tenant_name, reset_url, expiry_minutes=30, vessel_config=None):
        sent.append({'to': to_email, 'url': reset_url, 'minutes': expiry_minutes})
        return True
    monkeypatch.setattr('shared_backend.services.email_service.send_password_reset_email', fake)
    return sent


@pytest.fixture()
def owner_client(client, vessel_owner):
    _, _, pw = vessel_owner
    _login(client, 'owner@testschool.local', pw)
    return client


def _create(c, email, identity, name='Someone'):
    r = c.post('/api/person/create',
               json={'name': name, 'email': email, 'identity': identity, 'password': SM_PASSWORD}, headers=HOST)
    assert r.status_code == 200
    return r.get_json()['user']['id']


def _send(c, person_id):
    return c.post('/api/person/send-reset-link', json={'person_id': person_id}, headers=HOST)


def test_student_cannot_request_a_reset_link(owner_client, mailbox):
    sid = _create(owner_client, STUDENT_EMAIL, 'student')
    owner_client.get('/logout', headers=HOST)
    _login(owner_client, STUDENT_EMAIL, SM_PASSWORD)
    assert _send(owner_client, sid).status_code == 403
    assert mailbox == []


def test_sm_sends_link_to_the_address_on_file_and_never_shows_it(owner_client, mailbox):
    sid = _create(owner_client, STUDENT_EMAIL, 'student')
    r = _send(owner_client, sid)
    body = r.get_json()
    assert r.status_code == 200 and body['ok'] is True
    assert body['sent_to'] == 'l***@testschool.local'
    assert 'reset-password' not in r.get_data(as_text=True)
    assert len(mailbox) == 1 and mailbox[0]['to'] == STUDENT_EMAIL
    assert mailbox[0]['minutes'] == 24 * 60


def test_link_lets_the_member_choose_a_password_once(owner_client, mailbox):
    sid = _create(owner_client, STUDENT_EMAIL, 'student')
    _send(owner_client, sid)
    path = mailbox[0]['url'].split('testschool.localhost', 1)[1]
    owner_client.get('/logout', headers=HOST)
    # house password is refused even on the reset form
    r = owner_client.post(path, data={'password': 'yesand123', 'password2': 'yesand123'}, headers=HOST)
    assert r.status_code == 200
    r = owner_client.post(path, data={'password': NEW_PASSWORD, 'password2': NEW_PASSWORD}, headers=HOST)
    assert r.status_code == 302 and 'reset=1' in r.headers['Location']
    # one-time: the same link is now dead
    assert 'invalid or has expired' in owner_client.get(path, headers=HOST).get_data(as_text=True)


def test_new_link_replaces_the_old_one(owner_client, mailbox):
    sid = _create(owner_client, STUDENT_EMAIL, 'student')
    _send(owner_client, sid)
    _send(owner_client, sid)
    first = mailbox[0]['url'].split('testschool.localhost', 1)[1]
    assert 'invalid or has expired' in owner_client.get(first, headers=HOST).get_data(as_text=True)


def test_unknown_person_is_404(owner_client, mailbox):
    assert _send(owner_client, 'does-not-exist').status_code == 404
    assert _send(owner_client, '').status_code == 400
    assert mailbox == []


def test_only_owner_may_reset_a_stage_manager(owner_client, mailbox):
    smid = _create(owner_client, SM_EMAIL, 'stage_manager')
    assert _send(owner_client, smid).status_code == 200          # owner: fine
    other = _create(owner_client, 'other@testschool.local', 'student')
    owner_client.get('/logout', headers=HOST)
    _login(owner_client, SM_EMAIL, SM_PASSWORD)
    assert _send(owner_client, other).status_code == 200         # SM resets a student
    assert _send(owner_client, smid).status_code == 403          # SM cannot reset an SM


def test_public_forgot_password_is_open_on_ordinary_vessels(client, vessel_owner, monkeypatch):
    # the fixture vessel ships no templates, so stub the renderer: we only test the gate
    monkeypatch.setattr('vessel_engine.routes.auth.render_vessel_template', lambda *a, **k: 'form')
    assert client.get('/forgot-password', headers=HOST).status_code == 200


def test_public_forgot_password_is_closed_on_manual_reset_vessels(client, vessel_owner, monkeypatch):
    monkeypatch.setattr('vessel_engine.password_reset.manual_reset_only', lambda tenant: True)
    assert client.get('/forgot-password', headers=HOST).status_code == 404
    assert client.post('/forgot-password', data={'email': 'a@b.c'}, headers=HOST).status_code == 404


def test_helpers():
    from vessel_engine.password_reset import manual_reset_only, mask_email
    assert manual_reset_only({'elemental_affinity': 'performing_arts_school'}) is True
    assert manual_reset_only({'elemental_affinity': 'school'}) is False
    assert manual_reset_only(None) is False
    assert mask_email('jane@gmail.com') == 'j***@gmail.com'
    assert mask_email('') == '***'


# --- the email: Improvazilla style + improv voice ------------------------------------------------

def _repo_app():
    import os
    from flask import Flask
    return Flask('mail-test', root_path=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_improvazilla_reset_email_is_styled_and_in_improv_voice(monkeypatch):
    from vessel_engine import password_reset as pr
    from shared_backend.services import email_service
    out = {}
    monkeypatch.setattr(email_service, 'send_vessel_email',
                        lambda to, subject, html, cfg=None: out.update(to=to, subject=subject, html=html) or True)
    monkeypatch.setattr(email_service, 'send_password_reset_email',
                        lambda **k: pytest.fail('generic email must not be used when the vessel has a template'))
    with _repo_app().app_context():
        ok = pr.send_reset_email({'vessel_slug': 'improvazilla', 'name': 'Improvazilla'},
                                 {'full_name': 'Pat', 'email': 'pat@example.org'},
                                 'https://x.test/reset-password/TOKEN123', 24 * 60)
    assert ok is True and out['to'] == 'pat@example.org'
    assert out['subject'] == pr.RESET_SUBJECT
    html = out['html']
    assert 'Lost your keys?' in html and 'Yes, and' in html and 'Studio Gokko presents' in html
    assert html.count('https://x.test/reset-password/TOKEN123') >= 2      # button + paste-in fallback
    assert 'style=' in html and 'class=' not in html                        # Tailwind inlined, classes stripped
    assert '24 hours' in html
    assert 'Password Reset Request' not in html                            # none of the generic wording


def test_vessel_without_an_email_template_falls_back_to_generic(monkeypatch):
    from vessel_engine import password_reset as pr
    from shared_backend.services import email_service
    seen = {}
    monkeypatch.setattr(email_service, 'send_password_reset_email', lambda **k: seen.update(k) or True)
    with _repo_app().app_context():
        ok = pr.send_reset_email({'vessel_slug': 'no-such-vessel', 'name': 'Elsewhere'},
                                 {'full_name': 'Pat', 'email': 'pat@example.org'}, 'https://x.test/r/T', 30)
    assert ok is True and seen['to_email'] == 'pat@example.org' and seen['expiry_minutes'] == 30

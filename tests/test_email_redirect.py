"""Staging safety net: EMAIL_REDIRECT_TO sends every email to one inbox; failures expose their cause."""
from shared_backend.services import email_service as es


class _Resend:
    def __init__(self, fail=False):
        self.sent, self.fail = [], fail
        self.Emails = self

    def send(self, payload):
        if self.fail:
            raise RuntimeError('domain is not verified')
        self.sent.append(payload)


def test_redirect_sends_to_one_inbox_and_names_the_original(monkeypatch):
    fake = _Resend()
    monkeypatch.setattr(es, 'get_resend', lambda cfg=None: fake)
    monkeypatch.delenv('SMTP_SERVER', raising=False)
    monkeypatch.setenv('EMAIL_REDIRECT_TO', 'me@example.org')
    assert es._send('student@school.test', 'Reset', '<p>x</p>') is True
    assert fake.sent[0]['to'] == ['me@example.org']
    assert 'student@school.test' in fake.sent[0]['subject']


def test_no_redirect_when_unset(monkeypatch):
    fake = _Resend()
    monkeypatch.setattr(es, 'get_resend', lambda cfg=None: fake)
    monkeypatch.delenv('SMTP_SERVER', raising=False)
    monkeypatch.delenv('EMAIL_REDIRECT_TO', raising=False)
    es._send('student@school.test', 'Reset', '<p>x</p>')
    assert fake.sent[0]['to'] == ['student@school.test'] and fake.sent[0]['subject'] == 'Reset'


def test_failure_records_its_cause(monkeypatch):
    monkeypatch.setattr(es, 'get_resend', lambda cfg=None: _Resend(fail=True))
    monkeypatch.delenv('SMTP_SERVER', raising=False)
    monkeypatch.delenv('EMAIL_REDIRECT_TO', raising=False)
    assert es._send('a@b.test', 'S', '<p>x</p>') is False
    assert 'domain is not verified' in es.last_send_error
    monkeypatch.setattr(es, 'get_resend', lambda cfg=None: _Resend())
    assert es._send('a@b.test', 'S', '<p>x</p>') is True
    assert es.last_send_error is None


def test_registered_test_account_mail_goes_to_the_manager_inbox(monkeypatch):
    fake = _Resend()
    monkeypatch.setattr(es, 'get_resend', lambda cfg=None: fake)
    monkeypatch.delenv('SMTP_SERVER', raising=False)
    monkeypatch.delenv('EMAIL_REDIRECT_TO', raising=False)
    monkeypatch.delenv('TEST_ACCOUNT_REDIRECT_TO', raising=False)
    monkeypatch.setenv('TEST_ACCOUNT_EMAILS', 'owner@school.test')
    es._send('owner@school.test', 'Reset', '<p>x</p>')
    assert fake.sent[0]['to'] == ['alexander.holmes@gmail.com']
    assert 'owner@school.test' in fake.sent[0]['subject']
    es._send('student@school.test', 'Reset', '<p>x</p>')
    assert fake.sent[1]['to'] == ['student@school.test']

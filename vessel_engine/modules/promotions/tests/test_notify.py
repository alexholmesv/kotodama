"""Win notices: inbox + email content, escaping, missing address, failures never raise."""
import uuid

import pytest

from shared_backend.services import email_service
from vessel_engine.modules.promotions import notify

PROMO = {"title": "Bring a <b>friend</b> free", "badge": "2-FOR-1", "cost": 40}


@pytest.fixture()
def world(provisioned_vessel, flask_app):
    from vessel_engine.db import create_client
    tenant = provisioned_vessel[0]
    with flask_app.app_context():
        email = f"{uuid.uuid4().hex[:8]}@test.local"
        yield tenant, create_client(tenant, full_name="Aya Sato", email=email), email


@pytest.fixture()
def sent(monkeypatch):
    mails = []
    monkeypatch.setattr(email_service, "_send", lambda to, subj, html, cfg=None: mails.append((to, subj, html)) or True)
    return mails


def test_win_sends_inbox_message_and_email(world, sent):
    from vessel_engine.db.comms import get_inbox_messages
    tenant, cid, email = world
    assert notify.notify_win(tenant, cid, PROMO, 60) == {"inbox": True, "email": True}
    inbox = get_inbox_messages(tenant, email)
    assert len(inbox) == 1
    assert "Yes, and..." in inbox[0]["subject"] and "2-FOR-1" in inbox[0]["body"]
    assert "40 Yes-And points" in inbox[0]["body"] and "60" in inbox[0]["body"]
    assert [m[0] for m in sent] == [email]


def test_email_escapes_staff_typed_title(world, sent):
    tenant, cid, _ = world
    notify.notify_win(tenant, cid, PROMO, 60)
    html = sent[0][2]
    assert "<b>friend</b>" not in html and "&lt;b&gt;friend&lt;/b&gt;" in html


def test_student_without_email_gets_nothing(world, sent):
    from vessel_engine.db import _db, _p
    tenant, cid, _ = world
    _db(tenant).execute(f"UPDATE {_p(tenant)}_clients SET email = '' WHERE id = ?", (cid,))
    _db(tenant).commit()
    assert notify.notify_win(tenant, cid, PROMO, 60) == {"inbox": False, "email": False}
    assert sent == []


def test_transport_failure_never_raises(world, monkeypatch):
    tenant, cid, _ = world
    monkeypatch.setattr(email_service, "_send", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("smtp down")))
    assert notify.notify_win(tenant, cid, PROMO, 60) == {"inbox": True, "email": False}


def test_email_transport_returning_false_is_reported(world, monkeypatch):
    tenant, cid, _ = world
    monkeypatch.setattr(email_service, "_send", lambda *a, **k: False)
    assert notify.notify_win(tenant, cid, PROMO, 60)["email"] is False

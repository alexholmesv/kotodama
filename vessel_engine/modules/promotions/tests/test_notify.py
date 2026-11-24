"""Win notices: inbox + email content, escaping, missing address, failures never raise."""
import os
import shutil
import uuid

import pytest

from shared_backend.services import email_service
from vessel_engine.modules.promotions import notify

PROMO = {"title": "Bring a <b>friend</b> free", "badge": "2-FOR-1", "cost": 40}
TICKET = {"code": "KQ7M2P"}


REAL_EMAIL_DIR = os.path.join(os.path.dirname(__file__), *[".."] * 4, "instances", "improvazilla", "email")


@pytest.fixture()
def world(provisioned_vessel, flask_app, tmp_path):
    """A vessel whose own email/ folder is a copy of Improvazilla's real Tailwind email files."""
    from vessel_engine.db import create_client
    if not os.path.isdir(REAL_EMAIL_DIR):
        pytest.skip("improvazilla vessel not checked out")
    tenant = provisioned_vessel[0]
    shutil.copytree(REAL_EMAIL_DIR, tmp_path / (tenant.get("vessel_slug") or tenant["slug"]) / "email")
    flask_app.config["INSTANCES_DIR"] = str(tmp_path)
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
    assert notify.notify_win(tenant, cid, PROMO, 60, TICKET) == {"inbox": True, "email": True}
    inbox = get_inbox_messages(tenant, email)
    assert len(inbox) == 1
    assert "Yes, and..." in inbox[0]["subject"] and "2-FOR-1" in inbox[0]["body"]
    assert "40 Yes-And points" in inbox[0]["body"] and "60" in inbox[0]["body"]
    assert "KQ7-M2P" in inbox[0]["body"] and "TICKET KQ7-M2P" in sent[0][2]
    assert [m[0] for m in sent] == [email]


def test_email_escapes_staff_typed_title(world, sent):
    tenant, cid, _ = world
    notify.notify_win(tenant, cid, PROMO, 60, TICKET)
    html = sent[0][2]
    assert "<b>friend</b>" not in html and "&lt;b&gt;friend&lt;/b&gt;" in html


def test_student_without_email_gets_nothing(world, sent):
    from vessel_engine.db import _db, _p
    tenant, cid, _ = world
    _db(tenant).execute(f"UPDATE {_p(tenant)}_clients SET email = '' WHERE id = ?", (cid,))
    _db(tenant).commit()
    assert notify.notify_win(tenant, cid, PROMO, 60, TICKET) == {"inbox": False, "email": False}
    assert sent == []


def test_transport_failure_never_raises(world, monkeypatch):
    tenant, cid, _ = world
    monkeypatch.setattr(email_service, "_send", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("smtp down")))
    assert notify.notify_win(tenant, cid, PROMO, 60, TICKET) == {"inbox": True, "email": False}


def test_email_transport_returning_false_is_reported(world, monkeypatch):
    tenant, cid, _ = world
    monkeypatch.setattr(email_service, "_send", lambda *a, **k: False)
    assert notify.notify_win(tenant, cid, PROMO, 60, TICKET)["email"] is False


def test_email_is_inlined_with_the_prize_as_hero(world, sent):
    tenant, cid, _ = world
    notify.notify_win(tenant, cid, PROMO, 60, TICKET)
    html = sent[0][2]
    assert "class=" not in html and "font-size:48px" in html.replace(" ", "") and "2-FOR-1" in html


def test_vessel_without_email_template_still_gets_the_inbox_message(world, sent, flask_app, tmp_path):
    tenant, cid, _ = world
    flask_app.config["INSTANCES_DIR"] = str(tmp_path / "nowhere")
    assert notify.notify_win(tenant, cid, PROMO, 60, TICKET) == {"inbox": True, "email": False}
    assert sent == []


def test_every_win_notice_string_has_a_japanese_translation_with_same_placeholders(monkeypatch):
    """The win copy is translated by msgid in the vessel catalog; a new string without a ja entry fails here."""
    import re
    from babel.support import Translations
    ja = Translations.load(os.path.join(REAL_EMAIL_DIR, "..", "translations"), ["ja"])
    if not ja._catalog:
        pytest.skip("improvazilla ja catalog not built")
    seen = []
    monkeypatch.setattr(notify, "_t", lambda msgid, **kw: seen.append(msgid) or msgid)
    notify._copy({"title": "T", "badge": "B", "cost": 40, "balance": 60, "code": "KQ7-M2P"})
    assert len(seen) == 11
    for msgid in seen + ["Hi %(name)s,", "Sent by %(brand)s.", "there"]:
        out = ja.gettext(msgid)
        assert out != msgid, f"no ja translation: {msgid[:50]}"
        assert sorted(re.findall(r"%\((\w+)\)s", out)) == sorted(re.findall(r"%\((\w+)\)s", msgid)), msgid[:50]

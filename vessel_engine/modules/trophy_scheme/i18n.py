"""Translate catalog text (names, descriptions) into the viewer's locale; English outside a request."""


def tr(msgid: str) -> str:
    try:
        from flask_babel import gettext
        return gettext(msgid)
    except Exception:  # noqa: BLE001 - never let a translation problem hide a trophy
        return msgid

"""A bare '%' in a translation crashes the page: Jinja's gettext formats every translated string with %,
so Japanese 'セッションの70%' raised "ValueError: incomplete format" on the profile page (2026-11-23).
A literal percent sign must be written '%%' in every catalog string."""
import os
import re

from babel.messages.pofile import read_po

ROOT = os.path.join(os.path.dirname(__file__), "..", "instances")
BARE_PERCENT = re.compile(r"(?<!%)%(?!%|\(|[sdif])")


def test_no_bare_percent_in_vessel_translations():
    bad = []
    for vessel in os.listdir(ROOT):
        base = os.path.join(ROOT, vessel, "translations")
        if not os.path.isdir(base):
            continue
        for lang in os.listdir(base):
            path = os.path.join(base, lang, "LC_MESSAGES", "messages.po")
            if not os.path.isfile(path):
                continue
            for message in read_po(open(path, "rb")):
                text = message.string if isinstance(message.string, str) else ""
                if message.id and BARE_PERCENT.search(text):
                    bad.append(f"{vessel}/{lang}: {message.id!r} -> {text!r}")
    assert not bad, "write a literal % as %% in translations:\n" + "\n".join(bad)

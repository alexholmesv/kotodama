"""Student Trophies section (18.5): the profile template, script, stylesheet and strings agree."""
import os
import re
import shutil
import subprocess

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
VESSEL = os.path.join(REPO, "instances", "improvazilla")


def _read(*parts):
    path = os.path.join(VESSEL, *parts)
    if not os.path.isfile(path):
        pytest.skip("improvazilla vessel not checked out")
    return open(path, encoding="utf-8").read()


def test_profile_template_parses_and_points_at_real_files():
    from jinja2 import Environment
    source = _read("templates", "profile.html")
    Environment().parse(source)
    for ref in re.findall(r"filename='([^']+)'", source):
        assert os.path.exists(os.path.join(VESSEL, "static", ref)), ref
    assert "trophies-section.js" in source and "trophies.css" in source


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_script_is_valid_javascript():
    result = subprocess.run(["node", "--check", os.path.join(VESSEL, "static", "js", "trophies-section.js")],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_every_string_is_in_the_js_dictionary_and_japanese():
    keys = set(re.findall(r"imT\('((?:[^'\\]|\\.)*)'\)", _read("static", "js", "trophies-section.js")))
    keys |= {"Nothing to grab right now. Check back soon.", "Only one winner each time", "Open now", "Up for grabs"}
    dictionary = _read("templates", "partials", "_i18n_js.html")
    po = _read("translations", "ja", "LC_MESSAGES", "messages.po")
    for key in keys:
        assert f"_('{key}')" in dictionary, f"missing in _i18n_js.html: {key}"
        assert f'msgid "{key}"' in po, f"no Japanese for: {key}"
    for key in ("TROPHIES", "UP FOR GRABS", "RECENTLY TAKEN"):
        assert f'msgid "{key}"' in po, f"no Japanese for: {key}"


def test_no_hardcoded_hex_in_trophies_css():
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", _read("static", "css", "trophies.css"))


def test_backstage_template_parses_and_every_catalog_string_has_japanese():
    from jinja2 import Environment
    from vessel_engine.modules.trophy_scheme.config import EXCLUSIVES, TROPHIES
    Environment().parse(_read("templates", "trophies.html"))
    po = _read("translations", "ja", "LC_MESSAGES", "messages.po")
    for t in TROPHIES + EXCLUSIVES:
        for text in (t["name"], t["description"]):
            assert f'msgid "{text.replace(chr(34), chr(92) + chr(34))}"\nmsgstr "' in po, f"no Japanese for: {text}"
            assert f'msgid "{text.replace(chr(34), chr(92) + chr(34))}"\nmsgstr ""\n' not in po, f"empty ja: {text}"
    assert "/backstage/trophies" in _read("templates", "partials", "_sidebar.html")

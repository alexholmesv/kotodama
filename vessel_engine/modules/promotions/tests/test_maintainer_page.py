"""The Prize Shelf (maintainer page, Phase 17.5): who may open it, and that its template, script and strings agree."""
import os
import re
import shutil
import subprocess

import pytest

from vessel_engine.modules.promotions.tests.test_routes import (  # noqa: F401 - fixtures + helpers
    HOST, STUDENT, _login, owner, world)

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
VESSEL = os.path.join(REPO, "instances", "improvazilla")


def _read(*parts):
    with open(os.path.join(VESSEL, *parts), encoding="utf-8") as fh:
        return fh.read()


class TestPageAccess:
    def test_students_cannot_open_the_page(self, world):
        owner, _ = world
        _login(owner, STUDENT)
        assert owner.get("/promotions", headers=HOST).status_code == 403

    def test_feature_off_hides_the_page(self, world, monkeypatch):
        import vessel_engine.modules._registry as registry
        monkeypatch.setattr(registry, "feature_enabled", lambda tenant, feature_id: False)
        owner, _ = world
        assert owner.get("/promotions", headers=HOST).status_code == 404


class TestAssets:
    def test_template_parses_and_points_at_real_files(self):
        from jinja2 import Environment
        source = _read("templates", "promotions.html")
        Environment().parse(source)   # syntax check; extends/includes resolve at render time
        for ref in re.findall(r"filename='([^']+)'", source):
            assert os.path.exists(os.path.join(VESSEL, "static", ref)), ref

    @pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
    def test_script_is_valid_javascript(self):
        script = os.path.join(VESSEL, "static", "js", "promotions-admin.js")
        result = subprocess.run(["node", "--check", script], capture_output=True, text=True)
        assert result.returncode == 0, result.stderr

    def test_every_imT_string_is_in_the_js_dictionary_and_in_japanese(self):
        keys = set(re.findall(r"imT\('((?:[^'\\]|\\.)*)'\)", _read("static", "js", "promotions-admin.js")))
        dictionary = _read("templates", "partials", "_i18n_js.html")
        po = _read("translations", "ja", "LC_MESSAGES", "messages.po")
        assert keys
        for key in keys:
            assert f"_('{key}')" in dictionary or f'_("{key}")' in dictionary, f"missing in _i18n_js.html: {key}"
            assert f'msgid "{key}"' in po, f"no Japanese for: {key}"

    def test_sidebar_links_to_the_page_for_stage_managers_only(self):
        sidebar = _read("templates", "partials", "_sidebar.html")
        i = sidebar.index('href="/promotions"')
        block = sidebar[sidebar.rfind("{% if", 0, i):i]
        assert "view_as_sm" in block and "'promotions'" in block

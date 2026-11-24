"""Improvazilla tables must scroll sideways inside a wrapper on phones, never squash or push the page."""
import os
import re
import shutil
import subprocess

import pytest

V = os.path.join(os.path.dirname(__file__), "..", "instances", "improvazilla")


def _read(*p):
    path = os.path.join(V, *p)
    if not os.path.isfile(path):
        pytest.skip("improvazilla vessel not checked out")
    return open(path, encoding="utf-8").read()


def test_base_loads_the_table_scroller():
    assert "js/im-table-scroll.js" in _read("templates", "base.html")


def test_table_scroller_loads_in_standard_mode_not_only_nd():
    """Regression: the include once sat inside {% if nd_mode %}, so standard mode never wrapped tables."""
    base = _read("templates", "base.html")
    i = base.index("js/im-table-scroll.js")
    before = base[:i]
    assert before.count("{% if nd_mode %}") == before.count("{% endif %}"), "scroller include is inside an nd_mode block"


def test_css_scroller_rules_exist_and_old_squash_rules_are_gone():
    css = _read("static", "css", "components.css") + _read("static", "css", "layout.css")
    assert ".im-table-scroll" in css and "overflow-x: auto" in css
    assert not re.search(r"\.im-table\s*\{\s*display:\s*block", css), "display:block on the table squashes columns"
    assert "overflow-wrap: anywhere" not in re.search(r"\.im-table td[^}]*\}", css).group(0)


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_scroller_js_parses():
    p = os.path.join(V, "static", "js", "im-table-scroll.js")
    assert subprocess.run(["node", "--check", p], capture_output=True).returncode == 0

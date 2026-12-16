"""DojoDesk vessel files: templates compile, and colours only ever come from tokens.css."""
import re
from pathlib import Path

import pytest
from jinja2 import Environment

VESSEL = Path(__file__).resolve().parent.parent / 'instances' / 'dojodesk'
HEX = re.compile(r'#[0-9a-fA-F]{3,8}\b')
TEMPLATES = sorted((VESSEL / 'templates').rglob('*.html'))
STYLED = TEMPLATES + sorted((VESSEL / 'static' / 'css').glob('*.css')) + sorted((VESSEL / 'static' / 'js').glob('*.js'))


def test_vessel_has_base_and_dashboard():
    names = {p.name for p in TEMPLATES}
    assert {'base.html', 'dashboard.html'} <= names


@pytest.mark.parametrize('path', TEMPLATES, ids=lambda p: p.name)
def test_template_compiles(path):
    env = Environment(extensions=['jinja2.ext.i18n'])
    env.parse(path.read_text(encoding='utf-8'))


@pytest.mark.parametrize('path', [p for p in STYLED if p.name != 'tokens.css'], ids=lambda p: p.name)
def test_no_hex_colours_outside_tokens(path):
    assert HEX.findall(path.read_text(encoding='utf-8')) == []


def test_css_uses_only_defined_tokens():
    tokens = (VESSEL / 'static' / 'css' / 'tokens.css').read_text(encoding='utf-8')
    defined = set(re.findall(r'(--dd-[a-z0-9-]+)\s*:', tokens))
    used = set()
    for path in STYLED:
        used |= set(re.findall(r'var\((--dd-[a-z0-9-]+)', path.read_text(encoding='utf-8')))
    assert used - defined == set()

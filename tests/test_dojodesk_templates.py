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
    assert {'base.html', 'dashboard.html', 'macros.html', 'login.html'} <= names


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
    used = {name for name in used if not name.endswith('-')}   # var(--dd-belt-{{ belt }}): built from a belt key
    assert used - defined == set()


def test_every_belt_in_the_rank_list_has_its_tokens():
    import json
    tokens = (VESSEL / 'static' / 'css' / 'tokens.css').read_text(encoding='utf-8')
    belts = {r['belt'] for r in json.loads((VESSEL / 'config.json').read_text(encoding='utf-8'))['belt_ranks']} | {'none'}
    for belt in belts:
        for suffix in ('', '-fg', '-accent'):
            assert f'--dd-belt-{belt}{suffix}:' in tokens, f'--dd-belt-{belt}{suffix}'


def test_vessel_skips_archetype_templates():
    """DojoDesk ports its own pages: an unported page is 404, never an unstyled shared dojo page."""
    import json
    assert json.loads((VESSEL / 'config.json').read_text(encoding='utf-8'))['archetype_templates'] is False

"""Improvazilla Japanese catalog: complete, compiled, and covering the English template strings."""
import os
from babel.messages.mofile import read_mo
from babel.messages.pofile import read_po

ROOT = os.path.join(os.path.dirname(__file__), '..', 'instances', 'improvazilla', 'translations')
JA = os.path.join(ROOT, 'ja', 'LC_MESSAGES')


def test_po_has_no_empty_translations():
    cat = read_po(open(os.path.join(JA, 'messages.po'), 'rb'))
    empty = [m.id for m in cat if m.id and not m.string]
    assert empty == []


def test_mo_is_compiled_and_translates():
    cat = read_mo(open(os.path.join(JA, 'messages.mo'), 'rb'))
    assert cat.get('Classes').string == 'クラス'
    assert cat.get('Scene Library').string == 'シーンライブラリ'


def test_brand_names_stay_in_english():
    cat = read_mo(open(os.path.join(JA, 'messages.mo'), 'rb'))
    assert cat.get('Improvazilla').string == 'Improvazilla'
    assert cat.get('TOKYO COMEDY STORE PRESENTS').string == 'TOKYO COMEDY STORE PRESENTS'


def test_every_template_string_is_in_catalog():
    """A newly wrapped `_('...')` string with no Japanese shows up here (rebuild with scripts/build_ja_catalog.py)."""
    import re
    cat = read_po(open(os.path.join(JA, 'messages.po'), 'rb'))
    have = {m.id for m in cat if m.id}
    tdir = os.path.join(ROOT, '..', 'templates')
    missing = set()
    for dp, _, fs in os.walk(tdir):
        for f in fs:
            if f.endswith('.html') and f != '_i18n_js.html':
                for m in re.finditer(r"\{\{\s*_\('((?:[^'\\]|\\.)*)'\)", open(os.path.join(dp, f), encoding='utf-8').read()):
                    missing.add(m.group(1).replace("\\'", "'"))
    assert sorted(x for x in missing if x not in have) == []


def test_ensemble_room_splits_challenge_prompts_from_acting_draw():
    """Challenge shuffle draws only 'Prompt' items; the acting draw owns the other categories."""
    from pathlib import Path
    src = (Path(__file__).resolve().parent.parent / 'instances/improvazilla/templates/ensemble_room.html').read_text()
    assert "pr.category === 'Prompt'" in src          # challenge picker is prompt-only
    assert 'id="im-draw"' in src and 'imDrawRoll' in src
    for cat in ('Location', 'Relationship', 'Emotion', 'Object'):
        assert f"'{cat}'" in src
    assert 'imDeployChallenge' in src and "imDrawRoll" not in src.split('async function imDeployChallenge')[1].split('}\n')[0]

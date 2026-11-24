"""Improvazilla Japanese catalog: complete, compiled, and covering the English template strings."""
from pathlib import Path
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
    assert cat.get('STUDIO GOKKO PRESENTS').string == 'STUDIO GOKKO PRESENTS'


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


def test_sidebar_follows_the_previewed_role():
    """Role switcher must change the menu: teacher/student previews lose admin groups and finances."""
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    sb = (root / 'instances/improvazilla/templates/partials/_sidebar.html').read_text()
    assert 'view_as_sm' in sb and 'view_as_teacher' in sb and 'view_as_student' in sb
    assert 'view_can_finances' in sb and 'if can_view_finances %}' not in sb
    rend = (root / 'vessel_engine/renderer.py').read_text()
    assert "'view_as_sm'" in rend and "'view_can_finances'" in rend


def test_preview_redirect_rules():
    from vessel_engine.routes._helpers import preview_redirect as pr
    assert pr('teacher', '/ensemble-room') is None and pr('teacher', '/backstage/scene-library') is None
    assert pr('teacher', '/backstage/finances') == '/ensemble-room'
    assert pr('teacher', '/performers') == '/ensemble-room' and pr('teacher', '/') == '/ensemble-room'
    assert pr('student', '/profile') is None and pr('student', '/ensemble-room') == '/profile'
    assert pr('student', '/redeem-points') is None          # Prize Draw is a student page (Profile card links to it)
    assert pr('teacher', '/redeem-points') == '/ensemble-room'
    assert pr('student', '/api/anything') is None and pr('student', '/set-locale') is None
    assert pr('stage_manager', '/backstage/finances') is None and pr('', '/performers') is None


def test_every_teacher_sidebar_link_opens_in_teacher_preview():
    """Regression: 'Open attendance' bounced back to the Ensemble Room because /attendance was not allowed."""
    import re
    from vessel_engine.routes._helpers import preview_redirect as pr
    root = Path(__file__).resolve().parent.parent / 'instances/improvazilla/templates'
    sb = (root / 'partials/_sidebar.html').read_text()
    block = sb.split("im-navgroup--performance", 1)[1].split("im-navgroup--stage", 1)[0]
    links = re.findall(r'href="(/[a-z0-9/_-]+)"', block)
    assert '/attendance' in links
    for href in links:
        assert pr('teacher', href) is None, href
    room = (root / 'ensemble_room.html').read_text()
    assert pr('teacher', re.search(r'href="(/attendance)"', room).group(1)) is None


def test_finance_access_is_hidden_while_previewing_teacher_or_student():
    from vessel_engine.auth import has_finance_access as h
    assert h({'is_owner': 1}) and h({'can_view_finances': 1}) and not h({}) and not h(None)
    assert not h({'is_owner': 1, 'previewing': 'teacher'})
    assert not h({'is_owner': 1, 'can_view_finances': 1, 'previewing': 'student'})


def test_teacher_nd_home_wiring():
    """ND teacher home: seven task buttons, step rewards, standard page hidden only for teacher + ND."""
    base = Path(__file__).resolve().parent.parent / 'instances/improvazilla/templates'
    room = (base / 'ensemble_room.html').read_text()
    home = (base / 'partials/_nd_teacher_home.html').read_text()
    assert "set nd_teacher = nd_mode" in room and "partials/_nd_teacher_home.html" in room
    for key in ('classes', 'attendance', 'notes', 'ideas', 'challenge', 'msgclass', 'msgstudent'):
        assert "id: '%s'" % key in home and 'main: true' in home
    for api in ('/api/attendance', '/api/class-tracker/session-note', '/api/challenge/deploy', '/api/teacher/message'):
        assert api in home
    assert 'ndCelebrate' in home and 'prefers-reduced-motion' in home + (base.parent / 'static/css/nd-mode.css').read_text()
    assert 'volunteer' not in home.lower()


def test_no_volunteer_leftovers_in_improvazilla_templates():
    base = Path(__file__).resolve().parent.parent / 'instances/improvazilla/templates'
    for f in ('admin.html', 'partials/_sidebar.html'):
        txt = (base / f).read_text().lower()
        assert 'volunteer' not in txt, f


def test_nd_cards_have_back_and_start_over():
    """BACK / START OVER live inside each ND card (partials/_nd_exit.html), not the top navbar."""
    base = Path(__file__).resolve().parent.parent / 'instances/improvazilla/templates'
    assert 'imNdGoBack' in (base / 'partials/_nd_exit.html').read_text()
    assert 'imNdStartOver' in (base / 'partials/_nd_exit.html').read_text()
    assert 'im-nd-back-btn' not in (base / 'base.html').read_text()
    for page in ('admin.html', 'classes.html', 'activity_log.html', 'callboard.html'):
        assert "partials/_nd_exit.html" in (base / page).read_text(), page


def test_student_nd_home_wiring():
    """ND student home: four task buttons on Profile, real endpoints, standard page hidden only in ND."""
    base = Path(__file__).resolve().parent.parent / 'instances/improvazilla/templates'
    profile = (base / 'profile.html').read_text()
    home = (base / 'partials/_nd_student_home.html').read_text()
    assert "set nd_student = nd_mode" in profile and "partials/_nd_student_home.html" in profile
    for key in ('challenge', 'vote', 'classes', 'trophies', 'msgteacher'):
        assert "id: '%s'" % key in home and 'main: true' in home
    for api in ('/api/challenge/feed', '/api/challenge/accept', '/api/challenge/submit',
                '/api/challenge/rate', '/api/student/message/send'):
        assert api in home
    assert 'ndCelebrate' in home and 'volunteer' not in home.lower()

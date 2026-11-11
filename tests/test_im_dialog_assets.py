"""Browser confirm()/alert() must not creep back into the Improvazilla UI (app-native dialogs only)."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / 'instances' / 'improvazilla'
RAW = re.compile(r'(?<![\w.])(?:window\.)?(?:alert|confirm|prompt)\s*\(')


def test_no_native_browser_dialogs_in_vessel_ui():
    offenders = []
    for path in list((ROOT / 'templates').rglob('*.html')) + [p for p in (ROOT / 'static' / 'js').glob('*.js')
                                                             if p.name != 'im-dialog.js']:
        for n, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
            if RAW.search(line) and 'imConfirm' not in line and 'imAlert' not in line:
                offenders.append(f'{path.relative_to(ROOT)}:{n}: {line.strip()[:80]}')
    assert not offenders, 'Use imConfirm/imAlert instead:\n' + '\n'.join(offenders)


def test_dialog_script_is_loaded_by_base():
    assert 'js/im-dialog.js' in (ROOT / 'templates' / 'base.html').read_text(encoding='utf-8')
    assert (ROOT / 'static' / 'js' / 'im-dialog.js').exists()


def test_i18n_helper_loads_outside_nd_mode():
    """imT must exist on every page; it once sat inside {% if nd_mode %} and broke clicks site-wide."""
    import re
    base = open('instances/improvazilla/templates/base.html', encoding='utf-8').read()
    pos = base.index('im-i18n.js')
    before = base[:pos]
    assert before.count('{% if nd_mode %}') == before.count('{% endif %}')


def test_language_switcher_is_in_top_bar_and_gated():
    base = open('instances/improvazilla/templates/base.html', encoding='utf-8').read()
    i = base.index('im-lang')
    assert 'vessel_allow_multilang' in base[i - 400:i] and '/set-locale?locale=' in base[i:i + 600]
    assert base.index('_logo.html') < i < base.index('_inbox_btn.html')

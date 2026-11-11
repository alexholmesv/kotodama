"""Every JS string in the Improvazilla dictionary must exist in messages.pot (else it never gets translated)."""
import os
import re

from babel.messages.pofile import read_po

ROOT = os.path.join(os.path.dirname(__file__), '..', 'instances', 'improvazilla')


def test_js_dictionary_keys_are_in_pot():
    js_path = os.path.join(ROOT, 'templates', 'partials', '_i18n_js.html')
    pot_path = os.path.join(ROOT, 'translations', 'messages.pot')
    if not (os.path.exists(js_path) and os.path.exists(pot_path)):
        return
    js = open(js_path, encoding='utf-8').read()
    keys = [k.replace("\\'", "'") for k in re.findall(r"^\s*'((?:[^'\\]|\\.)*)':\s*_\(", js, re.M)]
    pot = read_po(open(pot_path, 'rb'))
    missing = [k for k in keys if pot.get(k) is None]
    assert not missing, f"{len(missing)} JS strings missing from messages.pot, e.g. {missing[:5]}"

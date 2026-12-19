"""DojoDesk ships in English, Spanish and Catalan (Alex, 2026-12-16).

Guards the catalog in scripts/i18n/dojodesk_catalog.py and the compiled files built from it.
"""
import importlib.util
import json
from pathlib import Path

from babel.messages.mofile import read_mo

ROOT = Path(__file__).resolve().parent.parent
VESSEL = ROOT / 'instances' / 'dojodesk'
# Engine files whose messages DojoDesk pages show (see ENGINE_MESSAGES in the catalog).
ENGINE_SOURCES = ('routes/auth.py', 'password_policy.py', 'dojo_profile.py', 'dojo_members.py', 'db/member_profile.py',
                  'own_password.py')


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / 'i18n' / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build = _load('build_dojodesk_catalogs')
catalog = _load('dojodesk_catalog')


def test_every_template_string_has_spanish_and_catalan():
    assert build.missing_translations() == []
    for msgid, pair in {**catalog.TEMPLATE_STRINGS, **catalog.ENGINE_MESSAGES}.items():
        assert len(pair) == 2 and all(text.strip() for text in pair), msgid
    for msgid, triple in catalog.DOJO_VOICE.items():
        assert len(triple) == 3 and all(text.strip() for text in triple), msgid


def test_compiled_catalogs_are_up_to_date():
    """Run scripts/i18n/build_dojodesk_catalogs.py after changing a template or the catalog."""
    for locale in build.ALL_LOCALES:
        with open(VESSEL / 'translations' / locale / 'LC_MESSAGES' / 'messages.mo', 'rb') as handle:
            compiled = {m.id: m.string for m in read_mo(handle) if m.id}
        expected = {m.id: m.string for m in build.build_catalog(locale) if m.id}
        assert compiled == expected, locale


def test_engine_messages_still_exist_in_the_engine():
    """The templates translate these at runtime: a reworded engine message would stay English."""
    from vessel_engine.password_policy import MIN_LENGTH
    source = ''.join((ROOT / 'vessel_engine' / path).read_text(encoding='utf-8') for path in ENGINE_SOURCES)
    source = source.replace('{MIN_LENGTH}', str(MIN_LENGTH))
    for msgid in {**catalog.ENGINE_MESSAGES, **catalog.DOJO_VOICE}:
        assert msgid in source, msgid


def test_password_messages_speak_karate_not_theatre():
    """DojoDesk rewords the engine's theatre jokes in every language, English included."""
    english = build.catalog_entries('en')
    for msgid in catalog.DOJO_VOICE:
        assert english[msgid] != msgid
        for locale in build.ALL_LOCALES:
            text = build.catalog_entries(locale)[msgid].lower()
            assert 'ensemble' not in text and 'house password' not in text


def test_language_switcher_is_on():
    assert json.loads((VESSEL / 'config.json').read_text(encoding='utf-8'))['allow_multilang'] is True


def test_date_picker_follows_the_page_language():
    """Calendar month and day names in Spanish and Catalan (flatpickr calls Catalan "cat")."""
    base = (VESSEL / 'templates' / 'base.html').read_text(encoding='utf-8')
    pickers = (VESSEL / 'static' / 'js' / 'dojodesk-pickers.js').read_text(encoding='utf-8')
    assert "{'es': 'es', 'ca': 'cat'}" in base and 'flatpickr/dist/l10n/' in base
    assert "{ es: 'es', ca: 'cat' }" in pickers and 'flatpickr.localize' in pickers

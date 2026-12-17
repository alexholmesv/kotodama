#!/usr/bin/env python3
"""Write DojoDesk's catalogs (.po + .mo) from scripts/i18n/dojodesk_catalog.py.

Spanish and Catalan: every _() string in instances/dojodesk/templates plus the engine messages the
templates translate at runtime. English: only the engine messages DojoDesk rewords (DOJO_VOICE).
Writes instances/dojodesk/translations/<en|es|ca>/LC_MESSAGES/messages.{po,mo}.
Strings without a translation are listed and the script exits 1 (nothing is written).
Restart the server afterwards to load the new .mo files.

Usage (repo root):  python scripts/i18n/build_dojodesk_catalogs.py [--check]
  --check   only report missing translations, write nothing
"""
import sys
from pathlib import Path

from babel.messages.catalog import Catalog
from babel.messages.extract import extract_from_file
from babel.messages.mofile import write_mo
from babel.messages.pofile import write_po

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from dojodesk_catalog import DOJO_VOICE, ENGINE_MESSAGES, LOCALES, TEMPLATE_STRINGS  # noqa: E402

ALL_LOCALES = ('en',) + LOCALES

VESSEL = ROOT / 'instances' / 'dojodesk'


def template_msgids() -> set:
    """Every msgid marked with _() in the DojoDesk templates."""
    ids = set()
    for path in sorted((VESSEL / 'templates').glob('*.html')):
        for _line, msg, _comments, _context in extract_from_file('jinja2', str(path)):
            ids.add(msg if isinstance(msg, str) else msg[0])
    return ids


def missing_translations() -> list:
    """Template msgids with no entry in TEMPLATE_STRINGS."""
    return sorted(template_msgids() - TEMPLATE_STRINGS.keys())


def catalog_entries(locale: str) -> dict:
    """msgid -> translation for one locale ('en' holds only DojoDesk's rewordings)."""
    column = ALL_LOCALES.index(locale)
    entries = {msgid: texts[column] for msgid, texts in DOJO_VOICE.items()}
    if locale == 'en':
        return entries
    plain = {msgid: TEMPLATE_STRINGS[msgid] for msgid in template_msgids()} | ENGINE_MESSAGES
    return {msgid: texts[column - 1] for msgid, texts in plain.items()} | entries


def build_catalog(locale: str) -> Catalog:
    """A Babel catalog for one locale."""
    catalog = Catalog(locale=locale, project='DojoDesk', charset='utf-8')
    for msgid, text in sorted(catalog_entries(locale).items()):
        catalog.add(msgid, text)
    return catalog


def write_catalogs() -> None:
    """Write .po and .mo for every DojoDesk locale."""
    for locale in ALL_LOCALES:
        folder = VESSEL / 'translations' / locale / 'LC_MESSAGES'
        folder.mkdir(parents=True, exist_ok=True)
        catalog = build_catalog(locale)
        with open(folder / 'messages.po', 'wb') as handle:
            write_po(handle, catalog, width=0, omit_header=False)
        with open(folder / 'messages.mo', 'wb') as handle:
            write_mo(handle, catalog)
        print(f"{locale}: {len(catalog)} strings")


def main() -> int:
    missing = missing_translations()
    if missing:
        print("Missing from scripts/i18n/dojodesk_catalog.py:\n  " + "\n  ".join(missing))
        return 1
    if '--check' not in sys.argv:
        write_catalogs()
    return 0


if __name__ == '__main__':
    sys.exit(main())

"""Build instances/improvazilla/translations/ja/LC_MESSAGES/messages.{po,mo} from scripts/i18n/improvazilla_ja.py.

Usage (from repo root): python3 scripts/build_ja_catalog.py
Needs messages.pot (pybabel extract -F babel cfg ... instances/improvazilla/templates). Untranslated ids stay empty (English shows).
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "i18n"))
from babel.messages import Catalog
from babel.messages.mofile import write_mo
from babel.messages.pofile import read_po, write_po
from improvazilla_ja import TRANSLATIONS

ROOT = os.path.join(os.path.dirname(__file__), "..", "instances", "improvazilla", "translations")
pot = read_po(open(os.path.join(ROOT, "messages.pot"), "rb"))
cat = Catalog(locale="ja", project="Improvazilla", charset="utf-8")
missing = []
for m in pot:
    if not m.id:
        continue
    cat.add(m.id, TRANSLATIONS.get(m.id, ""))
    if m.id not in TRANSLATIONS:
        missing.append(m.id)
d = os.path.join(ROOT, "ja", "LC_MESSAGES")
os.makedirs(d, exist_ok=True)
write_po(open(os.path.join(d, "messages.po"), "wb"), cat, width=0)
write_mo(open(os.path.join(d, "messages.mo"), "wb"), cat)
print(f"{len(pot) - 1 - len(missing)} translated, {len(missing)} missing")
for x in missing:
    print("  missing:", x)

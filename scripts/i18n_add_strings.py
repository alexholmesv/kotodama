"""Add new Japanese strings to improvazilla's ja .po/.mo directly (no .pot needed).

Usage (repo root):  python3 scripts/i18n_add_strings.py strings.json
strings.json is {"English msgid": "日本語"}. Existing msgids are left alone. Also record the same
dict in scripts/i18n/improvazilla_ja.py (a JVn block) so build_ja_catalog.py keeps them once the
.pot is regenerated. Restart the server to load a new .mo.
"""
import json, os, sys
from babel.messages.mofile import write_mo
from babel.messages.pofile import read_po, write_po

LC = os.path.join(os.path.dirname(__file__), "..", "instances", "improvazilla", "translations", "ja", "LC_MESSAGES")
new = json.load(open(sys.argv[1], encoding="utf-8"))
cat = read_po(open(os.path.join(LC, "messages.po"), "rb"), locale="ja")
added = []
for msgid, text in new.items():
    if cat.get(msgid) is None:
        cat.add(msgid, text)
        added.append(msgid)
write_po(open(os.path.join(LC, "messages.po"), "wb"), cat, width=0)
write_mo(open(os.path.join(LC, "messages.mo"), "wb"), cat)
print("added", len(added), "of", len(new), "| total", len(cat))

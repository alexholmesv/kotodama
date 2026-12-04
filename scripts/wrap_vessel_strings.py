"""
One-off i18n helper for a vessel's templates: wraps hard-coded English in gettext calls.

  - static text between tags            -> {{ _('Text') }}
  - placeholder / title / aria-label    -> {{ _('Text') }}
  - {% block title %}Text{% endblock %} -> {{ _('Text') }}
  - JS messages (textContent = '...', imAlert/imConfirm options, `.error || '...'`, *Status('...'))
                                        -> imT('Text')   (looked up in window.IM_T, English fallback)
Every JS msgid is also collected into templates/partials/_i18n_js.html, which feeds window.IM_T.

Safe to re-run: already-wrapped strings are skipped. Usage:
    python scripts/wrap_vessel_strings.py improvazilla            # dry run (counts only)
    python scripts/wrap_vessel_strings.py improvazilla --apply
"""
import html
import re
import sys
from pathlib import Path

SKIP = {"IMPROVAZILLA", "IMP", "Studio Gokko", "STUDIO GOKKO", "Improvazilla", "IMPROVAZAPP", "ImprovazApp"}
LETTERS = re.compile(r"[A-Za-z]{2}")


def esc(msg: str) -> str:
    return msg.replace("\\", "\\\\").replace("'", "\\'")


def mask(text: str):
    """Hide regions we must not touch (scripts, styles, jinja) behind placeholders."""
    store = []

    def stash(m):
        store.append(m.group(0))
        return f"\x00{len(store) - 1}\x00"
    pattern = re.compile(r"<script.*?</script>|<style.*?</style>|\{#.*?#\}|\{%.*?%\}|\{\{.*?\}\}|<!--.*?-->", re.S)
    return pattern.sub(stash, text), store


def unmask(text: str, store):
    return re.sub(r"\x00(\d+)\x00", lambda m: store[int(m.group(1))], text)


def wrap_html(text: str, found: list) -> str:
    masked, store = mask(text)

    def node(m):
        raw = m.group(2)
        if "\x00" in raw:
            return m.group(0)
        msg = html.unescape(" ".join(raw.split()))
        if not LETTERS.search(msg) or msg in SKIP:
            return m.group(0)
        found.append(msg)
        lead = raw[:len(raw) - len(raw.lstrip())]
        trail = raw[len(raw.rstrip()):]
        return f"{m.group(1)}{lead}{{{{ _('{esc(msg)}') }}}}{trail}{m.group(3)}"
    masked = re.sub(r"(>)([^<>]+)(<)", node, masked)

    def attr(m):
        msg = html.unescape(m.group(2).strip())
        if "\x00" in msg or not re.search(r"[A-Za-z]{3}", msg):
            return m.group(0)
        found.append(msg)
        return f'{m.group(1)}="{{{{ _(\'{esc(msg)}\') }}}}"'
    masked = re.sub(r'\b(placeholder|title|aria-label)="([^"<>]+)"', attr, masked)
    out = unmask(masked, store)

    def block_title(m):
        msg = html.unescape(m.group(1).strip())
        if "{{" in msg or not msg:
            return m.group(0)
        found.append(msg)
        return "{% block title %}{{ _('" + esc(msg) + "') }}{% endblock %}"
    return re.sub(r"\{% block title %\}(.*?)\{% endblock %\}", block_title, out)


JS_LIT = r"'((?:[^'\\\n$]|\\.)+)'"


def wrap_js_block(js: str, found: list) -> str:
    def rep(msg):  # msg is the raw (still escaped) literal body
        text = msg.replace("\\'", "'")
        if not re.search(r"[A-Za-z]{3}", text) or "${" in text:
            return None
        found.append(text)
        return f"imT('{msg}')"

    def literal_sub(pattern, text, group_prefix=1):
        def f(m):
            r = rep(m.group(group_prefix + 1))
            return m.group(0) if r is None else m.group(1) + r + (m.group(group_prefix + 2) if m.lastindex > group_prefix + 1 else "")
        return re.sub(pattern, f, text)

    js = literal_sub(r"(textContent\s*=\s*)" + JS_LIT + r"(?=\s*[;,)\n])", js)
    js = literal_sub(r"(\.error\s*\|\|\s*)" + JS_LIT, js)
    js = literal_sub(r"(\b(?:imSuStatus|imCnStatus|slErr|imStatus)\(\s*)" + JS_LIT, js)

    def dialog(m):
        body = m.group(2)
        body = re.sub(r"(\b(?:title|message|okLabel|cancelLabel):\s*)" + JS_LIT,
                      lambda k: k.group(1) + (rep(k.group(2)) or f"'{k.group(2)}'"), body)
        return f"{m.group(1)}({{{body}}})"
    js = re.sub(r"\b(imAlert|imConfirm)\(\{(.*?)\}\)", dialog, js, flags=re.S)
    return js


def wrap_scripts(text: str, found: list) -> str:
    def f(m):
        if "src=" in m.group(1) or "application/json" in m.group(1):
            return m.group(0)
        return f"<script{m.group(1)}>{wrap_js_block(m.group(2), found)}</script>"
    return re.sub(r"<script([^>]*)>(.*?)</script>", f, text, flags=re.S)


def main():
    slug = sys.argv[1]
    apply = "--apply" in sys.argv
    tdir = Path("instances") / slug / "templates"
    all_html, all_js = [], []
    for path in sorted(tdir.rglob("*.html")):
        if path.name == "_i18n_js.html":
            continue
        src = path.read_text(encoding="utf-8")
        html_found, js_found = [], []
        out = wrap_scripts(wrap_html(src, html_found), js_found)
        print(f"{path.relative_to(tdir)}: {len(html_found)} text/attr, {len(js_found)} js")
        all_html += html_found
        all_js += js_found
        # keep strings wrapped in earlier runs / by hand (imT('...')) in the generated table
        all_js += [m.replace("\\'", "'") for m in re.findall(r"imT\('((?:[^'\\\n]|\\.)*)'\)", out)]
        if apply and out != src:
            path.write_text(out, encoding="utf-8")
    js_ids = sorted(set(all_js))
    print(f"total text msgids: {len(set(all_html))}, js msgids: {len(js_ids)}")
    if apply:
        lines = ["{# AUTO-GENERATED by scripts/wrap_vessel_strings.py — JS strings, keyed by English msgid.",
                 "   Feeds window.IM_T so imT('English') returns the active language. Do not hand-edit keys. #}",
                 '<script type="application/json" id="im-i18n">{{ {']
        for m in js_ids:
            lines.append(f"  '{esc(m)}': _('{esc(m)}'),")
        lines.append("} | tojson }}</script>")
        (tdir / "partials" / "_i18n_js.html").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

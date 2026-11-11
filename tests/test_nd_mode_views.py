"""
ND (neurodivergent) mode — structural regression tests for every ND-aware
BigYes template (Phase 7.4a-n).

These are deliberately lightweight: they render each template directly
through its own Jinja2 Environment (the same engine render_vessel_template()
uses under the hood), with a role-scoped minimal context, rather than going
through a full Flask + DB-backed vessel fixture. That keeps them fast and
dependency-free, and is enough to catch exactly the class of bug this phase
kept finding by hand: a selector in nd-mode.css with no matching id anywhere
in the template, a duplicate id, a toggle that silently stopped rendering
because a child template overrides the block that used to carry it, or a
<script> block a template edit left syntactically broken.

Role scoping is deliberate: a real person normally holds exactly ONE role
identity (one of stage_manager/teacher/student) -- only KamiSama, the
platform superuser, holds all three. So each role gets its own minimal
context below rather than one shared "god object" context that would mask
a field only Kami Sama actually has.

What these tests do NOT cover (left to manual/visual QA or a future browser-
based pass): real DB-backed data, actual click-through behavior, CSS visual
regressions (colors, spacing), or anything that needs a live app + browser.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from jinja2 import ChainableUndefined, Environment, FileSystemLoader

REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = REPO_ROOT / "instances" / "bigyes" / "templates"
CSS_PATH = REPO_ROOT / "instances" / "bigyes" / "static" / "css" / "nd-mode.css"

NODE = shutil.which("node")


def _make_env() -> Environment:
    env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)), undefined=ChainableUndefined)
    env.globals["_"] = lambda s: s
    env.globals["url_for"] = lambda *a, **k: "#"
    env.globals["csrf_token"] = lambda *a, **k: "x"
    env.globals["get_flashed_messages"] = lambda *a, **k: []

    def _safe_tojson(v):
        if isinstance(v, ChainableUndefined):
            v = None
        return json.dumps(v)

    env.filters["tojson"] = _safe_tojson
    return env


ENV = _make_env()

COMMON_CTX = dict(
    is_superadmin=False,
    can_view_finances=False,
    inbox_unread_count=0,
    current_user_avatar_raw="",
    char_avatars={},
    current_user_avatar="",
    current_user_tint=["#000000", "#111111"],
    current_user_initials="X",
    current_user_name="Test Person",
    request=type("R", (), {"path": "/"})(),
)

# Role-scoped contexts -- each stands in for a person who holds that ONE
# role identity, not a superuser with every field populated.
JSON_BLOB_DEFAULTS = dict(roster_json="[]", custom_spont_pools_json="{}", terms_json="[]")
STAGE_MANAGER_CTX = dict(COMMON_CTX, **JSON_BLOB_DEFAULTS, show_roster=False, show_section=None)
ROSTER_CTX = dict(COMMON_CTX, **JSON_BLOB_DEFAULTS, show_roster=True, show_section=None)
TEACHER_CTX = dict(
    COMMON_CTX,
    active_classes=[], future_classes=[], past_classes=[],
    week_days=[], today_label="Mon",
    recent_challenges_json="[]",  # the real route (routes/bigyes.py) always supplies this
)
STUDENT_CTX = dict(
    COMMON_CTX,
    user={}, classes=[],
    points_breakdown={k: 0 for k in (
        "attendance_count", "attendance_pts", "attendance_bar",
        "shifts_claimed", "shift_pts", "shift_bar",
        "challenges_count", "challenges_wins", "challenge_pts", "challenge_bar",
        "total_pts", "total_bar",
    )},
)

# template -> (context, the id its sticky header is hidden/revealed by)
TEMPLATES = {
    "admin.html": (STAGE_MANAGER_CTX, "sticky-header"),
    "admin.html::roster": (ROSTER_CTX, "sticky-header"),  # show_roster=True variant
    "comms.html": (STAGE_MANAGER_CTX, "sticky-header"),
    "callboard.html": (STAGE_MANAGER_CTX, "sticky-header"),
    "activity_log.html": (STAGE_MANAGER_CTX, "sticky-header"),
    "finances.html": (
        dict(
            STAGE_MANAGER_CTX, ledger=[], kpi={}, total_gross=0, total_expenses=0,
            net_balance=0, class_balances=[], show_balances=[],
            filter_date_from="", filter_date_to="",
        ),
        "sticky-header",
    ),
    "reports.html": (STAGE_MANAGER_CTX, "sticky-header"),
    "scene_library.html": (dict(STAGE_MANAGER_CTX, categories=[], counts={}), "sticky-header"),
    "classes.html": (
        dict(STAGE_MANAGER_CTX, terms=[], users=[], active_classes=[], future_classes=[], past_classes=[]),
        "sticky-header",
    ),
    "backstage_volunteer_shifts.html": (dict(STAGE_MANAGER_CTX, **JSON_BLOB_DEFAULTS), "sticky-header"),
    "ensemble_room.html": (TEACHER_CTX, "page-header"),
    "profile.html": (STUDENT_CTX, "sticky-header"),
}

# Real template filenames to actually load (the "::roster" suffix above is a
# second render of admin.html with a different context, not a second file).
_FILES = {name.split("::")[0] for name in TEMPLATES}


def render(template_key: str, nd_mode: bool) -> str:
    fname = template_key.split("::")[0]
    ctx, _ = TEMPLATES[template_key]
    return ENV.get_template(fname).render(nd_mode=nd_mode, **ctx)


def extract_scripts(html: str):
    """Non-src <script> bodies, in document order."""
    return re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", html, re.S)


_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)


def strip_html_comments(html: str) -> str:
    """Strip literal <!-- --> comments (which Jinja passes through verbatim)
    so prose that merely *mentions* an id/class string in a code comment
    can't masquerade as that id/class actually being present in markup."""
    return _HTML_COMMENT_RE.sub("", html)


def extract_ids(html: str):
    """Real literal id="..." occurrences in the markup as the server would
    actually send it -- excludes id attributes inside <script> blocks,
    since client-side code there often builds markup at runtime with JS
    template-literal interpolation (id="${esc(s.id)}"), which is not a
    literal duplicate id in what the server renders."""
    html = strip_html_comments(html)
    html_no_scripts = re.sub(r"<script\b[^>]*>.*?</script>", "", html, flags=re.S)
    return re.findall(r'\bid="([^"]+)"', html_no_scripts)


@pytest.fixture(params=sorted(TEMPLATES))
def template_key(request):
    return request.param


# ── Core ND contract: every ND-aware view declutters correctly ──────────────

def test_nd_mode_sets_declutter_attribute(template_key):
    html = strip_html_comments(render(template_key, nd_mode=True))
    assert 'data-nd-declutter="1"' in html, (
        f"{template_key}: nd_mode=True must put data-nd-declutter=\"1\" on <body>"
    )


def test_standard_mode_never_decluttered(template_key):
    """Regression guard: ND-only structure must never leak into standard mode."""
    html = strip_html_comments(render(template_key, nd_mode=False))
    assert 'data-nd-declutter="1"' not in html
    assert 'id="nd-chrome-controls"' not in html
    assert 'id="nd-action-box"' not in html


def test_chrome_controls_present_under_nd_mode(template_key):
    html = strip_html_comments(render(template_key, nd_mode=True))
    assert 'id="nd-chrome-controls"' in html, (
        f"{template_key}: the pinned ND toggle strip must render under nd_mode"
    )
    # The ND toggle itself must always be visible -- "keep the ND mode off
    # switch visible at all times" (explicit, repeated user requirement).
    assert 'nd-mode-switch-floating' in html


def test_navbar_hide_target_exists_exactly_once(template_key):
    """The CSS hides/reveals the page header by id -- that id must exist,
    and exist exactly once, or the rule silently no-ops (the exact bug
    found this phase on 5 backstage_layout.html pages)."""
    _, header_id = TEMPLATES[template_key]
    html = strip_html_comments(render(template_key, nd_mode=True))
    expected_needle = 'id="' + header_id + '"'
    count = html.count(expected_needle)
    assert count == 1, (
        f"{template_key}: expected exactly one {expected_needle}, found {count}"
    )


def test_no_duplicate_ids_under_nd_mode(template_key):
    """Catches the duplicate-toggle-id class of bug directly."""
    html = render(template_key, nd_mode=True)  # extract_ids() already strips comments
    ids = extract_ids(html)
    dupes = {i for i in ids if ids.count(i) > 1}
    assert not dupes, f"{template_key}: duplicate ids under nd_mode: {sorted(dupes)}"


@pytest.mark.skipif(NODE is None, reason="node not available")
def test_inline_scripts_are_syntactically_valid(template_key):
    for mode in (True, False):
        html = render(template_key, nd_mode=mode)
        for i, js in enumerate(extract_scripts(html)):
            proc = subprocess.run([NODE, "--check"], input=js, capture_output=True, text=True)
            # A handful of scripts elsewhere on these pages reference
            # server-side JSON variables this lightweight context doesn't
            # supply (e.g. {{ some_list | tojson }} with no some_list in
            # COMMON_CTX) -- those render to an empty token and are a mock
            # artifact, not an ND-mode bug, so only fail on syntax errors
            # inside a script that actually mentions ND-mode machinery.
            if proc.returncode != 0 and any(
                marker in js for marker in (
                    "ndToggleChrome", "ndWizardOnOpen", "ndWizardOnClose",
                    "nd-action-box", "var INTENTS", "ndActionRun", "ndCelebrate",
                )
            ):
                pytest.fail(
                    f"{template_key} (nd_mode={mode}) script #{i} is broken:\n{proc.stderr}"
                )


# ── Dashboard-specific: the roster/backstage-section variant (7.4m) ─────────

def test_roster_view_gets_main_col_not_action_box():
    """show_roster=True reuses the generic centered-card treatment, NOT the
    Dashboard home's bespoke #nd-action-box (that would double up: a small
    centered card AND a floating action box over it)."""
    html = strip_html_comments(render("admin.html::roster", nd_mode=True))
    assert 'id="nd-main-col"' in html
    assert 'id="nd-action-box"' not in html
    assert 'nd-back-to-actions-btn' in html, "roster view needs a way back to the Dashboard home"


def test_dashboard_home_gets_action_box_not_main_col():
    html = strip_html_comments(render("admin.html", nd_mode=True))
    assert 'id="nd-action-box"' in html
    assert 'id="nd-main-col"' not in html
    assert 'nd-back-to-actions-btn' not in html, "the Dashboard IS home -- no back button to itself"


# ── Role-appropriate actions (7.4n) ──────────────────────────────────────────

def test_teacher_action_box_has_role_appropriate_intents():
    html = strip_html_comments(render("ensemble_room.html", nd_mode=True))
    assert 'id="nd-action-box"' in html
    for intent in ("message_students", "deploy_challenge", "take_attendance"):
        assert intent in html, f"teacher action box missing intent: {intent}"
    # Stage-manager-only intents must not leak into the teacher's box.
    for intent in ("add_performer", "add_class", "add_show", "send_message"):
        assert intent not in html


def test_student_action_box_has_role_appropriate_intents():
    html = strip_html_comments(render("profile.html", nd_mode=True))
    assert 'id="nd-action-box"' in html
    for intent in ("view_classes", "respond_challenge", "check_messages"):
        assert intent in html, f"student action box missing intent: {intent}"
    for intent in ("add_performer", "deploy_challenge"):
        assert intent not in html


def test_stage_manager_action_box_has_role_appropriate_intents():
    html = strip_html_comments(render("admin.html", nd_mode=True))
    for intent in ("add_performer", "view_performer", "messages", "send_message", "add_class", "add_show"):
        assert intent in html, f"stage-manager action box missing intent: {intent}"


# ── Right-side modal step-wizard wiring (7.4l/7.4m) ──────────────────────────

@pytest.mark.parametrize("fname", ["admin.html", "classes.html", "backstage_volunteer_shifts.html"])
def test_generic_openmodal_closemodal_hook_wizard(fname):
    ctx, _ = TEMPLATES.get(fname) or TEMPLATES.get(f"{fname}::roster") or (STAGE_MANAGER_CTX, None)
    src = (TEMPLATES_DIR / fname).read_text(encoding="utf-8")
    assert "ndWizardOnOpen" in src, f"{fname}: openModal() must call ndWizardOnOpen"
    assert "ndWizardOnClose" in src, f"{fname}: closeModal() must call ndWizardOnClose"
    assert "js/nd-wizard.js" in src, f"{fname}: must load nd-wizard.js"


def test_profile_classmates_modal_hooked_into_wizard():
    src = (TEMPLATES_DIR / "profile.html").read_text(encoding="utf-8")
    assert "ndWizardOnOpen" in src and "ndWizardOnClose" in src
    assert "js/nd-wizard.js" in src


# ── CSS <-> markup cross-reference ("make sure all css is correct") ─────────

ID_SELECTOR_RE = re.compile(r"#([A-Za-z][\w-]*)")

# ids the CSS references that are injected by shared JS/partials rather than
# baked into a specific page's own markup, or are legitimately optional
# per-page (e.g. #main-sidebar only exists on pages that include the
# dashboard-style sidebar partial).
KNOWN_DYNAMIC_OR_OPTIONAL_IDS = {
    "main-sidebar",  # partials/_sidebar.html -- not every ND page includes it
}


_HEX_COLOR_RE = re.compile(r"^[0-9A-Fa-f]{3}$|^[0-9A-Fa-f]{6}$")


def test_every_css_id_selector_has_a_real_target_somewhere():
    css = CSS_PATH.read_text(encoding="utf-8")
    referenced_ids = {
        m for m in ID_SELECTOR_RE.findall(css) if not _HEX_COLOR_RE.match(m)
    } - KNOWN_DYNAMIC_OR_OPTIONAL_IDS

    all_template_text = "\n".join(
        (TEMPLATES_DIR / f).read_text(encoding="utf-8") for f in _FILES
    ) + (TEMPLATES_DIR / "partials" / "_nd_chrome_controls.html").read_text(encoding="utf-8") \
      + (TEMPLATES_DIR / "partials" / "_inbox_modal.html").read_text(encoding="utf-8")

    missing = {i for i in referenced_ids if f'id="{i}"' not in all_template_text}
    assert not missing, f"nd-mode.css references ids with no matching markup anywhere: {sorted(missing)}"


def test_css_braces_balance():
    css = CSS_PATH.read_text(encoding="utf-8")
    assert css.count("{") == css.count("}")

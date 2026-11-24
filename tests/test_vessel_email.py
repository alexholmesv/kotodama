"""Per-vessel Tailwind emails: render, inline, isolation between vessels, real Improvazilla template."""
import os
import shutil

import pytest

from shared_backend.services import vessel_email as ve

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REAL = os.path.join(ROOT, "instances", "improvazilla", "email")


@pytest.fixture()
def instances(tmp_path, flask_app):
    flask_app.config["INSTANCES_DIR"] = str(tmp_path)
    with flask_app.app_context():
        yield tmp_path


def _vessel(instances, slug, template, css):
    (instances / slug / "email" / "templates").mkdir(parents=True)
    (instances / slug / "email" / "templates" / "t.html").write_text(template)
    (instances / slug / "email" / "tailwind-build.css").write_text(css)


def test_classes_are_inlined_and_removed(instances):
    _vessel(instances, "a", '<p class="hdr">{{ x }}</p>', ".hdr{color:#123456;font-size:48px}")
    html = ve.render_vessel_email({"vessel_slug": "a"}, "t.html", {"x": "hi"})
    assert "color:#123456" in html and "font-size:48px" in html and "class=" not in html and "<style" not in html


def test_two_vessels_render_their_own_look(instances):
    _vessel(instances, "one", '<p class="c">x</p>', ".c{color:#AA0001}")
    _vessel(instances, "two", '<p class="c">x</p>', ".c{color:#00BB02}")
    one = ve.render_vessel_email({"vessel_slug": "one"}, "t.html", {})
    two = ve.render_vessel_email({"vessel_slug": "two"}, "t.html", {})
    assert "#AA0001".lower() in one.lower() and "#00bb02" not in one.lower()
    assert "#00bb02" in two.lower() and "#aa0001" not in two.lower()


def test_context_is_escaped(instances):
    _vessel(instances, "a", "<p>{{ x }}</p>", "")
    html = ve.render_vessel_email({"vessel_slug": "a"}, "t.html", {"x": "<script>alert(1)</script>"})
    assert "<script>" not in html and "&lt;script&gt;" in html


def test_missing_template_stylesheet_or_variable_raise_vessel_email_error(instances):
    with pytest.raises(ve.VesselEmailError):
        ve.render_vessel_email({"vessel_slug": "nobody"}, "t.html", {})
    _vessel(instances, "a", "<p>{{ missing }}</p>", "")
    with pytest.raises(ve.VesselEmailError):
        ve.render_vessel_email({"vessel_slug": "a"}, "t.html", {})
    (instances / "a" / "email" / "tailwind-build.css").unlink()
    with pytest.raises(ve.VesselEmailError):
        ve.render_vessel_email({"vessel_slug": "a"}, "t.html", {"missing": 1})


def test_engine_contains_no_vessel_brand_colours():
    """The engine renders; vessel palettes live only in each vessel's email/ folder."""
    source = open(os.path.join(ROOT, "shared_backend", "services", "vessel_email.py"), encoding="utf-8").read().upper()
    for brand in ("#BE2A1E", "#E8A724", "#F4DFA0", "#FFC629"):
        assert brand not in source


def test_real_improvazilla_prize_is_the_hero(instances):
    if not os.path.isdir(REAL):
        pytest.skip("improvazilla vessel not checked out")
    shutil.copytree(REAL, instances / "improvazilla" / "email")
    html = ve.render_vessel_email({"vessel_slug": "improvazilla"}, "promo_win.html", {
        "headline": "Yes", "presents": "Studio Gokko presents", "greeting": "Hi Aya,", "intro": ["i"], "outro": ["o"],
        "prize_label": "Your prize", "ticket_label": "TICKET KQ7-M2P", "cost_label": "40 Yes-And points",
        "spent": "spent", "balance_label": "60 left", "sent_by": "Sent by Studio Gokko.",
        "title": "Bring a friend free", "badge": "2-FOR-1", "code": "KQ7-M2P", "cost": 40, "balance": 60})
    assert "class=" not in html and "var(--" not in html and "rem;" not in html
    title_cell = html[html.index("Bring a friend free") - 300: html.index("Bring a friend free")]
    assert "font-size:48px" in title_cell.replace(" ", "")          # the prize is the biggest text in the email
    assert "40 Yes-And points" in html and "2-FOR-1" in html and "#be2a1e" in html.lower()
    # Preflight is off, so partial borders must reset the other sides explicitly (else they draw a default 3px).
    assert "border-width:0; border-bottom-width:4px" in html

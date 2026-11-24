"""shared_backend/services/vessel_email.py — per-vessel, Tailwind-styled emails.

Each vessel owns its email look in `<INSTANCES_DIR>/<slug>/email/`:
  templates/<name>.html   Jinja markup using Tailwind classes only
  tailwind-build.css      compiled by that vessel's own `email/build.sh` (committed, like its web CSS)
The engine holds NO vessel styling. At send time it renders the vessel's template and inlines the vessel's
compiled CSS into style="" attributes (mail clients ignore external stylesheets and most <style> blocks),
so restyling one vessel's emails can never change another's. Older BigYes emails in email_service.py keep
their own inline styles and do not use this module.
"""
import logging
import os

from flask import current_app
from jinja2 import Environment, FileSystemLoader, StrictUndefined, TemplateNotFound, select_autoescape

log = logging.getLogger(__name__)


class VesselEmailError(Exception):
    """The vessel has no usable email template/stylesheet for this email."""


def _email_dir(tenant: dict) -> str:
    slug = tenant.get("vessel_slug") or tenant.get("slug")
    if not slug:
        raise VesselEmailError("Tenant has no slug.")
    return os.path.join(current_app.root_path, current_app.config.get("INSTANCES_DIR", "instances"), slug, "email")


def render_vessel_email(tenant: dict, template_name: str, context: dict) -> str:
    """Render the vessel's `email/templates/<template_name>` with `context`, Tailwind CSS inlined.

    Args:
        tenant:        Vessel tenant dict (slug picks the vessel folder).
        template_name: File name inside the vessel's email/templates, e.g. "promo_win.html".
        context:       Template variables. Autoescaped; a missing variable raises instead of printing blank.

    Returns:
        HTML with all styles inlined.

    Raises:
        VesselEmailError: vessel has no such template or no compiled stylesheet, or the template is broken.
    """
    base = _email_dir(tenant)
    env = Environment(loader=FileSystemLoader(os.path.join(base, "templates")),
                      autoescape=select_autoescape(["html"]), undefined=StrictUndefined)
    try:
        html = env.get_template(template_name).render(**context)
        with open(os.path.join(base, "tailwind-build.css"), encoding="utf-8") as fh:
            css = fh.read()
    except (TemplateNotFound, FileNotFoundError) as exc:
        raise VesselEmailError(f"Missing email file for this vessel: {exc}") from exc
    except Exception as exc:  # broken template syntax / undefined variable
        raise VesselEmailError(f"Email template failed to render: {exc}") from exc
    from premailer import Premailer  # lazy: a missing package must not stop the app booting
    return Premailer(html, css_text=css, remove_classes=True, keep_style_tags=False, strip_important=True,
                     disable_validation=True, cssutils_logging_level=logging.CRITICAL).transform()

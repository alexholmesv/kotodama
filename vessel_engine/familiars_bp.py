"""Familiar hosting — subdomain resolution and static serving.

FAMILIARS.md §1.1/§1.3/§1.4, MASTER_PLAN.md 6.5.5.

Implemented as an app.before_request hook, not a traditional Blueprint (despite the
filename, kept to match MASTER_PLAN.md's naming) — this project already resolves Vessel
tenancy the same way (resolve_tenant() in app.py), since Flask's built-in subdomain
routing needs SERVER_NAME configured and doesn't fit this project's per-vessel
custom-domain support. A before_request hook keeps Familiar resolution consistent with
that existing pattern and avoids Blueprint route collisions with vessel_bp, which is
also registered with no url_prefix and would otherwise contest the same paths.
"""
import os

from flask import abort, current_app, request, g, send_from_directory, Response

from shared_backend.services.familiar_domain_service import get_familiar_by_host

# Exact value locked in FAMILIARS.md §1.4 — permissive on inline script/style so simple
# uploaded/AI-authored single-file apps work unmodified; connect-src 'self' means no
# fetch/XHR/WebSocket can reach Kotodama or a Vessel, since a Familiar is always on a
# different origin (no CORS grant exists to allow it, regardless of any blocklist).
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; "
    "connect-src 'self'; frame-ancestors 'self'; base-uri 'self'; form-action 'self'"
)

# Any path segment starting with this is private: .git, .env, .github, and so on.
HIDDEN_PREFIX = '.'


def _is_private_path(folder_path: str, relative_path: str) -> bool:
    """Tell whether a requested path must never be served (FAMILIARS.md §1.8).

    Both the requested path and its symlink-resolved target are checked, so a link with
    an innocent name cannot expose .git or a file outside the Familiar folder.

    Args:
        folder_path: the Familiar's folder, absolute or relative to the app root
        relative_path: decoded request path without its leading slash
    Returns:
        True for hidden segments, targets outside the folder, and null bytes
    """
    if '\0' in relative_path:
        return True
    root = os.path.realpath(os.path.join(current_app.root_path, folder_path))
    target = os.path.realpath(os.path.join(root, relative_path))
    # A target outside root yields a leading '..', which the hidden check also rejects.
    resolved_parts = os.path.relpath(target, root).split(os.sep)
    requested_parts = relative_path.split('/')
    return any(part.startswith(HIDDEN_PREFIX) for part in requested_parts + resolved_parts)


def resolve_and_serve_familiar():
    """Serve a Familiar's static content if the request host matches one.

    Registered in app.py as an app.before_request hook AFTER resolve_tenant(), so
    g.tenant is already known. Only acts when no Vessel matched the host — Vessels and
    Familiars share one flat subdomain namespace (FAMILIARS.md §1.1), but the slug
    uniqueness check in familiar_service.is_slug_available() guarantees a slug can never
    exist in both tables, so this two-step lookup is unambiguous: a given host resolves
    to exactly one of "Vessel," "Familiar," or "neither." The same guarantee extends to
    custom_domain (2026-08-26 addition) via is_custom_domain_available() — see
    get_familiar_by_host()'s docstring.

    X-Content-Type-Options, X-Frame-Options, Referrer-Policy, and Permissions-Policy are
    NOT set here — app.py's apply_security_headers() after_request hook already applies
    those to every response app-wide, including this one (before_request short-circuits
    routing, not the after_request chain). Only CSP is Familiar-specific, so only CSP is
    set here.

    Returns:
        A Flask Response serving the matched file (with CSP set) if this host belongs to
        a Familiar; None otherwise, letting normal Flask routing continue (Vessel routes,
        admin routes, or an eventual 404).
    """
    if g.get('tenant') is not None:
        return None  # a Vessel already claimed this host

    host = request.host.split(':')[0]

    familiar = get_familiar_by_host(host)
    if not familiar:
        return None  # not a Familiar host (by slug or custom_domain) either — let normal routing 404 it

    if familiar.get('status') == 'suspended':
        # Deactivated via the Scrying Pool (6.5.7b) — behaves as if it doesn't exist to
        # visitors; the registry row, folder, and avatar are untouched and can be
        # reactivated any time. Deliberately not distinguished from a plain 404 to avoid
        # leaking that a suspended Familiar exists at all.
        return Response('Familiar folder not found.', status=404)

    folder_path = familiar['folder_path']
    if not os.path.isdir(folder_path):
        # FAMILIARS.md §5 isolation contract: a missing folder is a dashboard warning
        # (owned by the 6.5.11 health check), never a 500 — serve a plain 404 to this
        # Familiar's own visitors instead of raising.
        return Response('Familiar folder not found.', status=404)

    # send_from_directory (Werkzeug's safe_join under the hood) already rejects path
    # traversal attempts with a 404 — no additional manual sanitization needed here.
    relative_path = request.path.lstrip('/') or 'index.html'
    if _is_private_path(folder_path, relative_path):
        abort(404)
    response = send_from_directory(folder_path, relative_path)
    response.headers['Content-Security-Policy'] = CONTENT_SECURITY_POLICY
    return response

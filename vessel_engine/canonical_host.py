"""Send visitors of a vessel's old address to its custom domain (2026-12-04).

A vessel with `custom_domain` set (e.g. improvazilla -> improvazapp.kotodamaapp.com) still
resolves at <slug>.<BASE_DOMAIN>, so old links and bookmarks keep working; this module turns
those visits into a redirect. Production only: local hosts (improvazilla.localhost, lvh.me)
are left alone so development and tests run on any host.
"""
import os

from flask import redirect


def canonical_host_redirect(tenant: dict, host: str, path: str, query: bytes, method: str):
    """Return a redirect response to the vessel's custom domain, or None to serve as usual.

    Args:
        tenant: vessels row resolved for this request
        host: request host without port
        path: request path
        query: raw query string (request.query_string)
        method: HTTP method; GET/HEAD get 301, anything else 308 so a form post keeps its body
    """
    domain = (tenant.get('custom_domain') or '').strip().lower()
    if not domain or host.lower() == domain:
        return None
    if os.environ.get('ENV', 'development') != 'production':
        return None
    target = f"https://{domain}{path}"
    if query:
        target += '?' + query.decode('latin-1')
    return redirect(target, code=301 if method in ('GET', 'HEAD') else 308)

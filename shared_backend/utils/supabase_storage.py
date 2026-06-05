"""supabase_storage.py — Supabase Storage upload helper for Kotodama.

Provides a single public function `upload_avatar` that streams a file-like
object to the configured Supabase Storage bucket and returns the permanent
public URL.  No supabase-py SDK dependency — uses plain `requests` which is
already in requirements.txt.

Required environment variables:
    SUPABASE_URL          — project URL, e.g. https://xyzxyz.supabase.co
    SUPABASE_SERVICE_KEY  — service-role key (never the anon key; gives RLS bypass)

Optional:
    SUPABASE_AVATAR_BUCKET — bucket name (default: "avatars")
"""

import os
import uuid
import requests


# ── Config ────────────────────────────────────────────────────────────────────

_SUPABASE_URL    = os.environ.get('SUPABASE_URL', '').rstrip('/')
_SERVICE_KEY     = os.environ.get('SUPABASE_SERVICE_KEY', '')
_AVATAR_BUCKET   = os.environ.get('SUPABASE_AVATAR_BUCKET', 'avatars')

_STORAGE_BASE    = f"{_SUPABASE_URL}/storage/v1/object"
_PUBLIC_BASE     = f"{_SUPABASE_URL}/storage/v1/object/public"


# ── Public API ────────────────────────────────────────────────────────────────

def is_configured() -> bool:
    """Return True if both SUPABASE_URL and SUPABASE_SERVICE_KEY are set.

    Used by callers to gracefully fall back to base64 storage when Supabase
    is not yet provisioned (e.g. local dev without .env values).
    """
    return bool(_SUPABASE_URL and _SERVICE_KEY)


def upload_avatar(file_bytes: bytes, content_type: str = 'image/jpeg') -> str:
    """Upload raw image bytes to the avatars bucket and return the public URL.

    Generates a UUID-based filename to prevent collisions and avoid exposing
    user identity in storage paths.

    Args:
        file_bytes:   Raw image data (JPEG or PNG recommended, max ~2 MB).
        content_type: MIME type string (default 'image/jpeg').

    Returns:
        Public URL string, e.g.
        "https://xyzxyz.supabase.co/storage/v1/object/public/avatars/abc123.jpg"

    Raises:
        RuntimeError: If Supabase env vars are missing or the upload request
                      returns a non-2xx status.
    """
    if not is_configured():
        raise RuntimeError(
            "Supabase is not configured. Set SUPABASE_URL and SUPABASE_SERVICE_KEY."
        )

    ext = 'jpg' if 'jpeg' in content_type else content_type.split('/')[-1]
    filename = f"{uuid.uuid4().hex}.{ext}"
    path = f"{_AVATAR_BUCKET}/{filename}"

    headers = {
        'Authorization': f'Bearer {_SERVICE_KEY}',
        'Content-Type':  content_type,
        'x-upsert':      'false',   # fail on collision (UUID makes this near-impossible)
    }

    url = f"{_STORAGE_BASE}/{path}"
    resp = requests.post(url, data=file_bytes, headers=headers, timeout=20)

    if not resp.ok:
        raise RuntimeError(
            f"Supabase upload failed [{resp.status_code}]: {resp.text[:200]}"
        )

    return f"{_PUBLIC_BASE}/{path}"


def delete_avatar(public_url: str) -> None:
    """Delete an avatar from Supabase Storage by its public URL.

    Silently ignores errors — a failed delete is non-critical.

    Args:
        public_url: The full public URL returned by a prior `upload_avatar` call.
    """
    if not is_configured():
        return

    # Extract the object path from the URL: strip the public base prefix
    prefix = f"{_PUBLIC_BASE}/{_AVATAR_BUCKET}/"
    if not public_url.startswith(prefix):
        return

    filename = public_url[len(prefix):]
    headers = {'Authorization': f'Bearer {_SERVICE_KEY}'}
    try:
        requests.delete(
            f"{_STORAGE_BASE}/{_AVATAR_BUCKET}/{filename}",
            headers=headers,
            timeout=10,
        )
    except Exception:
        pass  # non-critical — orphaned files can be cleaned up via Supabase dashboard

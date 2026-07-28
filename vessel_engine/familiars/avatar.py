"""AI avatar generation for Familiars via Pollinations.ai (FAMILIARS.md §4.2, MASTER_PLAN.md 6.5.3).

Pollinations.ai is free and keyless — a single HTTP GET with the prompt URL-encoded into
the path. See FAMILIARS.md §4.2 for the vendor research and caveats (no SLA, no account,
uptime/quality not contractually guaranteed) — that's exactly why every call here must
degrade gracefully to the shared placeholder rather than ever raising into the caller.

Storage: generated avatars save to the repo-root static/ directory (Flask's default
static endpoint), NOT kotodama_admin/static/ — see FAMILIARS.md §4.2 for why that first
draft was wrong (kotodama_admin/ has no static/ folder Flask actually serves).
"""
import os
import random
import urllib.parse

import requests

AVATAR_DIR = os.path.join('static', 'familiar_avatars')
PLACEHOLDER_ASSET_PATH = os.path.join('static', 'familiar_avatar_placeholder.svg')

POLLINATIONS_BASE_URL = 'https://image.pollinations.ai/prompt/'
GENERATION_TIMEOUT_SECONDS = 20

# Curated creature/animal list — kept short and tasteful, not an exhaustive bestiary.
# Add to this list freely; each name only needs to read naturally in _PROMPT_TEMPLATE.
SPECIES_CHOICES = [
    'raven', 'black cat', 'toad', 'moth', 'owl', 'fox',
    'crow', 'salamander', 'hare', 'spider', 'bat', 'snail',
]

# Fixed style-guide template (FAMILIARS.md §4.2) — this is what keeps every Familiar's
# avatar visually consistent. Only the {species} slot varies; never edit the rest of
# this string per-Familiar.
_PROMPT_TEMPLATE = (
    "A single {species}, rendered as a clean vector-style illustration, muted earthy "
    "palette, subtle occult and mystical linework accents, centered on a plain "
    "background, no text, no cartoon proportions, no kawaii or chibi style — tone "
    "should read as a tasteful familiar-spirit companion illustration, not a "
    "children's character."
)


def build_avatar_prompt(species: str) -> str:
    """Fill the fixed style-guide template with one species slot.

    Args:
        species: creature/animal name, e.g. "raven"

    Returns:
        The complete prompt string to send to the image-generation provider
    """
    return _PROMPT_TEMPLATE.format(species=species)


def _fetch_generated_image(prompt: str) -> bytes:
    """Request one image from Pollinations.ai for the given prompt.

    Args:
        prompt: complete prompt text (not yet URL-encoded)

    Returns:
        Raw image bytes

    Raises:
        requests.RequestException: on any network error, timeout, or non-2xx response —
            callers must catch this and fall back, never let it propagate to the user
    """
    encoded_prompt = urllib.parse.quote(prompt, safe='')
    request_url = f"{POLLINATIONS_BASE_URL}{encoded_prompt}"
    response = requests.get(request_url, timeout=GENERATION_TIMEOUT_SECONDS)
    response.raise_for_status()
    return response.content


def generate_avatar(slug: str, avatar_dir: str = AVATAR_DIR) -> dict:
    """Generate (or fall back to the shared placeholder for) a Familiar's avatar.

    Picks a random creature/animal, builds the fixed style-guide prompt, and requests
    an image from Pollinations.ai. Must never raise or block Familiar creation — any
    failure (network error, timeout, bad response) degrades to the shared placeholder
    SVG instead (FAMILIARS.md §4.2's graceful-fallback requirement).

    Args:
        slug: Familiar slug — the generated image is saved as "<slug>.png" under
            avatar_dir, entirely outside the Familiar's own familiars/<slug>/ folder
            (FAMILIARS.md §3 — the avatar is Scrying Pool UI chrome, not app content)
        avatar_dir: directory to save the generated image into (overridable for tests)

    Returns:
        dict with:
            avatar_asset_path: path to the saved image — a fresh "<slug>.png" on
                success, or the shared placeholder SVG path on failure
            avatar_generation_prompt: the exact prompt used, or None if the placeholder
                fallback was used (nothing was actually generated)
    """
    species = random.choice(SPECIES_CHOICES)
    prompt = build_avatar_prompt(species)

    try:
        image_bytes = _fetch_generated_image(prompt)
    except requests.RequestException as exc:
        print(f"[familiars.avatar] Generation failed for '{slug}', using placeholder: {exc}")
        return {
            'avatar_asset_path': PLACEHOLDER_ASSET_PATH,
            'avatar_generation_prompt': None,
        }

    os.makedirs(avatar_dir, exist_ok=True)
    asset_path = os.path.join(avatar_dir, f"{slug}.png")
    with open(asset_path, 'wb') as f:
        f.write(image_bytes)

    return {
        'avatar_asset_path': asset_path,
        'avatar_generation_prompt': prompt,
    }

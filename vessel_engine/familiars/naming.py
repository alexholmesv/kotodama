"""Procedural Familiar-name generator (FAMILIARS.md §4.1, MASTER_PLAN.md 6.5.2).

Combines a random prefix + suffix from name_fragments.json into an occult-register
name (e.g. "Abraxas"). The fragment list is data, not logic (AI_LAWS Law 5) — edit
name_fragments.json to add/curate fragments, never hardcode a new list here.

Familiar names are cosmetic display text, not unique identifiers — the `familiars`
table's uniqueness constraint is on `slug`, not `familiar_name` (see
shared_backend/services/familiar_service.py). Duplicate names across different
Familiars are expected and harmless; this module has no dedupe/state to manage.
"""
import json
import os
import random

_FRAGMENTS_PATH = os.path.join(os.path.dirname(__file__), 'name_fragments.json')


def _load_fragments() -> dict:
    """Read the prefix/suffix fragment lists from name_fragments.json.

    Returns:
        dict with 'prefixes' and 'suffixes' keys, each a list of strings

    Raises:
        FileNotFoundError: if name_fragments.json is missing
        ValueError: if the file is missing either key or either list is empty
    """
    with open(_FRAGMENTS_PATH, 'r') as f:
        fragments = json.load(f)

    prefixes = fragments.get('prefixes') or []
    suffixes = fragments.get('suffixes') or []
    if not prefixes or not suffixes:
        raise ValueError(
            f"name_fragments.json must have non-empty 'prefixes' and 'suffixes' lists "
            f"(got {len(prefixes)} prefixes, {len(suffixes)} suffixes)"
        )
    return {'prefixes': prefixes, 'suffixes': suffixes}


def generate_familiar_name() -> str:
    """Generate one procedural Familiar name (e.g. "Abraxas").

    Picks one random prefix and one random suffix from name_fragments.json and joins
    them directly (no separator — the fragments are designed to read as a single word
    when concatenated). Used by both the creation flow (6.5.4) and the edit view's
    reroll action (6.5.7); a manual override (the user typing their own name instead)
    is handled entirely by the caller — this function only ever produces a suggestion.

    Returns:
        A single generated name string, e.g. "Abraxas", "Vexith", "Morgana"
    """
    fragments = _load_fragments()
    prefix = random.choice(fragments['prefixes'])
    suffix = random.choice(fragments['suffixes'])
    return f"{prefix}{suffix}"

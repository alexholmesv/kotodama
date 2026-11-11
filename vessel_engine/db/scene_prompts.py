"""vessel_engine/db/scene_prompts.py — Scene Library: the prompt pool for live challenges.

One table per vessel, created on first use (additive, idempotent). Callers pass an open sqlite
connection `db` and prefix `p` (same convention as meetup_attendees) and commit.
"""
import json
import os
import uuid

CATEGORIES = ("Prompt", "Location", "Relationship", "Emotion", "Object")


def ensure_schema(db, p: str) -> None:
    db.execute(f"""CREATE TABLE IF NOT EXISTS {p}_scene_prompts (
        id TEXT PRIMARY KEY, text TEXT NOT NULL, category TEXT NOT NULL DEFAULT 'Prompt',
        is_active INTEGER NOT NULL DEFAULT 1, created_by TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")


def _clean(text, category):
    text = " ".join((text or "").split())
    if not text:
        raise ValueError("A prompt needs some words.")
    if len(text) > 300:
        raise ValueError("Keep it under 300 characters: a prompt, not a monologue.")
    category = (category or "Prompt").strip()
    if category not in CATEGORIES:
        raise ValueError("Pick one of the listed categories.")
    return text, category


def list_prompts(db, p: str, include_inactive: bool = True, with_owner: bool = False) -> list[dict]:
    ensure_schema(db, p)
    where = "" if include_inactive else "WHERE is_active = 1"
    rows = db.execute(f"SELECT id, text, category, is_active, created_by FROM {p}_scene_prompts {where} "
                      f"ORDER BY category, text COLLATE NOCASE").fetchall()
    out = [{"id": r[0], "text": r[1], "category": r[2], "is_active": bool(r[3])} for r in rows]
    if with_owner:
        for o, r in zip(out, rows):
            o["created_by"] = r[4]
    return out


def get_owner(db, p: str, prompt_id: str):
    """(exists, created_by) for one prompt."""
    ensure_schema(db, p)
    row = db.execute(f"SELECT created_by FROM {p}_scene_prompts WHERE id = ?", (prompt_id,)).fetchone()
    return (True, row[0]) if row else (False, None)


def can_change(identity: dict, person_id, created_by) -> bool:
    """Stage managers/owners change anything; teachers only entries they created; students nothing.

    Uses the *effective* identity_type, so an owner previewing Teacher gets teacher rights.
    """
    identity = identity or {}
    kind = (identity.get('identity_type') or '').strip().lower()
    if kind == 'teacher':
        return bool(person_id) and created_by == person_id
    if kind == 'student':
        return False
    return bool(identity.get('is_owner')) or kind in ('stage_manager', 'manager', 'owner')


def add_prompt(db, p: str, text: str, category: str, created_by: str | None = None) -> str:
    text, category = _clean(text, category)
    ensure_schema(db, p)
    pid = str(uuid.uuid4())
    db.execute(f"INSERT INTO {p}_scene_prompts (id, text, category, created_by) VALUES (?,?,?,?)",
               (pid, text, category, created_by))
    return pid


def update_prompt(db, p: str, prompt_id: str, text=None, category=None, is_active=None) -> bool:
    """Patch a prompt; returns False when it does not exist."""
    ensure_schema(db, p)
    row = db.execute(f"SELECT text, category FROM {p}_scene_prompts WHERE id = ?", (prompt_id,)).fetchone()
    if not row:
        return False
    new_text, new_cat = _clean(row[0] if text is None else text, row[1] if category is None else category)
    db.execute(f"UPDATE {p}_scene_prompts SET text = ?, category = ?, is_active = COALESCE(?, is_active) "
               f"WHERE id = ?", (new_text, new_cat, None if is_active is None else int(bool(is_active)), prompt_id))
    return True


def delete_prompt(db, p: str, prompt_id: str) -> bool:
    ensure_schema(db, p)
    cur = db.execute(f"DELETE FROM {p}_scene_prompts WHERE id = ?", (prompt_id,))
    return cur.rowcount > 0


SEED_FILENAME = "scene_prompts_seed.json"


def load_seed_file(vessel_dir: str) -> list[dict]:
    """Starter prompts a vessel ships as `scene_prompts_seed.json` ([{category, text}]); [] if it has none."""
    path = os.path.join(vessel_dir, SEED_FILENAME)
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def seed_prompts(db, p: str, items: list[dict]) -> dict:
    """Insert starter prompts (no owner), skipping any whose category + text already exist."""
    ensure_schema(db, p)
    have = {(c, " ".join(t.split()).casefold()) for c, t in
            db.execute(f"SELECT category, text FROM {p}_scene_prompts")}
    added = skipped = 0
    for it in items:
        text, category = _clean(it.get("text"), it.get("category"))
        if (category, text.casefold()) in have:
            skipped += 1
            continue
        add_prompt(db, p, text, category, None)
        have.add((category, text.casefold()))
        added += 1
    return {"added": added, "skipped": skipped}


def delete_prompts(db, p: str, prompt_ids: list[str]) -> int:
    """Delete several prompts at once; returns how many existed."""
    ensure_schema(db, p)
    ids = [i for i in dict.fromkeys(prompt_ids) if isinstance(i, str) and i]
    return sum(db.execute(f"DELETE FROM {p}_scene_prompts WHERE id = ?", (i,)).rowcount for i in ids)

"""ImprovazApp's attendance code words (instances/improvazilla/checkin_words.json, Alex 2026-12-16).

Students type the word with any case, spaces or punctuation, so no two entries may collide once those are removed.
"""
import json
from pathlib import Path

from vessel_engine.modules.self_checkin.service import normalize

WORDS_FILE = Path(__file__).resolve().parents[1] / "instances" / "improvazilla" / "checkin_words.json"


def test_word_list_is_long_and_has_no_duplicates_once_normalized():
    words = json.loads(WORDS_FILE.read_text(encoding="utf-8"))["words"]
    keys = [normalize(w) for w in words]
    assert all(keys) and len(keys) == len(set(keys)) and len(keys) >= 300

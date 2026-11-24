"""Starter Prize Draw catalogue for Improvazilla PRODUCTION (and any fresh vessel). Safe to run twice.

    python scripts/seed_prizes_production.py            # create the missing prizes
    python scripts/seed_prizes_production.py --dry-run  # show what it would create, change nothing

Adds real (untagged) prizes only: class discounts and dare tickets. It never touches students, points or
tickets, and skips any prize whose title already exists (edit prices later in Backstage -> Prizes; a prize
you rename or delete there will simply be created again if you run this again).
Module must be on first: python scripts/enable_module.py improvazilla promotions

Rules from Alex (2026-11-24): no bar, no merchandise. Only class discounts, free classes, bring-a-friend,
a free show ticket, and light dare tickets. Prices are points (students earn them as Yes-And points). The draw is random, so every
dare is its own ticket: winning "a dare" means the draw picked one of them.
"""
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv  # noqa: E402
load_dotenv(ROOT / ".env")

VESSEL = "improvazilla"
_DARE = "Hand this ticket to a classmate. In front of everyone, they must: "

PRIZES = [  # title, badge (<=24), cost, description (<=300), icon, limit_type, stock
    # ── Class discounts (percent of one class fee, so the seed survives a price change) ──
    ("A quarter off a class", "25% OFF", 8,
     "Knock a quarter off one class fee. Show this ticket to a Stage Manager.", "percent", "repeat", None),
    ("Half-price class", "50% OFF", 15,
     "Half off one class fee. Your wallet says thanks. Show this ticket to a Stage Manager.", "percent", "repeat", None),
    ("Bring a friend, half price", "FRIEND 50% OFF", 10,
     "Your friend joins one class at half price. Peer pressure, but the nice kind.", "friend", "repeat", None),
    ("Bring a friend free", "+1 FREE", 20,
     "A friend joins any class for free. Yes, And... they're in.", "friend", "repeat", None),
    ("A class on the house", "FREE CLASS", 40,
     "One class, zero yen. The big one. Show this ticket to a Stage Manager to cash it in.", "gift", "repeat", None),
    # ── Shows (Improvazilla runs professional performances) ──
    ("Free ticket to an Improvazilla show", "FREE SHOW TICKET", 30,
     "One free seat at an Improvazilla show. Watch the pros, then go be brilliant. Show this ticket to a Stage Manager.",
     "ticket", "repeat", None),
    # ── Dare tickets (gentle, silly, nobody gets embarrassed on purpose) ──
    ("Dare: the nature documentary", "DARE TICKET", 5,
     _DARE + "narrate their next scene out loud, like a nature documentary.", "ticket", "repeat", None),
    ("Dare: the opera", "DARE TICKET", 5,
     _DARE + "sing every line of their next scene, opera style. Volume is encouraged.", "ticket", "repeat", None),
    ("Dare: slow motion", "DARE TICKET", 5,
     _DARE + "play their next scene in glorious slow motion.", "ticket", "repeat", None),
    ("Dare: extremely fancy", "DARE TICKET", 5,
     _DARE + "play their next scene extremely fancy. Pinkies out, no exceptions.", "ticket", "repeat", None),
    ("Dare: whisper only", "DARE TICKET", 5,
     _DARE + "play their next scene in a whisper. The audience must lean in.", "ticket", "repeat", None),
    ("Dare: the big compliment", "DARE TICKET", 5,
     _DARE + "open their next scene with an over-the-top compliment to their scene partner.", "heart", "repeat", None),
    ("Dare: hero entrance", "DARE TICKET", 5,
     _DARE + "enter their next scene like the hero of an epic movie.", "bolt", "repeat", None),
]


def _tenant():
    from database import open_platform_db
    db = open_platform_db()
    row = db.execute("SELECT * FROM vessels WHERE vessel_slug = ?", (VESSEL,)).fetchone()
    db.close()
    if not row:
        sys.exit(f"No vessel called {VESSEL} in this database.")
    return dict(row)


def run(dry_run=False):
    from vessel_engine.modules.promotions import db as pdb
    from vessel_engine.modules._registry import feature_enabled
    tenant = _tenant()
    if not feature_enabled(tenant, "promotions"):
        print("WARNING: the promotions module is OFF for this vessel; prizes will exist but students won't see them.\n"
              "Turn it on: python scripts/enable_module.py improvazilla promotions")
    pdb.ensure_schema(tenant)
    have = {p["title"] for p in pdb.list_promotions(tenant)}
    made = skipped = 0
    for title, badge, cost, desc, icon, limit, stock in PRIZES:
        if title in have:
            skipped += 1
            continue
        print(("would create: " if dry_run else "creating: ") + f"{title}  [{badge}, {cost} pts]")
        if not dry_run:
            pdb.create_promotion(tenant, title, badge, cost, desc, icon, limit, stock)
        made += 1
    print(f"{'Would create' if dry_run else 'Created'} {made}; {skipped} already there.")


if __name__ == "__main__":
    from app import app  # the server's own Flask app (db helpers need its context)
    with app.app_context():
        run("--dry-run" in sys.argv[1:])

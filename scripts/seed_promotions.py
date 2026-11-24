"""Tagged Prize Draw demo data for browser checks (Phase 17). LOCAL dev databases only.

    python scripts/seed_promotions.py create [--email you@example.com] [--points 250]
    python scripts/seed_promotions.py cleanup

create: adds six prizes titled 'ZZ ...' (cheap to dear, one with stock 1, one once-per-student) and sets the
points of the student record with that email (default: the vessel owner's own record) to --points; the old
balance is saved in scripts/.seed_promotions_state.json. cleanup: deletes every 'ZZ ...' prize and its
redemptions and restores the saved balance. Enable the module first: python scripts/enable_module.py improvazilla promotions
"""
import json
import os
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv  # noqa: E402
load_dotenv(ROOT / ".env")

VESSEL = "improvazilla"
P = VESSEL + "_"
STATE = ROOT / "scripts" / ".seed_promotions_state.json"
if os.environ.get("RENDER") or os.environ.get("FLASK_ENV") == "production":
    sys.exit("Local only.")

PRIZES = [  # title, badge, cost, description, icon, limit_type, stock
    ("ZZ Free drink at the bar", "FREE DRINK", 30, "One drink on the house after class.", "drink", "repeat", None),
    ("ZZ Bring a friend free", "+1 FREE", 60, "A friend joins any class for free.", "friend", "repeat", None),
    ("ZZ 10% off your next class", "10% OFF", 90, "Applies to one class fee.", "percent", "once", None),
    ("ZZ Open-mic slot", "OPEN MIC", 120, "Five minutes on the Studio Gokko stage.", "mic", "repeat", 3),
    ("ZZ Studio Gokko tote bag", "FREE TOTE", 180, "Only one in the whole studio.", "gift", "repeat", 1),
    ("ZZ Own the next warm-up", "YOU LEAD", 400, "Run the warm-up for the whole class.", "crown", "once", None),
]


def _tenant():
    from database import open_platform_db
    db = open_platform_db()
    row = db.execute("SELECT * FROM vessels WHERE vessel_slug = ?", (VESSEL,)).fetchone()
    db.close()
    return dict(row)


def _owner_email():
    from database import open_platform_db
    db = open_platform_db()
    row = db.execute("SELECT p.email FROM identities i JOIN persons p ON p.id = i.person_id "
                     "WHERE i.tenant_slug = ? AND i.is_owner = 1 LIMIT 1", (VESSEL,)).fetchone()
    db.close()
    return row[0] if row else None


def _ves():
    return sqlite3.connect(ROOT / "instances" / VESSEL / f"{VESSEL}.db")


def create(email, points):
    from vessel_engine.modules.promotions import db as pdb
    email = email or _owner_email()
    ves = _ves()
    row = ves.execute(f"SELECT id, points FROM {P}clients WHERE lower(email) = lower(?)", (email,)).fetchone()
    if not row:
        sys.exit(f"No student record with email {email}. Pass --email of a student.")
    tenant = _tenant()
    pdb.ensure_schema(tenant)
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    state.setdefault(row[0], row[1] or 0)  # keep the FIRST original balance if run twice
    STATE.write_text(json.dumps(state))
    ves.execute(f"UPDATE {P}clients SET points = ? WHERE id = ?", (points, row[0]))
    ves.commit()
    have = {p["title"] for p in pdb.list_promotions(tenant)}
    made = 0
    for title, badge, cost, desc, icon, limit, stock in PRIZES:
        if title not in have:
            pdb.create_promotion(tenant, title, badge, cost, desc, icon, limit, stock)
            made += 1
    print(f"{made} prizes created; {email} now has {points} points. Log in: "
          f"http://improvazilla.localhost:5004/dev-login?email={email}&next=/redeem-points")


def cleanup():
    ves = _ves()
    ids = [r[0] for r in ves.execute(f"SELECT id FROM {P}promotions WHERE title LIKE 'ZZ %'")]
    for pid in ids:
        ves.execute(f"DELETE FROM {P}promotion_redemptions WHERE promotion_id = ?", (pid,))
        ves.execute(f"DELETE FROM {P}promotions WHERE id = ?", (pid,))
    if STATE.exists():
        for cid, pts in json.loads(STATE.read_text()).items():
            ves.execute(f"UPDATE {P}clients SET points = ? WHERE id = ?", (pts, cid))
        STATE.unlink()
    ves.commit()
    print(f"Removed {len(ids)} prizes and their tickets; points restored.")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["create"]:
        em = a[a.index("--email") + 1] if "--email" in a else None
        pt = int(a[a.index("--points") + 1]) if "--points" in a else 250
        from app import app  # the server's own Flask app (db helpers need its context)
        with app.app_context():
            create(em, pt)
    elif a[:1] == ["cleanup"]:
        cleanup()
    else:
        sys.exit(__doc__)

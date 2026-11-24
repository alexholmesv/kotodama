"""Set the Yes-And points of ONE registered test account (e.g. the owner's demo login). Safe by design.

    python scripts/set_test_points.py "$KAMISAMA_EMAIL" 500 [--dry-run]

It refuses unless the email is a registered test account (KAMISAMA_EMAIL or TEST_ACCOUNT_EMAILS) (so a real student can never be touched) and
matches exactly one member of the vessel. It changes only that member's `points` and prints before/after.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv  # noqa: E402
load_dotenv(ROOT / ".env")

VESSEL = "improvazilla"


def run(email: str, points: int, dry_run: bool) -> None:
    from database import open_platform_db
    from vessel_engine.db._helpers import _db, _p
    from vessel_engine.test_accounts import is_configured_test_email
    if not is_configured_test_email(email):
        sys.exit(f"{email} is not a registered test account. Refusing: only registered test accounts can be changed.")
    plat = open_platform_db()
    row = plat.execute("SELECT * FROM vessels WHERE vessel_slug = ?", (VESSEL,)).fetchone()
    plat.close()
    if not row:
        sys.exit(f"No vessel called {VESSEL} in this database.")
    tenant = dict(row)
    p, db = _p(tenant), _db(tenant)
    rows = db.execute(f"SELECT id, full_name, points FROM {p}_clients WHERE LOWER(email) = LOWER(?)", (email,)).fetchall()
    if len(rows) != 1:
        sys.exit(f"Expected exactly one member with that email, found {len(rows)}. Nothing changed.")
    cid, name, before = rows[0][0], rows[0][1], rows[0][2]
    print(f"{name}: {before} -> {points} points" + ("  (dry run, nothing changed)" if dry_run else ""))
    if not dry_run:
        db.execute(f"UPDATE {p}_clients SET points = ? WHERE id = ?", (points, cid))
        db.commit()
        print("Done.")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 2 or not args[1].isdigit():
        sys.exit(__doc__)
    from app import app  # the server's own Flask app (db helpers need its context)
    with app.app_context():
        run(args[0], int(args[1]), "--dry-run" in sys.argv[1:])

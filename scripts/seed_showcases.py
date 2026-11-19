"""Tagged showcase demo data for browser checks (Phase 16). LOCAL dev databases only.

    python scripts/seed_showcases.py create    # 2 classes, students at every showcase stage
    python scripts/seed_showcases.py cleanup   # delete every row this script made, by ID

Everything is tagged: classes named 'ZZ Seed ...', student emails 'zz-qa-seed-<key>@example.com'. Cleanup touches
only those rows (and the units/attendance/sign-ups/awards/inbox messages hanging off them).
Attendance goes through set_attendance, so awards and eligible inbox notices are the real ones.
Sign in as a student:  KOTODAMA_DEV_LOGIN=1 python app.py  then
http://improvazilla.localhost:5004/dev-login?email=zz-qa-seed-eligible@example.com&next=/profile
"""
import os
import sqlite3
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv  # noqa: E402
load_dotenv(ROOT / ".env")

VESSEL = "improvazilla"
P = VESSEL + "_"
EMAIL_TAG = "zz-qa-seed-%"
CLASS_TAG = "ZZ Seed%"
if os.environ.get("RENDER") or os.environ.get("FLASK_ENV") == "production":
    sys.exit("Local only.")

SATS = ["2026-10-03", "2026-10-10", "2026-10-17", "2026-10-24", "2026-10-31", "2026-11-07", "2026-11-14"]  # past
UNIT = ("ZZ Autumn unit", "2026-10-01", "2026-11-28")  # 9 Saturdays, 70% -> needs 7; 7 past + Nov 21, 28 to come
# key, name, which past Saturdays (index) were attended, override, signed up
STUDENTS = [
    ("notstarted", "ZZ Seed Not Started", [], False, False),
    ("canqualify", "ZZ Seed Can Qualify", [0, 1, 2, 4, 6], False, False),
    ("streak", "ZZ Seed Streak", [0, 1, 2, 4, 5, 6], False, False),
    ("cannot", "ZZ Seed Cannot Qualify", [0, 1], False, False),
    ("eligible", "ZZ Seed Eligible", [0, 1, 2, 3, 4, 5, 6], False, False),
    ("signedup", "ZZ Seed Signed Up", [0, 1, 2, 3, 4, 5, 6], False, True),
    ("override", "ZZ Seed Override", [0, 2], True, False),
]
CLOSED_STUDENTS = [("closedsigned", "ZZ Seed Closed Signed Up"), ("closedmissed", "ZZ Seed Closed Eligible")]


def _tenant():
    from database import open_platform_db
    db = open_platform_db()
    row = db.execute("SELECT * FROM vessels WHERE vessel_slug = ?", (VESSEL,)).fetchone()
    db.close()
    return dict(row)


def _vessel_db():
    return sqlite3.connect(ROOT / "instances" / VESSEL / f"{VESSEL}.db")


def _new_student(plat, ves, key, name, class_id):
    email = f"zz-qa-seed-{key}@example.com"
    pid, cid = str(uuid.uuid4()), str(uuid.uuid4())
    plat.execute("INSERT INTO persons(id,email,password_hash,full_name,role) VALUES(?,?,?,?, 'tenant_user')",
                 (pid, email, "!unusable-qa", name))
    plat.execute("INSERT INTO identities(id,person_id,tenant_slug,identity_type,is_owner,can_view_finances) "
                 "VALUES(?,?,?,?,0,0)", (str(uuid.uuid4()), pid, VESSEL, "student"))
    ves.execute(f"INSERT INTO {P}clients(id,full_name,email,identity,role_type,is_active) VALUES(?,?,?,?,?,1)",
                (cid, name, email, "student", "Patron"))
    ves.execute(f"INSERT INTO {P}enrollments(id,client_id,class_id) VALUES(?,?,?)",
                (str(uuid.uuid4()), cid, class_id))
    return cid


def _new_class(ves, name):
    cid = "cls_zzseed_" + uuid.uuid4().hex[:6]
    ves.execute(f"INSERT INTO {P}classes(id,name,instructor,schedule_day,schedule_time,fee,is_active,created_at) "
                "VALUES(?,?,?,?,?,?,1,datetime('now'))", (cid, name, "Chris Wells", "Saturday", "18:00", "¥3,000"))
    return cid


def create():
    from app import app  # noqa: E402  (the server's own Flask app)
    from vessel_engine.db.attendance_state import set_attendance
    from vessel_engine.modules.showcases import db as sdb
    from vessel_engine.modules.showcases import showcase_db as sc
    from vessel_engine.modules.showcases.signup_service import apply_override, sign_up
    tenant = _tenant()
    plat = sqlite3.connect(ROOT / "kotodama.db")
    ves = _vessel_db()
    if ves.execute(f"SELECT 1 FROM {P}classes WHERE name LIKE ?", (CLASS_TAG,)).fetchone():
        sys.exit("Seed data already exists. Run cleanup first.")
    open_id, closed_id = _new_class(ves, "ZZ Seed Showcase Class"), _new_class(ves, "ZZ Seed Closed Class")
    ids = {key: _new_student(plat, ves, key, name, open_id) for key, name, *_ in STUDENTS}
    closed_ids = {key: _new_student(plat, ves, key, name, closed_id) for key, name in CLOSED_STUDENTS}
    plat.commit()
    ves.commit()
    ves.close()
    with app.app_context():
        for cls in (open_id, closed_id):
            sdb.set_has_showcases(tenant, cls, True)
        unit = sdb.create_unit(tenant, open_id, *UNIT)
        closed_unit = sdb.create_unit(tenant, closed_id, "ZZ Closed unit", "2026-10-01", "2026-11-28")
        for key, _name, attended, override, signed in STUDENTS:
            for i, day in enumerate(SATS):
                set_attendance(tenant, ids[key], open_id, "present" if i in attended else "absent", day)
            if override:
                apply_override(tenant, unit["id"], ids[key], True, "zz-seed")
        for key in ("closedsigned", "closedmissed"):
            for day in SATS:
                set_attendance(tenant, closed_ids[key], closed_id, "present", day)
        sc.save_showcase(tenant, unit["id"], "2026-12-12", "Tokyo Comedy Store", "Doors 18:30. Bring a friend!")
        sc.save_showcase(tenant, closed_unit["id"], None, "Studio A", "Sign-ups closed: the cast is set.")
        for key in ("signedup",):
            assert sign_up(tenant, unit["id"], ids[key]), "sign-up failed"
        assert sign_up(tenant, closed_unit["id"], closed_ids["closedsigned"]), "sign-up failed"
        sc.set_signups_closed(tenant, closed_unit["id"], True)
    print("created: classes ZZ Seed Showcase Class / ZZ Seed Closed Class, 9 students zz-qa-seed-*@example.com")


def cleanup():
    plat = sqlite3.connect(ROOT / "kotodama.db")
    ves = _vessel_db()
    marks = lambda n: ",".join("?" * n)  # noqa: E731
    persons = [r[0] for r in plat.execute("SELECT id FROM persons WHERE email LIKE ?", (EMAIL_TAG,))]
    clients = [r[0] for r in ves.execute(f"SELECT id FROM {P}clients WHERE email LIKE ?", (EMAIL_TAG,))]
    emails = [r[0] for r in ves.execute(f"SELECT email FROM {P}clients WHERE email LIKE ?", (EMAIL_TAG,))]
    classes = [r[0] for r in ves.execute(f"SELECT id FROM {P}classes WHERE name LIKE ?", (CLASS_TAG,))]
    units = [r[0] for c in classes for r in ves.execute(f"SELECT id FROM {P}showcase_units WHERE class_id = ?", (c,))]

    def delete(db, table, col, values):
        db.executemany(f"DELETE FROM {table} WHERE {col} = ?", [(v,) for v in values])
        print(f"  {table}: {len(values)}")

    for t in ("showcase_signups", "showcase_overrides", "showcase_awards"):
        delete(ves, P + t, "unit_id", units)
    delete(ves, P + "showcases", "unit_id", units)
    delete(ves, P + "showcase_units", "id", units)
    for t in ("attendance", "enrollments"):
        delete(ves, P + t, "class_id", classes)
    delete(ves, P + "inbox", "recipient_email", emails)
    delete(ves, P + "clients", "id", clients)
    delete(ves, P + "classes", "id", classes)
    if persons:
        delete(plat, "identities", "person_id", persons)
        delete(plat, "persons", "id", persons)
    plat.commit()
    ves.commit()


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    {"create": create, "cleanup": cleanup}.get(cmd, lambda: sys.exit(__doc__))()

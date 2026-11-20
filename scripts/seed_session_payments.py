"""
seed_session_payments.py — Seed LOCAL per-session payments + room expenses for Improvazilla.

Fees are paid per session (owner, 2026-11-20). For every counted attendance (present/late) in the
last 6 weeks this adds a payment of the class fee for about 3 in 4 students, comps one in twelve,
and leaves the rest unpaid so "Outstanding" has something to show. Each session with attendance
also gets a room expense of 5,000 yen.

Run from the kotodama project root:
  source venv/bin/activate
  python scripts/seed_session_payments.py create      # backup, then seed
  python scripts/seed_session_payments.py cleanup     # remove only the rows this script added

Safety:
  * LOCAL ONLY — refuses to run when RENDER / FLASK_ENV=production is set.
  * Backs up the vessel DB (sqlite backup API) to backups/seed_session_payments_<ts>/ first.
  * Additive and idempotent: fixed ids + INSERT OR IGNORE; existing rows are never changed.
  * cleanup deletes only rows whose id starts with 'seedpay:' (payments) or whose
    updated_by is 'seed-session-payments' (session finance).
"""
import os
import re
import sqlite3
import sys
import uuid
import zlib
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

P = 'improvazilla'
VESSEL_DB = ROOT / 'instances' / 'improvazilla' / 'improvazilla.db'
WEEKS = 6
ROOM_COST = 5000.0
SEED_BY = 'seed-session-payments'
NS = uuid.UUID('3b1f2f58-6d0a-4a55-9e0e-6c1f5d7a9b11')


def _guard():
    if os.environ.get('RENDER') or os.environ.get('FLASK_ENV') == 'production':
        raise SystemExit('Refusing to run: this is a LOCAL-only script.')


def _fee(raw):
    cleaned = re.sub(r'[^0-9.]', '', str(raw or ''))
    return float(cleaned) if cleaned else 0.0


def _backup():
    import shutil
    import tempfile
    dest = ROOT / 'backups' / f'seed_session_payments_{datetime.now():%Y%m%d_%H%M%S}'
    dest.mkdir(parents=True, exist_ok=True)
    # Back up to a temp file first (sqlite's backup API can fail writing straight onto some mounted
    # folders), then copy the finished file into backups/.
    with tempfile.TemporaryDirectory() as tmp:
        tmp_db = Path(tmp) / VESSEL_DB.name
        src = sqlite3.connect(VESSEL_DB)
        dst = sqlite3.connect(tmp_db)
        src.backup(dst)
        src.close()
        dst.close()
        shutil.copy2(tmp_db, dest / VESSEL_DB.name)
    if not (dest / VESSEL_DB.name).exists():
        raise SystemExit('Backup failed; nothing was changed.')
    print(f'Backup written to {dest}')


def create():
    _guard()
    _backup()
    from vessel_engine.db import class_payments as cp
    db = sqlite3.connect(VESSEL_DB)
    db.row_factory = sqlite3.Row
    cp.ensure_schema(db, P)
    since = (date.today() - timedelta(weeks=WEEKS)).isoformat()
    day = "COALESCE(a.session_date, date(a.checked_in_at))"
    rows = db.execute(
        f"SELECT DISTINCT a.client_id, a.class_id, {day} AS d, cl.fee AS fee "
        f"FROM {P}_attendance a JOIN {P}_classes cl ON cl.id = a.class_id "
        f"WHERE a.notes IN ('present','late') AND {day} >= ?", (since,)).fetchall()
    added_pay = added_fin = 0
    sessions = set()
    for r in rows:
        key = f'{r["client_id"]}:{r["class_id"]}:{r["d"]}'
        fee = _fee(r['fee'])
        sessions.add((r['class_id'], r['d']))
        bucket = zlib.crc32(key.encode()) % 12      # deterministic: 0 = comped, 1-9 = paid, 10-11 = unpaid
        if bucket >= 10 or fee <= 0:
            continue
        comp = bucket == 0
        cur = db.execute(
            f"INSERT OR IGNORE INTO {P}_class_payments "
            f"(id, class_id, session_date, client_id, amount, paid_on, note, is_comp, created_by, created_at, kind, seats) "
            f"VALUES (?,?,?,?,?,?,?,?,?,?,'member',1)",
            (f'seedpay:{uuid.uuid5(NS, key)}', r['class_id'], r['d'], r['client_id'],
             0.0 if comp else fee, r['d'], 'Seeded test payment', int(comp), SEED_BY,
             datetime.now().isoformat(timespec='seconds')))
        added_pay += cur.rowcount
    for cid, d in sorted(sessions):
        cur = db.execute(
            f"INSERT OR IGNORE INTO {P}_session_finance (class_id, session_date, manual_revenue, expenses, expense_note, updated_by, updated_at) "
            f"VALUES (?,?,NULL,?,?,?,?)",
            (cid, d, ROOM_COST, 'Room rental (seeded)', SEED_BY, datetime.now().isoformat(timespec='seconds')))
        added_fin += cur.rowcount
    db.commit()
    db.close()
    print(f'Added {added_pay} payments and {added_fin} session expense rows.')


def cleanup():
    _guard()
    db = sqlite3.connect(VESSEL_DB)
    a = db.execute(f"DELETE FROM {P}_class_payments WHERE id LIKE 'seedpay:%'").rowcount
    b = db.execute(f"DELETE FROM {P}_session_finance WHERE updated_by = ?", (SEED_BY,)).rowcount
    db.commit()
    db.close()
    print(f'Removed {a} payments and {b} session expense rows.')


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'create':
        create()
    elif cmd == 'cleanup':
        cleanup()
    else:
        raise SystemExit('Usage: python scripts/seed_session_payments.py create|cleanup')

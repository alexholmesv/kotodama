"""
Remove the fake test data created by scripts/seed_improvazilla.py (and the QA rows made while
testing) from the LOCAL Improvazilla databases. Real data is untouched: Meetup-synced classes
have ids like cls_xxxxxxxx, the owner/KamiSama account lives only in the platform DB, and the
activity log + default terms are left alone.

Default is a DRY RUN that prints exactly what would be deleted. Nothing changes unless you pass
--apply, which first copies both DBs into backups/ (sqlite backup API) and then deletes inside a
single transaction (rolled back on any error).

Usage:
    python scripts/remove_seed_improvazilla.py            # dry run
    python scripts/remove_seed_improvazilla.py --apply    # backup + delete
"""
import argparse
import hashlib
import re
import shutil
import sqlite3
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from seed_improvazilla import BACKUP_ROOT, PLATFORM_DB, PREFIX, VESSEL_DB, refuse_in_production  # noqa: E402

UUID5 = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-5[0-9a-f]{3}-[0-9a-f]{4}-[0-9a-f]{12}$')
# QA rows created by hand while testing (not uuid5): matched by exact email.
QA_EMAILS = {'test.performer.qa@example.com', 'qa.test@improvazilla.local'}
KEEP_EMAILS = {'admin@improvazilla.com'}


def _t(name: str) -> str:
    return f'{PREFIX}_{name}'


def _marks(values) -> str:
    return ', '.join('?' for _ in values) or 'NULL'


def _uuid5_ids(db, table: str) -> list[str]:
    return [r[0] for r in db.execute(f'SELECT id FROM {_t(table)}') if r[0] and UUID5.match(str(r[0]))]


def collect_targets(db) -> dict:
    """Work out the id/email sets to remove. Pure reads."""
    clients = db.execute(f'SELECT id, email FROM {_t("clients")}').fetchall()
    seeded_clients = [c for c in clients if UUID5.match(str(c[0])) or (c[1] or '').lower() in QA_EMAILS]
    class_ids = _uuid5_ids(db, 'classes')
    session_ids = [r[0] for r in db.execute(
        f'SELECT id FROM {_t("class_sessions")} WHERE class_id IN ({_marks(class_ids)})', class_ids)]
    emails = [(c[1] or '').lower() for c in seeded_clients if c[1]]
    challenge_ids = list(dict.fromkeys(_uuid5_ids(db, 'challenges') + [r[0] for r in db.execute(
        f'SELECT id FROM {_t("challenges")} WHERE class_id IN ({_marks(class_ids)}) '
        f'OR LOWER(posted_by) IN ({_marks(emails)})', class_ids + emails)]))
    return {'clients': [c[0] for c in seeded_clients], 'emails': emails, 'classes': class_ids,
            'sessions': session_ids, 'challenges': challenge_ids}


def build_deletes(db, tg: dict) -> list[tuple[str, str, list]]:
    """(label, sql, params) in dependency order."""
    c, e, k, s, ch = tg['clients'], tg['emails'], tg['classes'], tg['sessions'], tg['challenges']
    inbox_ids = [r[0] for r in db.execute(
        f'SELECT id FROM {_t("inbox")} WHERE LOWER(sender_email) IN ({_marks(e)}) '
        f'OR LOWER(recipient_email) IN ({_marks(e)})', e + e)]
    tap_ids = _uuid5_ids(db, 'wealth_tapestry')
    return [
        ('challenge_ratings', f'DELETE FROM {_t("challenge_ratings")} WHERE challenge_id IN ({_marks(ch)}) OR LOWER(rater_email) IN ({_marks(e)})', ch + e),
        ('challenge_responses', f'DELETE FROM {_t("challenge_responses")} WHERE challenge_id IN ({_marks(ch)}) OR LOWER(student_email) IN ({_marks(e)})', ch + e),
        ('challenges', f'DELETE FROM {_t("challenges")} WHERE id IN ({_marks(ch)})', ch),
        ('self_eval_responses', f'DELETE FROM {_t("self_eval_responses")} WHERE student_id IN ({_marks(c)}) OR session_id IN ({_marks(s)})', c + s),
        ('student_notes', f'DELETE FROM {_t("student_notes")} WHERE student_id IN ({_marks(c)}) OR session_id IN ({_marks(s)})', c + s),
        ('session_notes', f'DELETE FROM {_t("session_notes")} WHERE session_id IN ({_marks(s)}) OR teacher_id IN ({_marks(c)})', s + c),
        ('attendance', f'DELETE FROM {_t("attendance")} WHERE client_id IN ({_marks(c)}) OR class_id IN ({_marks(k)})', c + k),
        ('enrollments', f'DELETE FROM {_t("enrollments")} WHERE client_id IN ({_marks(c)}) OR class_id IN ({_marks(k)})', c + k),
        ('member_payments', f'DELETE FROM {_t("member_payments")} WHERE client_id IN ({_marks(c)})', c),
        ('wealth_tapestry', f'DELETE FROM {_t("wealth_tapestry")} WHERE client_id IN ({_marks(c)}) OR id IN ({_marks(tap_ids)})', c + tap_ids),
        ('trophies', f'DELETE FROM {_t("trophies")} WHERE LOWER(client_email) IN ({_marks(e)})', e),
        ('inbox_replies', f'DELETE FROM {_t("inbox_replies")} WHERE message_id IN ({_marks(inbox_ids)}) OR LOWER(sender_email) IN ({_marks(e)})', inbox_ids + e),
        ('inbox', f'DELETE FROM {_t("inbox")} WHERE id IN ({_marks(inbox_ids)})', inbox_ids),
        ('callboard_log', f'DELETE FROM {_t("callboard_log")} WHERE LOWER(sender_email) IN ({_marks(e)}) OR LOWER(subject) LIKE ?', e + ['%qa%']),
        ('class_sessions', f'DELETE FROM {_t("class_sessions")} WHERE class_id IN ({_marks(k)})', k),
        ('classes', f'DELETE FROM {_t("classes")} WHERE id IN ({_marks(k)})', k),
        ('clients', f'DELETE FROM {_t("clients")} WHERE id IN ({_marks(c)})', c),
    ]


def count_rows(db, sql: str, params: list) -> int:
    """Count what a DELETE would remove by rewriting it to SELECT COUNT(*)."""
    return db.execute(sql.replace('DELETE FROM', 'SELECT COUNT(*) FROM', 1), params).fetchone()[0]


def platform_targets(pdb, emails: list[str]) -> tuple[list[str], list[str]]:
    """(person_ids to delete, identity_ids to delete) for the test accounts.

    A person is removed only if their sole identity is this vessel's; KamiSama/admin is never touched.
    """
    wanted = [e for e in emails if e not in KEEP_EMAILS]
    persons = pdb.execute(f'SELECT id, email FROM persons WHERE LOWER(email) IN ({_marks(wanted)})', wanted).fetchall()
    person_ids, identity_ids = [], []
    for pid, _email in persons:
        others = pdb.execute("SELECT COUNT(*) FROM identities WHERE person_id = ? AND tenant_slug != ?",
                             (pid, PREFIX)).fetchone()[0]
        identity_ids += [r[0] for r in pdb.execute(
            "SELECT id FROM identities WHERE person_id = ? AND tenant_slug = ?", (pid, PREFIX))]
        if not others:
            person_ids.append(pid)
    return person_ids, identity_ids


def safe_backup() -> Path:
    """Back up both DBs. The sqlite backup API can fail (disk I/O error) when writing straight
    onto some mounted folders, so snapshot into a local temp dir first, then copy and verify."""
    target = BACKUP_ROOT / f'remove_seed_improvazilla_{datetime.now():%Y%m%d_%H%M%S_%f}'
    with tempfile.TemporaryDirectory() as tmp:
        for src_path in (PLATFORM_DB, VESSEL_DB):
            src = sqlite3.connect(f'file:{src_path}?mode=ro', uri=True)
            dst = sqlite3.connect(str(Path(tmp) / Path(src_path).name))
            src.backup(dst)
            dst.close()
            src.close()
        target.mkdir(parents=True, exist_ok=False)
        for snap in Path(tmp).iterdir():
            shutil.copy2(snap, target / snap.name)
            same = hashlib.sha256(snap.read_bytes()).hexdigest() == hashlib.sha256((target / snap.name).read_bytes()).hexdigest()
            if not same:
                raise RuntimeError(f'Backup verification failed for {snap.name}')
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--apply', action='store_true', help='back up, then actually delete')
    args = parser.parse_args()
    refuse_in_production()

    db = sqlite3.connect(VESSEL_DB)
    pdb = sqlite3.connect(PLATFORM_DB)
    tg = collect_targets(db)
    deletes = build_deletes(db, tg)
    pids, iids = platform_targets(pdb, tg['emails'])

    print(f"{'APPLY' if args.apply else 'DRY RUN'} — clients: {len(tg['clients'])}, classes: {len(tg['classes'])}, "
          f"sessions: {len(tg['sessions'])}, challenges: {len(tg['challenges'])}")
    print(f"  accounts: {', '.join(tg['emails'])}")
    for label, sql, params in deletes:
        print(f'  vessel.{label:22} {count_rows(db, sql, params):4} rows')
    print(f'  platform.identities            {len(iids):4} rows\n  platform.persons               {len(pids):4} rows')
    if not args.apply:
        print('\nNothing changed. Re-run with --apply to back up and delete.')
        return

    print(f'\nBackup written to: {safe_backup()}')
    try:
        with db:
            for _label, sql, params in deletes:
                db.execute(sql, params)
        with pdb:
            pdb.execute(f'DELETE FROM identities WHERE id IN ({_marks(iids)})', iids)
            pdb.execute(f'DELETE FROM persons WHERE id IN ({_marks(pids)})', pids)
    except Exception:
        print('ERROR — transaction rolled back; restore from the backup above if anything looks off.')
        raise
    print('Done.')


if __name__ == '__main__':
    main()

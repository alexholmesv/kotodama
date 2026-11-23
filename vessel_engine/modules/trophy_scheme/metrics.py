"""Numbers the trophy catalog is judged on, computed per student (Phase 18.3).

Each metric is independent and fail-soft: if its source module or table is missing on a vessel
(no challenges, no showcases), that metric is 0 and the rest still work.

Decided 2026-11-20/23 (Alex): a streak is consecutive sessions of ONE class (best class counts);
cancelled sessions are skipped, an absence or an unmarked past session ends the run. Iron
Attendance is judged over the rolling last 3 months.
"""
import logging
from calendar import monthrange
from datetime import date

from database import fetch_all, fetch_one
from vessel_engine.db._helpers import _db, _p, _table_exists
from vessel_engine.modules.trophy_scheme.config import IRON_MONTHS, MIN_IRON_SESSIONS

logger = logging.getLogger(__name__)

METRIC_NAMES = (
    "challenges_accepted", "responses_given", "challenges_won", "crowd_favorite", "challenges_rated",
    "speed_response", "lifetime_points", "classes_attended", "best_streak", "iron_attendance",
    "perfect_attendance", "showcases_attended", "showcase_trio",
)
ATTENDED = ("present", "late")
KNOWN_MARKS = ("present", "late", "absent")


def months_ago(day: date, months: int) -> date:
    """The same day-of-month `months` earlier, clamped to the month's last day."""
    index = day.year * 12 + (day.month - 1) - months
    year, month = divmod(index, 12)
    return date(year, month + 1, min(day.day, monthrange(year, month + 1)[1]))


def student_metrics(tenant: dict, client_id: str, today: str | None = None) -> dict:
    """Every metric in METRIC_NAMES for one student (all zeros for an unknown student)."""
    metrics = {name: 0 for name in METRIC_NAMES}
    p, db = _p(tenant), _db(tenant)
    client = fetch_one(f"SELECT id, email, COALESCE(points, 0) AS points FROM {p}_clients WHERE id = ?",
                       (client_id,), db=db)
    if not client:
        return metrics
    day = date.fromisoformat(today) if today else date.today()
    email = client["email"] or ""
    metrics.update(_safe(lambda: _challenge_metrics(tenant, email), {}))
    metrics["lifetime_points"] = _safe(lambda: _lifetime_points(tenant, client_id, client["points"]),
                                       client["points"])
    marks = _safe(lambda: _marks_by_class(tenant, client_id), {})
    metrics["classes_attended"] = sum(1 for days in marks.values() for s in days.values() if s in ATTENDED)
    metrics["best_streak"] = _safe(lambda: _best_streak(tenant, marks, day), 0)
    metrics["iron_attendance"] = int(_safe(lambda: _iron_attendance(tenant, client_id, marks, day), False))
    metrics["perfect_attendance"] = int(_safe(lambda: _perfect_attendance(tenant, email), False))
    metrics["showcases_attended"] = _safe(lambda: _showcases_attended(tenant, client_id), 0)
    metrics["showcase_trio"] = _safe(lambda: _showcase_trio(tenant, client_id), 0)
    return metrics


def _safe(fn, default):
    try:
        return fn()
    except Exception:  # noqa: BLE001 - a missing optional module must not stop the other trophies
        logger.exception("trophy_scheme: metric failed, using %r", default)
        return default


# ── Challenges (same definitions the BigYes engine uses) ─────────────────────
def _count(tenant: dict, sql: str, params: tuple) -> int:
    row = fetch_one(sql, params, db=_db(tenant))
    return int(row["cnt"]) if row else 0


def _challenge_metrics(tenant: dict, email: str) -> dict:
    from vessel_engine.db.bigyes.challenges import _ensure_challenge_schema
    _ensure_challenge_schema(tenant)
    p = _p(tenant)
    try:  # co-winners of a tie live in the winners table; older wins only have winner_email
        from vessel_engine.modules.challenges.voting import ensure_winners_table
        ensure_winners_table(tenant)
        won = _count(tenant, f"SELECT COUNT(*) AS cnt FROM {p}_challenges c WHERE c.is_resolved = 1 AND "
                     f"(c.winner_email = ? OR c.id IN (SELECT challenge_id FROM {p}_challenge_winners WHERE email = ?))",
                     (email, email))
    except Exception:  # noqa: BLE001
        won = _count(tenant, f"SELECT COUNT(*) AS cnt FROM {p}_challenges WHERE winner_email = ? AND is_resolved = 1",
                     (email,))
    responses = _count(tenant, f"SELECT COUNT(*) AS cnt FROM {p}_challenge_responses WHERE student_email = ?", (email,))
    favorites = _count(tenant, f"SELECT COUNT(*) AS cnt FROM {p}_challenge_ratings cr JOIN {p}_challenge_responses r "
                       f"ON r.id = cr.response_id WHERE r.student_email = ? AND cr.is_favorite = 1", (email,))
    rated = _count(tenant, f"SELECT COUNT(DISTINCT challenge_id) AS cnt FROM {p}_challenge_ratings "
                   f"WHERE rater_email = ?", (email,))
    accepted = _count(tenant, f"SELECT COUNT(*) AS cnt FROM {p}_challenge_acceptances WHERE student_email = ?", (email,))
    speed = _count(tenant, f"SELECT COUNT(*) AS cnt FROM {p}_challenge_acceptances ac JOIN {p}_challenge_responses r "
                   f"ON r.challenge_id = ac.challenge_id AND r.student_email = ac.student_email "
                   f"WHERE ac.student_email = ? AND (julianday(r.created_at) - julianday(ac.accepted_at)) * 86400 <= 10",
                   (email,))
    return {"challenges_won": won, "responses_given": responses, "challenges_accepted": accepted,
            "challenges_rated": rated, "speed_response": speed,
            "crowd_favorite": int(responses >= 10 and favorites >= 10)}


def _lifetime_points(tenant: dict, client_id: str, balance: int) -> int:
    """Balance plus everything ever spent on promotions (trophy points are already in the balance)."""
    db, p = _db(tenant), _p(tenant)
    if not _table_exists(db, f"{p}_promotion_redemptions"):
        return int(balance)
    row = fetch_one(f"SELECT COALESCE(SUM(cost), 0) AS total FROM {p}_promotion_redemptions WHERE client_id = ?",
                    (client_id,), db=db)
    return int(balance) + int(row["total"])


# ── Attendance ───────────────────────────────────────────────────────────────
def _marks_by_class(tenant: dict, client_id: str) -> dict[str, dict[str, str]]:
    """{class_id: {ISO day: present|late|absent}}; the latest mark of a day wins."""
    from vessel_engine.db.attendance_state import ensure_attendance_schema
    ensure_attendance_schema(tenant)
    rows = fetch_all(
        f"SELECT class_id, COALESCE(session_date, date(checked_in_at)) AS day, notes FROM {_p(tenant)}_attendance "
        f"WHERE client_id = ? AND class_id IS NOT NULL ORDER BY checked_in_at", (client_id,), db=_db(tenant))
    marks: dict[str, dict[str, str]] = {}
    for row in rows:
        if row["notes"] in KNOWN_MARKS and row["day"]:
            marks.setdefault(row["class_id"], {})[row["day"]] = row["notes"]
    return marks


def _sessions_until(tenant: dict, class_id: str, start: str, today: date, marks: dict[str, str]) -> list[str]:
    """Non-cancelled sessions of a class from `start` up to today. Today counts only once it is marked."""
    from vessel_engine.modules.showcases.progress import unit_session_dates
    days = unit_session_dates(tenant, {"class_id": class_id, "start_date": start, "end_date": today.isoformat()})
    return [d for d in days if d < today.isoformat() or d in marks]


def _best_streak(tenant: dict, marks: dict[str, dict[str, str]], today: date) -> int:
    from vessel_engine.modules.showcases.eligibility import longest_streak
    best = 0
    for class_id, days in marks.items():
        attended = sorted(d for d, s in days.items() if s in ATTENDED)
        if not attended:
            continue
        sessions = _sessions_until(tenant, class_id, attended[0], today, days)
        best = max(best, longest_streak(sessions, days))
    return best


def _iron_attendance(tenant: dict, client_id: str, marks: dict[str, dict[str, str]], today: date) -> bool:
    """No missed session in the last IRON_MONTHS months, and attending for at least that long."""
    window_start = months_ago(today, IRON_MONTHS)
    first_attended = min((d for days in marks.values() for d, s in days.items() if s in ATTENDED), default=None)
    if first_attended is None or first_attended > window_start.isoformat():
        return False
    p = _p(tenant)
    classes = fetch_all(f"SELECT e.class_id, e.enrolled_at FROM {p}_enrollments e JOIN {p}_classes c "
                        f"ON c.id = e.class_id WHERE e.client_id = ? AND c.is_active = 1", (client_id,), db=_db(tenant))
    total = 0
    for row in classes:
        enrolled = (row["enrolled_at"] or "")[:10]
        start = max(window_start.isoformat(), enrolled) if enrolled else window_start.isoformat()
        class_marks = marks.get(row["class_id"], {})
        for day in _sessions_until(tenant, row["class_id"], start, today, class_marks):
            total += 1
            if class_marks.get(day) not in ATTENDED:
                return False
    return total >= MIN_IRON_SESSIONS


def _perfect_attendance(tenant: dict, email: str) -> bool:
    from vessel_engine.db.bigyes.trophies import _check_perfect_attendance
    return bool(email) and _check_perfect_attendance(tenant, email)


# ── Showcases ────────────────────────────────────────────────────────────────
def _showcases_attended(tenant: dict, client_id: str) -> int:
    import vessel_engine.modules._registry as registry
    if not registry.feature_enabled(tenant, "showcases"):
        return 0
    from vessel_engine.modules.showcases.overview import my_showcase_overview
    return int(my_showcase_overview(tenant, client_id)["summary"]["attended"])


def _showcase_trio(tenant: dict, client_id: str) -> int:
    """How many showcase units this student earned the 3-in-a-row streak award in."""
    db, p = _db(tenant), _p(tenant)
    if not _table_exists(db, f"{p}_showcase_awards"):
        return 0
    return _count(tenant, f"SELECT COUNT(*) AS cnt FROM {p}_showcase_awards WHERE client_id = ? AND kind = 'streak'",
                  (client_id,))

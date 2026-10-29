# ── vessel_engine/db/__init__.py — Backward-Compat Re-Export Shim ─────────────
# STEP 1.17: Every public symbol from every domain module is re-exported here
# so that callers using `from vessel_engine.db import X` continue to work
# without changes during the transition period.
#
# DO NOT add business logic here. This file is a pure re-export layer.
# When the migration (step 1.18) is complete and all callers import directly
# from domain modules, this shim can be thinned or removed.

# ── Shared private helpers (re-exported for routes/renderer that need raw access)
from vessel_engine.db._helpers import (
    _p,
    _db,
    _table_exists,
    _ledger_table,
    _ensure_soft_delete_cols,
)
from database import fetch_one, execute, fetch_all

# ── Roster ────────────────────────────────────────────────────────────────────
from vessel_engine.db.roster import (
    get_clients,
    get_client,
    create_client,
    update_client,
    get_trainers,
    create_trainer,
    get_clients_as_users,
    update_client_extended,
    soft_delete_members_bulk,
    restore_bulk,
    revive_soft_deleted_client,
    revive_and_overwrite_soft_deleted_client,
)

# ── Schedule ──────────────────────────────────────────────────────────────────
from vessel_engine.db.schedule import (
    _ensure_terms_schema,
    get_terms,
    upsert_term,
    seed_default_terms,
    get_classes,
    get_class,
    create_class,
    update_class,
    get_schedule_by_day,
    record_attendance,
    get_attendance,
    get_attendance_for_class,
    get_attendance_stats,
    get_belt_promotions,
    record_promotion,
    get_belt_distribution,
    get_client_current_belt,
    get_weekly_calendar,
    get_enrolled_members_for_class,
)

# ── Finance ───────────────────────────────────────────────────────────────────
from vessel_engine.db.finance import (
    get_ledger,
    create_ledger_entry,
    get_financial_kpi,
    get_dashboard_stats,
    _payment_table_exists,
    get_member_payments,
    create_member_payment,
    mark_payment_status,
    mark_member_payment_status,
    get_payment_summary_kpi,
    get_clients_with_payment_info,
    get_expenses,
    create_expense,
    get_recurring_expenses_summary,
    get_reporting_kpi,
)

# ── Communications ────────────────────────────────────────────────────────────
from vessel_engine.db.comms import (
    _ensure_inbox_schema,
    send_inbox_message,
    get_inbox_messages,
    get_inbox_unread_count,
    mark_inbox_message_read,
    mark_all_inbox_messages_read,
    add_inbox_reply,
)

# ── Activity ──────────────────────────────────────────────────────────────────
from vessel_engine.db.activity import (
    log_action,
    get_activity_log,
    _ensure_callboard_log_schema,
    save_callboard_log,
    get_callboard_logs,
    get_callboard_log_detail,
    get_inbox_activity,
    _ensure_email_log_schema,
    save_email_log,
    get_email_logs,
    _ensure_email_templates_schema,
    get_email_templates,
    upsert_email_template,
)

# ── BigYes — Shows ────────────────────────────────────────────────────────────
from vessel_engine.db.bigyes.shows import (
    _DEFAULT_SHIFT_ROLES,
    get_show_types,
    get_shows,
    get_show,
    create_show,
    update_show,
    delete_show,
    delete_all_shows,
)

from vessel_engine.db.bigyes.ticket_tiers import (
    get_ticket_tiers,
    get_ticket_tier,
    add_ticket_tier,
    update_ticket_tier,
    delete_ticket_tier,
)

# ── BigYes — Shifts ───────────────────────────────────────────────────────────
from vessel_engine.db.bigyes.shifts import (
    _ensure_shift_status_col,
    _ensure_bar_slots,
    get_shifts,
    assign_shift,
    respond_shift,
    get_student_shifts,
)

# ── BigYes — Challenges ───────────────────────────────────────────────────────
from vessel_engine.db.bigyes.challenges import (
    _ensure_challenge_schema,
    get_pending_challenges,
    get_all_challenges,
    post_challenge,
    accept_challenge,
    submit_challenge_response,
    get_challenge_responses,
    rate_challenge_response,
    resolve_challenge_winner,
    close_challenge,
    delete_challenge,
)

# ── BigYes — Trophies & Messaging ─────────────────────────────────────────────
from vessel_engine.db.bigyes.trophies import (
    TROPHY_DEFINITIONS,
    _ensure_trophy_schema,
    _check_perfect_attendance,
    _check_and_award_trophies,
    get_student_trophies,
    get_all_trophies,
    send_student_message,
    get_sent_messages,
    get_students_for_messaging,
)

__all__ = [
    # shared helpers
    '_p', '_db', '_table_exists', '_ledger_table', '_ensure_soft_delete_cols',
    'fetch_one', 'execute', 'fetch_all',
    # roster
    'get_clients', 'get_client', 'create_client', 'update_client',
    'get_trainers', 'create_trainer', 'get_clients_as_users',
    'update_client_extended', 'soft_delete_members_bulk', 'restore_bulk',
    'revive_soft_deleted_client', 'revive_and_overwrite_soft_deleted_client',
    # schedule
    '_ensure_terms_schema', 'get_terms', 'upsert_term', 'seed_default_terms',
    'get_classes', 'get_class', 'create_class', 'update_class',
    'get_schedule_by_day', 'record_attendance', 'get_attendance',
    'get_attendance_for_class', 'get_attendance_stats', 'get_belt_promotions',
    'record_promotion', 'get_belt_distribution', 'get_client_current_belt',
    'get_weekly_calendar', 'get_enrolled_members_for_class',
    # finance
    'get_ledger', 'create_ledger_entry', 'get_financial_kpi',
    'get_dashboard_stats', '_payment_table_exists', 'get_member_payments',
    'create_member_payment', 'mark_payment_status', 'mark_member_payment_status',
    'get_payment_summary_kpi', 'get_clients_with_payment_info',
    'get_expenses', 'create_expense', 'get_recurring_expenses_summary',
    'get_reporting_kpi',
    # comms
    '_ensure_inbox_schema', 'send_inbox_message', 'get_inbox_messages',
    'get_inbox_unread_count', 'mark_inbox_message_read', 'mark_all_inbox_messages_read', 'add_inbox_reply',
    # activity
    'log_action', 'get_activity_log', '_ensure_callboard_log_schema',
    'save_callboard_log', 'get_callboard_logs', 'get_callboard_log_detail',
    'get_inbox_activity', '_ensure_email_log_schema', 'save_email_log',
    'get_email_logs', '_ensure_email_templates_schema', 'get_email_templates',
    'upsert_email_template',
    # bigyes — shows
    '_DEFAULT_SHIFT_ROLES', 'get_show_types', 'get_shows', 'get_show', 'create_show',
    'update_show', 'delete_show', 'delete_all_shows',
    # bigyes — ticket tiers
    'get_ticket_tiers', 'get_ticket_tier', 'add_ticket_tier',
    'update_ticket_tier', 'delete_ticket_tier',
    # bigyes — shifts
    '_ensure_shift_status_col', '_ensure_bar_slots', 'get_shifts',
    'assign_shift', 'respond_shift', 'get_student_shifts',
    # bigyes — challenges
    '_ensure_challenge_schema', 'get_pending_challenges', 'get_all_challenges',
    'post_challenge', 'accept_challenge', 'submit_challenge_response',
    'get_challenge_responses', 'rate_challenge_response',
    'resolve_challenge_winner', 'close_challenge', 'delete_challenge',
    # bigyes — trophies & messaging
    'TROPHY_DEFINITIONS', '_ensure_trophy_schema', '_check_perfect_attendance',
    '_check_and_award_trophies', 'get_student_trophies', 'get_all_trophies',
    'send_student_message', 'get_sent_messages', 'get_students_for_messaging',
]

"""vessel_engine/routes/comms.py — Communications, inbox, messaging routes.

Covers:
  - /backstage/callboard        — SM callboard page
  - /backstage/comms            — comms blast page
  - /api/comms/send-blast       — callboard blast dispatch
  - /api/inbox/messages         — fetch inbox messages
  - /api/inbox/unread-count     — badge count for polling
  - /api/inbox/reply            — reply to thread
  - /api/comms/mark-read        — mark message read
  - /api/comms/mark-all-read    — mark every unread message read
  - /api/comms/log/<id>         — callboard log detail
  - /api/comms/inbox-activity   — SM-level all-inbox view
  - /api/comms/email-log        — Resend/SMTP send history
  - /api/comms/email-templates  — list / save templates
  - /api/student/contacts       — messaging contact list
  - /api/student/message/send   — P2P message (student / teacher)
  - /api/admin/message/send     — admin-to-individual direct message
  - /api/student/messages/sent  — sent messages list
  - /api/teacher/message        — teacher bulk message to class/students
  - /api/terms/update           — term date editor (used in classes panel)
  - /api/spontaneity/pool/<id>  — CRUD stub for spontaneity pool items
"""

from flask import current_app, g, jsonify, request

from database import fetch_all, fetch_one
from vessel_engine.auth import require_vessel_auth
from vessel_engine.context import get_superadmin_emails, is_superadmin_email
from vessel_engine.db import (
    add_inbox_reply,
    delete_inbox_messages,
    get_callboard_log_detail,
    get_callboard_logs,
    get_classes,
    get_clients_as_users,
    get_email_logs,
    get_email_templates,
    get_inbox_activity,
    get_inbox_messages,
    get_inbox_unread_count,
    get_sent_messages,
    get_students_for_messaging,
    log_action,
    mark_all_inbox_messages_read,
    mark_inbox_message_read,
    save_callboard_log,
    send_inbox_message,
    send_student_message,
    upsert_email_template,
    upsert_term,
)
from vessel_engine.renderer import render_vessel_template
from vessel_engine.routes import vessel_bp
from vessel_engine.routes._helpers import _actor


# ---------------------------------------------------------------------------
# Page routes — Callboard & Comms
# ---------------------------------------------------------------------------

@vessel_bp.route('/backstage/callboard')
@require_vessel_auth
def backstage_callboard():
    """Render the callboard page for stage managers.

    Shapes raw class rows into {title, schedule, id} dicts, loads the
    transmission log, and passes all members for audience search.
    """
    raw_classes = get_classes(g.tenant)
    all_classes = [
        {
            'id':       c['id'],
            'title':    c.get('name') or c.get('title') or '',
            'schedule': f"{c.get('schedule_day', '') or ''} {c.get('schedule_time', '') or ''}".strip(),
        }
        for c in raw_classes
    ]
    all_members = get_clients_as_users(g.tenant)
    mail_logs   = get_callboard_logs(g.tenant, limit=200)
    return render_vessel_template(
        'callboard.html',
        all_classes=all_classes,
        all_members=all_members,
        mail_logs=mail_logs,
        preset_member=None,
        active_page='callboard',
    )


@vessel_bp.route('/backstage/comms')
@require_vessel_auth
def backstage_comms():
    """Render the communications blast page.

    Teachers only see their own classes/students in the target dropdowns --
    cosmetic scoping; the real enforcement lives server-side in
    api_comms_send_blast(), which checks regardless of what this page shows.
    """
    caller_type = (g.current_identity or {}).get('identity_type', '')
    classes = get_classes(g.tenant)
    members = get_clients_as_users(g.tenant)
    if caller_type == 'teacher':
        teacher_name = (g.current_person.get('full_name') or '').strip().lower()
        classes = [c for c in classes if (c.get('instructor') or '').strip().lower() == teacher_name]
        teacher_class_ids = {c['id'] for c in classes}
        members = [
            m for m in members
            if any(ec.get('id') in teacher_class_ids for ec in (m.get('enrolled_classes') or []))
        ]
    return render_vessel_template(
        'comms.html',
        mail_logs=[],
        members=members,
        classes=classes,
        preset_member=None,
        active_page='comms',
    )


# ---------------------------------------------------------------------------
# API — Callboard blast
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/comms/send-blast', methods=['POST'])
@require_vessel_auth
def api_comms_send_blast():
    """Dispatch a callboard blast to the resolved recipient set.

    Target resolution rules:
    - ``all_members``    → every active client regardless of identity
    - ``all_students``   → active clients with identity == 'student'
    - ``all_teachers``   → active clients with identity == 'teacher'
    - ``<class UUID>``   → all clients enrolled in that class
    - ``u<client UUID>`` → the single client whose id == target[1:]

    Expects JSON: {target_group, subject, message_body}.

    Returns:
        JSON {ok, status, count, log_id, message}.
    """
    data    = request.get_json(silent=True) or {}
    target  = (data.get('target_group') or 'all_members').strip()
    subject = (data.get('subject')      or '').strip()
    body    = (data.get('message_body') or '').strip()

    if not subject or not body:
        return jsonify({"ok": False, "error": "subject and message_body required"}), 400

    # Teachers can only blast their own class, or message one of their own
    # students individually -- never the whole org/all-students/all-teachers,
    # and never a class or student that isn't theirs. Checked here regardless
    # of what the compose UI offered, so it holds against a direct API call.
    caller_type = (g.current_identity or {}).get('identity_type', '')
    if caller_type == 'teacher':
        teacher_name = (g.current_person.get('full_name') or '').strip().lower()
        teacher_class_ids = {
            c['id'] for c in get_classes(g.tenant)
            if (c.get('instructor') or '').strip().lower() == teacher_name
        }
        if target in ('all_members', 'all_students', 'all_teachers'):
            return jsonify({"ok": False, "error": "Only stage managers can message every member."}), 403
        if target.startswith('u'):
            recipient_id = target[1:]
            allowed_ids = {
                u['id'] for u in get_clients_as_users(g.tenant, include_inactive=False)
                if any(ec.get('id') in teacher_class_ids for ec in (u.get('enrolled_classes') or []))
            }
            if recipient_id not in allowed_ids:
                return jsonify({"ok": False, "error": "That person isn't enrolled in one of your classes."}), 403
        elif target not in teacher_class_ids:
            return jsonify({"ok": False, "error": "That class isn't yours to message."}), 403

    from vessel_engine.db import _p, _db
    p, db = _p(g.tenant), _db(g.tenant)

    # Resolve recipients
    recipient_emails: set[str] = set()

    if target.startswith('u'):
        # Individual client — strip the 'u' prefix to get the UUID
        row = fetch_one(
            f"SELECT email FROM {p}_clients WHERE id = ? AND is_active = 1",
            (target[1:],), db=db,
        )
        if row and row['email']:
            recipient_emails.add(row['email'])
    elif target in ('all_members', 'all_students', 'all_teachers'):
        identity_filter = {'all_members': None, 'all_students': 'student', 'all_teachers': 'teacher'}[target]
        sql    = f"SELECT email FROM {p}_clients WHERE is_active = 1"
        params: tuple = ()
        if identity_filter:
            sql   += " AND identity = ?"
            params = (identity_filter,)
        for row in fetch_all(sql, params, db=db):
            if row['email']:
                recipient_emails.add(row['email'])
    else:
        # Assume class UUID — expand to enrolled active students
        enrolled = fetch_all(
            f"SELECT c.email FROM {p}_enrollments e "
            f"JOIN {p}_clients c ON c.id = e.client_id "
            f"WHERE e.class_id = ? AND c.is_active = 1",
            (target,), db=db,
        )
        if enrolled:
            for row in enrolled:
                if row['email']:
                    recipient_emails.add(row['email'])
        else:
            # Unknown target → fall back to all members
            for row in fetch_all(f"SELECT email FROM {p}_clients WHERE is_active = 1", (), db=db):
                if row['email']:
                    recipient_emails.add(row['email'])

    if not recipient_emails:
        return jsonify({"ok": False, "error": "No valid recipients found for that target."}), 400

    sender    = g.current_person
    s_email   = sender['email']
    s_name    = sender.get('full_name') or 'Stage Manager'
    delivered = 0
    for email in recipient_emails:
        try:
            send_inbox_message(
                g.tenant,
                sender_email=s_email,
                sender_name=s_name,
                recipient_email=email,
                subject=subject,
                body=body,
            )
            delivered += 1
        except Exception:
            current_app.logger.exception(f"[callboard blast] Failed to deliver to {email}")

    identity = (g.current_identity.get('identity', 'stage_manager') if g.current_identity else 'stage_manager')
    log_id = save_callboard_log(
        g.tenant,
        sender_email=s_email, sender_name=s_name, sender_identity=identity,
        target_group=target, recipient_count=delivered,
        subject=subject, body=body,
        status='sent' if delivered > 0 else 'failed',
    )

    ae, an, ar = _actor()
    log_action(
        g.tenant, ae, an, ar, 'comms_blast_sent',
        f'Callboard blast "{subject}" to "{target}" — {delivered} inbox(es) reached',
        request.remote_addr,
    )
    return jsonify({
        "ok":      True,
        "status":  "yes_and",
        "count":   delivered,
        "log_id":  log_id,
        "message": f"Dispatched to {delivered} inbox{'es' if delivered != 1 else ''}.",
    })


# ---------------------------------------------------------------------------
# API — Inbox
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/inbox/messages', methods=['GET'])
@require_vessel_auth
def api_inbox_messages():
    """Return inbox messages for the current user."""
    person = g.current_person
    if not person:
        return jsonify({"ok": False, "notifications": []})
    messages = get_inbox_messages(g.tenant, person['email'])
    notifications = [
        {
            'id':              m['id'],
            'subject':         m['subject'],
            'body':            m['body'],
            'sender_name':     m['sender_name'],
            'sender_email':    m['sender_email'],
            'is_read':         bool(m['is_read']),
            'created_at':      m['created_at'],
            'recipient_email': m.get('recipient_email', ''),
            'recipient_name':  m.get('recipient_name', ''),
            'is_sent':         bool(m.get('_is_sent', False)),
            'replies': [
                {
                    'sender_name': r['sender_name'],
                    'body':        r['body'],
                    'created_at':  r['created_at'],
                }
                for r in (m.get('replies') or [])
            ],
        }
        for m in messages
    ]
    return jsonify({"ok": True, "notifications": notifications})


@vessel_bp.route('/api/inbox/unread-count', methods=['GET'])
@require_vessel_auth
def api_inbox_unread_count():
    """Return the number of unread inbox messages for the current user.

    Cheap polling endpoint for the navbar badge.

    Returns:
        JSON {ok, count}.
    """
    person = g.current_person
    if not person:
        return jsonify({"ok": True, "count": 0})
    return jsonify({"ok": True, "count": get_inbox_unread_count(g.tenant, person['email'])})


@vessel_bp.route('/api/inbox/reply', methods=['POST'])
@require_vessel_auth
def api_inbox_reply():
    """Append a reply to an inbox thread.

    Expects JSON: {notification_id, body}.
    """
    data       = request.get_json(silent=True) or {}
    message_id = (data.get('notification_id') or '').strip()
    body       = (data.get('body') or '').strip()
    if not message_id or not body:
        return jsonify({"ok": False, "error": "notification_id and body required"}), 400
    person       = g.current_person
    sender_name  = person.get('full_name', 'Unknown') if person else 'Unknown'
    sender_email = person.get('email', '')  if person else ''
    add_inbox_reply(g.tenant, message_id, sender_email, sender_name, body)
    return jsonify({"ok": True})


# ---------------------------------------------------------------------------
# API — Comms log / admin oversight
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/comms/mark-read', methods=['POST'])
@require_vessel_auth
def api_comms_mark_read():
    """Mark an inbox message as read.

    Expects JSON: {notification_id}.
    """
    data       = request.get_json(silent=True) or {}
    message_id = (data.get('notification_id') or '').strip()
    if message_id:
        mark_inbox_message_read(g.tenant, message_id)
    return jsonify({"ok": True})


@vessel_bp.route('/api/comms/mark-all-read', methods=['POST'])
@require_vessel_auth
def api_comms_mark_all_read():
    """Mark every unread inbox message for the current user as read."""
    person = g.current_person
    if not person:
        return jsonify({"ok": True})
    mark_all_inbox_messages_read(g.tenant, person['email'])
    return jsonify({"ok": True})


@vessel_bp.route('/api/comms/log/<log_id>', methods=['GET'])
@require_vessel_auth
def api_comms_log_detail(log_id):
    """Return a single callboard transmission log entry with per-recipient thread data.

    Returns:
        JSON {ok, log (callboard_log columns + threads list)}.
    """
    log = get_callboard_log_detail(g.tenant, log_id)
    if not log:
        return jsonify({"ok": False, "error": "Log entry not found."}), 404
    return jsonify({"ok": True, "log": log})


@vessel_bp.route('/api/comms/inbox-activity', methods=['GET'])
@require_vessel_auth
def api_comms_inbox_activity():
    """Return all inbox messages across the vessel for SM oversight.

    Restricted to stage managers, owners, and finance-access users.
    Returns metadata rows only — body excluded for privacy.

    Returns:
        JSON {ok, messages: [{id, sender, recipient, subject, is_read, ...}]}.
    """
    _id       = g.current_identity or {}
    _real     = getattr(g, 'original_identity_type', _id.get('identity_type', ''))
    if not (_id.get('is_owner') or _real == 'stage_manager' or _id.get('can_view_finances')):
        return jsonify({"ok": False, "error": "Forbidden"}), 403
    return jsonify({"ok": True, "messages": get_inbox_activity(g.tenant, limit=300)})


@vessel_bp.route('/api/comms/inbox/bulk-delete', methods=['POST'])
@require_vessel_auth
def api_comms_inbox_bulk_delete():
    """Permanently delete a set of inbox messages (admin cleanup tool).

    Restricted to stage managers, owners, and finance-access users -- the
    same gate as the Inbox Activity view itself, since this operates on
    every user's messages, not just the caller's own.

    Expects JSON: {message_ids: [str]}.

    Returns:
        JSON {ok, deleted}.
    """
    _id   = g.current_identity or {}
    _real = getattr(g, 'original_identity_type', _id.get('identity_type', ''))
    if not (_id.get('is_owner') or _real == 'stage_manager' or _id.get('can_view_finances')):
        return jsonify({"ok": False, "error": "Forbidden"}), 403

    data        = request.get_json(silent=True) or {}
    message_ids = data.get('message_ids') or []
    if not isinstance(message_ids, list) or not message_ids:
        return jsonify({"ok": False, "error": "message_ids required"}), 400

    deleted = delete_inbox_messages(g.tenant, message_ids)

    ae, an, ar = _actor()
    log_action(
        g.tenant, ae, an, ar, 'inbox_bulk_delete',
        f'Bulk-deleted {deleted} inbox message(s) via Callboard cleanup',
        request.remote_addr,
    )
    return jsonify({"ok": True, "deleted": deleted})


@vessel_bp.route('/api/comms/email-log', methods=['GET'])
@require_vessel_auth
def api_comms_email_log():
    """Return the external email send history (Resend / SMTP).

    Restricted to stage managers and owners.

    Returns:
        JSON {ok, logs: [...]}.
    """
    _id   = g.current_identity or {}
    _real = getattr(g, 'original_identity_type', _id.get('identity_type', ''))
    if not (_id.get('is_owner') or _real == 'stage_manager' or _id.get('can_view_finances')):
        return jsonify({"ok": False, "error": "Forbidden"}), 403
    return jsonify({"ok": True, "logs": get_email_logs(g.tenant, limit=200)})


@vessel_bp.route('/api/comms/email-templates', methods=['GET'])
@require_vessel_auth
def api_comms_email_templates_list():
    """Return all saved email templates for the vessel."""
    return jsonify({"ok": True, "templates": get_email_templates(g.tenant)})


@vessel_bp.route('/api/comms/email-templates/save', methods=['POST'])
@require_vessel_auth
def api_comms_email_templates_save():
    """Create or update an email template by slug.

    Expects JSON: {slug, name, subject, html_body, preview_text (opt),
                   is_active (opt), template_id (opt)}.

    Returns:
        JSON {ok, template_id}.
    """
    data         = request.get_json(silent=True) or {}
    slug         = (data.get('slug')         or '').strip()
    name         = (data.get('name')         or '').strip()
    subject      = (data.get('subject')      or '').strip()
    html_body    = (data.get('html_body')    or '').strip()
    preview_text = (data.get('preview_text') or '').strip()
    is_active    = bool(data.get('is_active', True))
    template_id  = (data.get('template_id')  or '').strip() or None

    if not slug or not name or not subject:
        return jsonify({"ok": False, "error": "slug, name, and subject required"}), 400

    tid = upsert_email_template(
        g.tenant,
        slug=slug, name=name, subject=subject, html_body=html_body,
        preview_text=preview_text, is_active=is_active, template_id=template_id,
    )
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'email_template_saved',
               f'Email template "{name}" (slug: {slug}) saved', request.remote_addr)
    return jsonify({"ok": True, "template_id": tid})


# ---------------------------------------------------------------------------
# API — Student / teacher messaging
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/student/contacts', methods=['GET'])
@require_vessel_auth
def api_student_contacts():
    """Return the list of people the current user can message.

    Students get classmates only; superadmins/SM see everyone.

    Returns:
        JSON {ok, teachers: [...], students: [...]}.
    """
    person = g.current_person
    if not person:
        return jsonify({"ok": True, "teachers": [], "students": []})
    caller_email  = person.get('email', '')
    is_superadmin = is_superadmin_email(g.tenant, caller_email)
    caller_type   = (g.current_identity or {}).get('identity_type', 'student')
    contacts = get_students_for_messaging(
        g.tenant, caller_email,
        hidden_emails=None if is_superadmin else get_superadmin_emails(g.tenant),
        classmates_only=(caller_type == 'student'),
    )
    # Teachers only see students enrolled in their own classes (any teacher
    # is still reachable, per the user's "only stage managers message any
    # student in any class" rule -- this is the teacher-side mirror of it).
    if caller_type == 'teacher' and not is_superadmin:
        teacher_name = (person.get('full_name') or '').strip().lower()
        teacher_class_ids = {
            c['id'] for c in get_classes(g.tenant)
            if (c.get('instructor') or '').strip().lower() == teacher_name
        }
        allowed_emails = {
            u['email'] for u in get_clients_as_users(g.tenant, include_inactive=False)
            if any(ec.get('id') in teacher_class_ids for ec in (u.get('enrolled_classes') or []))
        }
        contacts['students'] = [s for s in contacts['students'] if s['email'] in allowed_emails]
    return jsonify({"ok": True, **contacts})


@vessel_bp.route('/api/student/message/send', methods=['POST'])
@require_vessel_auth
def api_student_message_send():
    """Send a message from the current user to another student or teacher.

    Expects JSON: {recipient_email, subject, body}.

    Returns:
        JSON {ok, message_id}.
    """
    data            = request.get_json(silent=True) or {}
    recipient_email = (data.get('recipient_email') or '').strip()
    subject         = (data.get('subject')         or '').strip()
    body            = (data.get('body')             or '').strip()

    if not recipient_email or not subject or not body:
        return jsonify({"ok": False, "error": "recipient_email, subject, and body required"}), 400

    person = g.current_person
    caller_type = (g.current_identity or {}).get('identity_type', 'student')
    if caller_type == 'teacher':
        teacher_name = (person.get('full_name') or '').strip().lower()
        teacher_class_ids = {
            c['id'] for c in get_classes(g.tenant)
            if (c.get('instructor') or '').strip().lower() == teacher_name
        }
        recipient = next(
            (u for u in get_clients_as_users(g.tenant, include_inactive=False)
             if u.get('email') == recipient_email),
            None,
        )
        if recipient and recipient.get('identity') == 'student':
            allowed = any(
                ec.get('id') in teacher_class_ids
                for ec in (recipient.get('enrolled_classes') or [])
            )
            if not allowed:
                return jsonify({"ok": False, "error": "That student isn't enrolled in one of your classes."}), 403

    msg_id = send_student_message(
        g.tenant,
        sender_email=person['email'],
        sender_name=person.get('full_name', 'Student'),
        recipient_email=recipient_email,
        subject=subject,
        body=body,
    )
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'message_sent',
               f'Sent inbox message to {recipient_email} — subject: "{subject}"',
               request.remote_addr)
    return jsonify({"ok": True, "message_id": msg_id})


@vessel_bp.route('/api/admin/message/send', methods=['POST'])
@require_vessel_auth
def api_admin_message_send():
    """Send a direct in-app message from an admin to a single client by client ID.

    Used by the Scrying Pool mail modal (individual target).

    Expects JSON: {recipient_id, subject, message_body}.

    Returns:
        JSON {ok, status, count, message}.
    """
    from vessel_engine.db import _p, _db

    data         = request.get_json(silent=True) or {}
    recipient_id = (data.get('recipient_id')  or '').strip()
    subject      = (data.get('subject')       or '').strip()
    body         = (data.get('message_body')  or '').strip()

    if not recipient_id or not subject or not body:
        return jsonify({"ok": False, "error": "recipient_id, subject, and message_body required"}), 400

    p, db = _p(g.tenant), _db(g.tenant)
    row   = fetch_one(
        f"SELECT full_name, email FROM {p}_clients WHERE id = ?", (recipient_id,), db=db
    )
    if not row:
        return jsonify({"ok": False, "error": "Recipient not found"}), 404

    sender = g.current_person
    send_inbox_message(
        g.tenant,
        sender_email=sender['email'],
        sender_name=sender.get('full_name', 'Admin'),
        recipient_email=row['email'],
        subject=subject,
        body=body,
    )
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'admin_message_sent',
               f'Admin message to {row["full_name"] or row["email"]} — subject: "{subject}"',
               request.remote_addr)
    return jsonify({
        "ok":      True,
        "status":  "yes_and",
        "count":   1,
        "message": f"Message delivered to {row['full_name'] or row['email']}.",
    })


@vessel_bp.route('/api/student/messages/sent', methods=['GET'])
@require_vessel_auth
def api_student_messages_sent():
    """Return messages sent by the current user."""
    person = g.current_person
    if not person:
        return jsonify({"ok": True, "messages": []})
    return jsonify({"ok": True, "messages": get_sent_messages(g.tenant, person['email'])})


@vessel_bp.route('/api/teacher/message', methods=['POST'])
@require_vessel_auth
def api_teacher_message():
    """Send in-app messages to selected targets via inbox infrastructure.

    Each target may be a student client UUID or class UUID.  Class targets are
    expanded to all enrolled active students.  Duplicate recipients are deduped.

    Expects JSON: {targets: [str], subject: str, body: str}.

    Returns:
        JSON {ok, sent, targets, message}.
    """
    from vessel_engine.db import _p, _db

    data       = request.get_json(silent=True) or {}
    target_ids = data.get('targets') or []
    subject    = (data.get('subject') or '').strip()
    body       = (data.get('body')    or '').strip()

    if not target_ids or not subject or not body:
        return jsonify({"ok": False, "error": "targets, subject, and body required"}), 400

    p, db   = _p(g.tenant), _db(g.tenant)
    sender  = g.current_person
    unique_ids       = list(dict.fromkeys(target_ids))
    recipient_emails: set[str] = set()

    for tid in unique_ids:
        # Try as class UUID first
        enrolled = fetch_all(
            f"SELECT c.email FROM {p}_enrollments e "
            f"JOIN {p}_clients c ON c.id = e.client_id "
            f"WHERE e.class_id = ? AND c.is_active = 1",
            (tid,), db=db,
        )
        if enrolled:
            for row in enrolled:
                if row['email']:
                    recipient_emails.add(row['email'])
            continue
        # Fall back to individual student UUID
        row = fetch_one(
            f"SELECT email FROM {p}_clients WHERE id = ? AND is_active = 1",
            (tid,), db=db,
        )
        if row and row.get('email'):
            recipient_emails.add(row['email'])

    if not recipient_emails:
        return jsonify({"ok": False, "error": "No valid recipients found"}), 400

    sent = 0
    for email in recipient_emails:
        try:
            send_inbox_message(
                g.tenant,
                sender_email=sender['email'],
                sender_name=sender.get('full_name', 'Teacher'),
                recipient_email=email,
                subject=subject,
                body=body,
            )
            sent += 1
        except Exception:
            current_app.logger.exception(f"Failed to inbox-deliver message to {email}")

    return jsonify({
        "ok":      True,
        "sent":    sent,
        "targets": len(target_ids),
        "message": f"Message delivered to {sent} recipient{'s' if sent != 1 else ''}.",
    })


# ---------------------------------------------------------------------------
# API — Terms
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/terms/update', methods=['POST'])
@require_vessel_auth
def api_terms_update():
    """Save start/end dates for a term card.

    Expects JSON: {term_id, start_date (YYYY-MM-DD), end_date (YYYY-MM-DD)}.

    Returns:
        JSON {ok, term_id, start_date, end_date}.
    """
    data       = request.get_json(silent=True) or {}
    term_id    = (data.get('term_id')    or '').strip()
    start_date = (data.get('start_date') or '').strip()
    end_date   = (data.get('end_date')   or '').strip()

    if not term_id or not start_date or not end_date:
        return jsonify({"ok": False, "error": "term_id, start_date and end_date required"}), 400
    if start_date >= end_date:
        return jsonify({"ok": False, "error": "start_date must be before end_date"}), 400

    found = upsert_term(g.tenant, term_id, start_date, end_date)
    if not found:
        return jsonify({"ok": False, "error": "Term not found"}), 404
    return jsonify({"ok": True, "term_id": term_id, "start_date": start_date, "end_date": end_date})


# ---------------------------------------------------------------------------
# API — Spontaneity pool item CRUD (stub)
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/spontaneity/pool/<pool_id>', methods=['GET', 'PUT', 'DELETE'])
@require_vessel_auth
def api_spontaneity_pool_item(pool_id):
    """Get, update, or delete a single spontaneity pool item (stub)."""
    if request.method == 'DELETE':
        return jsonify({"ok": True})
    if request.method == 'PUT':
        return jsonify({"ok": True})
    return jsonify({"ok": True, "item": None})

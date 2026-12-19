"""vessel_engine/dojo_members.py — the members list of the current dojo (Phase 22.2.2, 2026-12-19).

Feeds DojoDesk's faithful port of the original app's admin/users_list.html: everyone who trains in
or runs the current dojo, with search and filters, and the active / inactive switch. Only people who
run the current dojo reach it: the owner, and admin staff assigned to that dojo.
"""
import unicodedata

from flask import abort, flash, g, redirect, request
from flask_babel import gettext

from database import fetch_all, open_platform_db
from vessel_engine.belt_ranks import get_belt_ranks
from vessel_engine.db import member_profile
from vessel_engine.db._helpers import _db, _p
from vessel_engine.dojo_dashboard import current_grades, viewer_role

NO_GRADE_FILTER = 'none'
STATUS_FILTERS = ('active', 'inactive')


def _current_branch() -> dict | None:
    from vessel_engine.modules import feature_enabled
    if not feature_enabled(g.tenant, 'multi_branch'):
        return None
    from vessel_engine.modules.multi_branch import web
    return web.current_branch()


def runs_current_dojo() -> bool:
    """True when the signed-in person runs the dojo they are looking at (or the whole vessel)."""
    from vessel_engine.modules import feature_enabled
    _, staff = viewer_role()
    if not staff or not feature_enabled(g.tenant, 'multi_branch'):
        return staff
    from vessel_engine.modules.multi_branch import web
    return bool((g.current_identity or {}).get('is_owner')) or web.branch_context()['can_manage_current']


def _plain(text: str | None) -> str:
    """Lower case without accents, so "garcia" finds "García"."""
    decomposed = unicodedata.normalize('NFKD', text or '')
    return ''.join(ch for ch in decomposed if not unicodedata.combining(ch)).casefold()


def _accounts_by_email(tenant: dict) -> dict:
    """email → {avatar, is_owner} from the platform accounts of this vessel."""
    db = open_platform_db()
    try:
        rows = db.execute(
            "SELECT LOWER(p.email) AS email, MAX(i.avatar) AS avatar, MAX(i.is_owner) AS is_owner "
            "FROM identities i JOIN persons p ON p.id = i.person_id WHERE i.tenant_slug = ? "
            "GROUP BY LOWER(p.email)", (tenant['vessel_slug'],)).fetchall()
    finally:
        db.close()
    return {r['email']: {'avatar': r['avatar'] or '', 'is_owner': bool(r['is_owner'])} for r in rows}


def dojo_members(tenant: dict, branch: dict | None) -> list[dict]:
    """Everyone who trains in or runs the dojo (the whole vessel without dojos), inactive included, by name."""
    p = _p(tenant)
    member_profile.ensure_schema(tenant)
    sql, params = f"SELECT id, full_name, email, identity, is_active FROM {p}_clients WHERE deleted_at IS NULL", ()
    if branch:
        sql += (f" AND id IN (SELECT client_id FROM {p}_branch_members WHERE branch_id = ?"
                f" UNION SELECT client_id FROM {p}_branch_staff WHERE branch_id = ?)")
        params = (branch['id'], branch['id'])
    rows = fetch_all(sql, params, db=_db(tenant))
    accounts, grades = _accounts_by_email(tenant), current_grades(tenant)
    members = []
    for row in rows:
        account = accounts.get((row['email'] or '').lower(), {})
        members.append({
            'id': row['id'], 'full_name': row['full_name'] or '', 'email': row['email'] or '',
            'role': 'owner' if account.get('is_owner') else (row['identity'] or 'student'),
            'avatar': account.get('avatar', ''), 'is_active': bool(row['is_active']),
            'grade': grades.get(row['id']),
        })
    return sorted(members, key=lambda m: _plain(m['full_name']))


def filter_members(members: list[dict], q: str = '', grade: str = '', status: str = '') -> list[dict]:
    """The members matching every filter given (search looks in name and email)."""
    needle = _plain(q.strip())
    if needle:
        members = [m for m in members if needle in _plain(m['full_name']) or needle in _plain(m['email'])]
    if grade:
        wanted = '' if grade == NO_GRADE_FILTER else grade
        members = [m for m in members if (m['grade'] or {}).get('id', '') == wanted]
    if status in STATUS_FILTERS:
        members = [m for m in members if m['is_active'] == (status == 'active')]
    return members


def render_members():
    """The members list page."""
    if not runs_current_dojo():
        abort(403)
    from vessel_engine.renderer import render_vessel_template
    role, staff = viewer_role()
    everyone = dojo_members(g.tenant, _current_branch())
    filters = {key: request.args.get(key, '').strip() for key in ('q', 'grade', 'status')}
    return render_vessel_template(
        'members_list.html', dd_role=role, dd_is_staff=staff, active_page='members',
        members=filter_members(everyone, **filters), total_members=len(everyone),
        grades=get_belt_ranks(g.tenant), no_grade_filter=NO_GRADE_FILTER, **filters)


def set_member_active(client_id: str):
    """Mark a member of the current dojo active or inactive, then return to the same filtered list."""
    if not runs_current_dojo():
        abort(403)
    member = next((m for m in dojo_members(g.tenant, _current_branch()) if m['id'] == client_id), None)
    if member is None:
        abort(404)
    from vessel_engine.db import log_action, update_client
    from vessel_engine.routes._helpers import _actor
    active = request.form.get('active') == '1'
    update_client(g.tenant, client_id, is_active=int(active))
    log_action(g.tenant, *_actor(), 'person_active_changed',
               f'Member {client_id} set is_active={int(active)}', request.remote_addr)
    if active:
        flash(gettext('%(name)s is now active.', name=member['full_name']), 'success')
    else:
        flash(gettext('%(name)s is now inactive.', name=member['full_name']), 'success')
    query = request.query_string.decode()
    return redirect('/members' + (f'?{query}' if query else ''))

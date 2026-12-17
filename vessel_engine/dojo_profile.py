"""vessel_engine/dojo_profile.py — a dojo member's own profile pages (Phase 22.2.4, 2026-12-17).

Feeds DojoDesk's faithful ports of the original app's student/profile.html, profile_edit.html and
change_password.html: My Profile (card, grade, personal details, about me), Edit profile (photo,
name, contact, emergency contact, about me) and Change password. Only the member themself reaches
these pages; staff see member details on the member pages (22.2.2).
"""
from datetime import date

from flask import flash, g, redirect, request
from flask_babel import format_date, gettext

from vessel_engine.db import member_profile
from vessel_engine.dojo_dashboard import member_grade, viewer_role

AVATAR_MAX_BYTES = 3 * 1024 * 1024


def _my_member() -> dict | None:
    """The signed-in person's member row in this vessel (personal details included)."""
    from vessel_engine.modules.multi_branch.web import my_client_id
    member_profile.ensure_schema(g.tenant)
    client_id = my_client_id()
    return member_profile.get_member(g.tenant, client_id) if client_id else None


def _iso_date(value: str | None) -> date | None:
    try:
        return date.fromisoformat((value or '')[:10]) if value else None
    except ValueError:
        return None


def _profile_user(member: dict | None) -> dict:
    """The `user` dict the profile templates read, with dates already in the reader's language."""
    person = getattr(g, 'current_person', None) or {}
    member = member or {}
    born, since = _iso_date(member.get('date_of_birth')), _iso_date(member.get('created_at'))
    full_name = member.get('full_name') or person.get('full_name') or ''
    first, _, last = full_name.partition(' ')
    return {
        **{key: member.get(key) or '' for key in (*member_profile.PROFILE_FIELDS, 'phone', 'bio')},
        'full_name': full_name, 'first_name': first, 'last_name': last,
        'email': member.get('email') or person.get('email') or '',
        'date_of_birth_display': format_date(born, 'd MMM yyyy') if born else '',
        'member_since': format_date(since, 'LLLL yyyy') if since else '',
    }


def _render(template: str, **context):
    from vessel_engine.renderer import render_vessel_template
    role, staff = viewer_role()
    return render_vessel_template(template, dd_role=role, dd_is_staff=staff, active_page='profile', **context)


def render_profile():
    """My Profile."""
    member = _my_member()
    return _render('profile.html', user=_profile_user(member),
                   dd_grade=member_grade(g.tenant, (member or {}).get('id', '')))


def _store_avatar(upload) -> str | None:
    """Upload a new photo; return an error message (already translated) or None."""
    from shared_backend.utils.supabase_storage import is_configured, upload_avatar
    if not is_configured():
        return gettext('Photo upload is not available on this server yet.')
    data = upload.read()
    if len(data) > AVATAR_MAX_BYTES:
        return gettext('That photo is too large (3 MB at most).')
    if not (upload.mimetype or '').startswith('image/'):
        return gettext('Please choose an image file (JPG, PNG or GIF).')
    try:
        url = upload_avatar(data, upload.mimetype)
    except RuntimeError:
        return gettext('The photo could not be uploaded. Please try again.')
    from database import open_platform_db
    db = open_platform_db()
    try:
        db.execute("UPDATE identities SET avatar = ? WHERE id = ?", (url, g.current_identity['id']))
        db.commit()
    finally:
        db.close()
    return None


def profile_edit():
    """Edit profile: GET shows the form, POST saves it."""
    member = _my_member()
    if not member:
        return redirect('/profile')
    if request.method == 'GET':
        return _render('profile_edit.html', user=_profile_user(member), error=None)
    try:
        values = member_profile.clean_profile(request.form)
    except member_profile.ProfileError as exc:
        return _render('profile_edit.html', user={**_profile_user(member), **request.form.to_dict()},
                       error=gettext(str(exc)))
    upload = request.files.get('avatar')
    if upload and upload.filename:
        problem = _store_avatar(upload)
        if problem:
            return _render('profile_edit.html', user={**_profile_user(member), **request.form.to_dict()},
                           error=problem)
    member_profile.update_member(g.tenant, member['id'], values)
    flash(gettext('Profile updated.'), 'success')
    return redirect('/profile')


def change_password():
    """Change password: GET shows the form, POST checks and stores the new one."""
    if request.method == 'GET':
        return _render('change_password.html', error=None)
    from vessel_engine.own_password import change_own_password
    new = request.form.get('new_password') or ''
    if new != (request.form.get('new_password2') or ''):
        return _render('change_password.html', error=gettext('Passwords do not match.'))
    problem = change_own_password(g.tenant, g.current_person, request.form.get('current_password') or '', new)
    if problem:
        return _render('change_password.html', error=gettext(problem[1]))
    flash(gettext('Password changed.'), 'success')
    return redirect('/profile')

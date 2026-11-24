"""
Coverage for the Performers export / import-template endpoints and the XLSX/CSV bulk import
(MASTER_PLAN Improvazilla QA, 2026-11-09).

Regressions guarded:
  - EXPORT button was a disabled stub -> /api/person/export now serves XLSX and CSV.
  - File imports never created platform logins -> imported members must exist in persons +
    identities so they can sign in.
  - Spreadsheet formula injection in exported cells.
"""
import csv
import io

import openpyxl
import pytest

HOST = {'Host': 'testschool.localhost'}


@pytest.fixture()
def owner_client(client, vessel_owner, provisioned_vessel):
    _, _, temp_pw = vessel_owner
    client.post('/login', data={'email': 'owner@testschool.local', 'password': temp_pw},
                headers=HOST)
    return client


def _xlsx_bytes(rows):
    wb = openpyxl.Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _upload(client, filename, data):
    return client.post('/api/person/bulk-upload', headers=HOST,
                       data={'file': (io.BytesIO(data), filename)},
                       content_type='multipart/form-data')


class TestExport:
    def test_xlsx_export_has_header_and_owner(self, owner_client):
        res = owner_client.get('/api/person/export?format=xlsx', headers=HOST)
        assert res.status_code == 200
        assert 'spreadsheetml' in res.mimetype
        assert 'attachment' in res.headers['Content-Disposition']
        ws = openpyxl.load_workbook(io.BytesIO(res.data)).active
        assert [c.value for c in ws[1]][:3] == ['Name', 'Email', 'Identity']

    def test_csv_export_default_is_xlsx_and_csv_has_bom(self, owner_client):
        assert 'spreadsheetml' in owner_client.get('/api/person/export', headers=HOST).mimetype
        res = owner_client.get('/api/person/export?format=csv', headers=HOST)
        assert res.status_code == 200
        assert res.mimetype == 'text/csv'
        assert res.data.startswith('﻿'.encode('utf-8'))

    def test_formula_cells_are_neutralised(self, owner_client):
        # CSV keeps the literal text (an .xlsx cell starting '=' is stored as a real formula
        # with no cached value, which the importer reads back as blank).
        body = b'name,email\n"=HYPERLINK(""http://x"")",evil@test.local\n'
        assert len(_upload(owner_client, 'p.csv', body).get_json()['created']) == 1
        res = owner_client.get('/api/person/export?format=csv', headers=HOST)
        text = res.data.decode('utf-8-sig')
        names = [r[0] for r in csv.reader(io.StringIO(text))][1:]
        assert any(n.startswith("'=") for n in names)
        assert not any(n.startswith('=') for n in names)

    def test_template_download(self, owner_client):
        res = owner_client.get('/api/person/import-template?format=csv', headers=HOST)
        assert res.status_code == 200
        header = res.data.decode('utf-8-sig').splitlines()[0]
        assert header == 'name,email,identity,role_type,password,meetup_alias'

    def test_requires_authentication(self, client, provisioned_vessel):
        assert client.get('/api/person/export', headers=HOST).status_code != 200
        assert client.get('/api/person/import-template', headers=HOST).status_code != 200


class TestImport:
    def test_xlsx_import_creates_members_and_logins(self, owner_client):
        body = _xlsx_bytes([
            ['Name', 'E-mail', 'Type', 'Role', 'Password'],
            ['Aya Sato', 'aya@test.local', 'Performer', 'Patron', 'pw-aya-1'],
            ['Ben Ito', 'ben@test.local', 'teacher', '', ''],
        ])
        data = _upload(owner_client, 'roster.xlsx', body).get_json()
        assert data['ok'] is True
        assert len(data['created']) == 2 and data['skipped'] == []

        from database import open_platform_db
        db = open_platform_db()
        try:
            for email, ident in (('aya@test.local', 'student'), ('ben@test.local', 'teacher')):
                p = db.execute("SELECT id FROM persons WHERE email = ?", (email,)).fetchone()
                assert p is not None, f'{email} has no platform login'
                i = db.execute("SELECT identity_type FROM identities WHERE person_id = ? "
                               "AND tenant_slug = 'testschool'", (p['id'],)).fetchone()
                assert i['identity_type'] == ident
        finally:
            db.close()

    def test_bad_rows_are_skipped_with_reasons(self, owner_client):
        csv_text = ('name,email,identity\n'
                    'No Email,,student\n'
                    ',nobody@test.local,student\n'
                    'Odd Role,odd@test.local,wizard\n'
                    'Good One,good@test.local,student\n'
                    'Dupe,good@test.local,student\n')
        data = _upload(owner_client, 'r.csv', csv_text.encode()).get_json()
        assert [u['name'] for u in data['created']] == ['Good One']
        reasons = ' | '.join(s['reason'] for s in data['skipped'])
        assert 'Missing email' in reasons
        assert 'Missing name' in reasons
        assert "Unknown identity 'wizard'" in reasons
        assert 'already exists' in reasons

    def test_rejects_legacy_xls_and_missing_file(self, owner_client):
        assert _upload(owner_client, 'old.xls', b'x').status_code == 400
        res = owner_client.post('/api/person/bulk-upload', headers=HOST,
                                data={}, content_type='multipart/form-data')
        assert res.status_code == 400


class TestImportMeetupAlias:
    def test_alias_column_links_the_member_directly(self, owner_client, provisioned_vessel):
        csv_text = ('name,email,meetup_alias\n'
                    'Aya Sato,aya@test.local,ayasan\n'
                    'Ben Ito,ben@test.local,\n')
        data = _upload(owner_client, 'r.csv', csv_text.encode()).get_json()
        assert data['ok'] is True and len(data['created']) == 2
        assert [h['alias'] for h in data['meetup_linked']] == ['ayasan']

        from shared_backend.services.superuser_service import get_tenant_by_slug
        from vessel_engine.db import _db, _p
        tenant = get_tenant_by_slug('testschool')
        db = _db(tenant)
        rows = dict(db.execute(f"SELECT email, meetup_name FROM {_p(tenant)}_clients "
                               f"WHERE email IN ('aya@test.local','ben@test.local')").fetchall())
        assert rows['aya@test.local'] == 'ayasan'
        assert not rows['ben@test.local']

    def test_alias_header_variants_are_accepted(self, owner_client):
        body = _xlsx_bytes([['Name', 'Email', 'Meetup name'], ['Cai Mori', 'cai@test.local', 'caimori']])
        data = _upload(owner_client, 'r.xlsx', body).get_json()
        assert [h['alias'] for h in data['meetup_linked']] == ['caimori']

    def test_an_alias_already_taken_is_refused_with_a_warning(self, owner_client):
        csv_text = ('name,email,meetup_alias\n'
                    'Dee One,dee@test.local,Shared Handle\n'
                    'Eli Two,eli@test.local,shared handle\n')
        data = _upload(owner_client, 'r.csv', csv_text.encode()).get_json()
        assert len(data['created']) == 2                       # both people are still imported
        assert [h['name'] for h in data['meetup_linked']] == ['Dee One']
        assert any('already belongs to Dee One' in w['reason'] for w in data['warnings'])

    def test_sheet_without_an_alias_column_still_works(self, owner_client):
        data = _upload(owner_client, 'r.csv', b'name,email\nFay Ono,fay@test.local\n').get_json()
        assert len(data['created']) == 1 and data['meetup_linked'] == []

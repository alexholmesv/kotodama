"""
Meetup -> Improvazilla class/session/RSVP sync (scripts/scrape_improvazilla.py).

The page payload below is SYNTHETIC but mirrors the shape observed on the real group page
(2026-11-09): Apollo state inside <script id="__NEXT_DATA__">, Event nodes with dateTime
(+09:00), going.totalCount, maxTickets (0 = no limit), feeSettings, venue __ref, status
ACTIVE|PAST|CANCELLED.
"""
import json
import os
import sqlite3
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))
import scrape_improvazilla as sync  # noqa: E402

BEGINNER = "Improvazilla Impro Dojo (Beginner+)"
SHOW = "TCS Improvazilla Show Workshop Table Reservation"


def _event(eid, title, date, time, going, status='ACTIVE', limit=0, fee=3000):
    return {
        '__typename': 'Event', 'id': eid, 'title': title, 'status': status,
        'eventUrl': f'https://www.meetup.com/x/events/{eid}/',
        'dateTime': f'{date}T{time}:00+09:00', 'endTime': f'{date}T21:30:00+09:00',
        'going': {'__typename': 'GoingRsvpConnection', 'totalCount': going},
        'rsvps({"first":5})': {'totalCount': going}, 'maxTickets': limit,
        'feeSettings': {'amount': fee, 'currency': 'JPY'} if fee else None,
        'venue': {'__ref': 'Venue:1'}, 'description': 'desc',
        # Real pages: eventHosts only carries memberId; the name lives on the Member node.
        'eventHosts': [{'__typename': 'EventHost', 'memberId': '42'}],
        'creatorMember': {'__ref': 'Member:42'},
    }


def _html(events):
    state = {'Venue:1': {'__typename': 'Venue', 'id': '1', 'name': 'Studio Gokko'},
             'Member:42': {'__typename': 'Member', 'id': '42', 'name': 'Chris Wells'}}
    state.update({f'Event:{e["id"]}': e for e in events})
    data = {'props': {'pageProps': {'__APOLLO_STATE__': state}}}
    return f'<html><script id="__NEXT_DATA__" type="application/json">{json.dumps(data)}</script></html>'


def _events(going=(9, 3, 4)):
    return sync.parse_events(_html([
        _event('1', BEGINNER, '2026-11-04', '19:30', 14, status='PAST'),
        _event('2', BEGINNER, '2026-11-11', '19:30', going[0]),
        _event('3', BEGINNER, '2026-11-18', '19:30', going[1], limit=20),
        _event('4', BEGINNER, '2026-11-25', '19:30', 0, status='CANCELLED'),
        _event('5', SHOW, '2026-11-13', '19:30', going[2], fee=0),
    ]))


@pytest.fixture()
def tenant(provisioned_vessel, flask_app):
    # vessel_engine.db helpers read through flask.g, so run inside an app context.
    with flask_app.app_context():
        yield provisioned_vessel[0]


def P(tenant):
    return tenant.get('arcana_tier') or tenant['schema_prefix']


def _rows(tenant, sql, args=()):
    from vessel_engine.db._helpers import _db
    return [dict(r) for r in _db(tenant).execute(sql, args).fetchall()]


class TestParse:
    def test_fields(self):
        by_id = {e['id']: e for e in _events()}
        assert by_id['2']['going'] == 9 and by_id['2']['limit'] is None
        assert by_id['3']['limit'] == 20
        assert by_id['2']['venue'] == 'Studio Gokko'
        assert (by_id['2']['date'], by_id['2']['time']) == ('2026-11-11', '19:30')
        assert sync.format_fee(3000, 'JPY') == '¥3,000' and sync.format_fee(None, 'JPY') is None

    def test_missing_next_data_raises(self):
        with pytest.raises(ValueError):
            sync.parse_events('<html>blocked</html>')

    def test_groups_series_and_splits_shows(self):
        classes, shows = sync.group_series(_events())
        assert len(classes) == 1 and len(next(iter(classes.values()))) == 4
        assert len(shows) == 1


class TestSync:
    def test_one_class_many_sessions_with_rsvps(self, tenant):
        out = sync.sync_events_into(tenant, _events())
        p = P(tenant)
        assert out['new_classes'] == 1 and out['new_sessions'] == 3 and out['ignored_past'] == 1
        cls = _rows(tenant, f'SELECT * FROM {p}_classes')
        assert len(cls) == 1
        assert (cls[0]['name'], cls[0]['schedule_day'], cls[0]['fee']) == (BEGINNER, 'Wednesday', '¥3,000')
        assert cls[0]['instructor'] == 'Chris Wells' and cls[0]['min_attendees'] == 6
        ses = {r['session_date']: r for r in _rows(tenant, f'SELECT * FROM {p}_class_sessions')}
        assert ses['2026-11-11']['rsvp_count'] == 9
        assert ses['2026-11-18']['rsvp_limit'] == 20
        assert ses['2026-11-25']['status'] == 'cancelled'
        assert '2026-11-04' not in ses  # PAST events are not imported
        assert ses['2026-11-11']['room'] == 'Studio Gokko'

    def test_resync_is_idempotent_and_refreshes_attendees(self, tenant):
        p = P(tenant)
        sync.sync_events_into(tenant, _events())
        out = sync.sync_events_into(tenant, _events(going=(12, 3, 4)))
        assert out['new_classes'] == 0 and out['new_sessions'] == 0 and out['updated_sessions'] == 3
        assert len(_rows(tenant, f'SELECT id FROM {p}_classes')) == 1
        assert len(_rows(tenant, f'SELECT id FROM {p}_class_sessions')) == 3
        got = _rows(tenant, f"SELECT rsvp_count FROM {p}_class_sessions WHERE session_date = '2026-11-11'")
        assert got[0]['rsvp_count'] == 12

    def test_shows_skipped_when_module_tables_absent(self, tenant):
        out = sync.sync_events_into(tenant, _events())
        assert out['skipped_shows'] == 1 and out['new_shows'] == 0

    def test_shows_imported_when_tables_exist(self, tenant):
        from vessel_engine.modules.shows.db import _ensure_shows_schema
        _ensure_shows_schema(tenant)
        out = sync.sync_events_into(tenant, _events())
        p = P(tenant)
        assert out['new_shows'] == 1
        assert _rows(tenant, f'SELECT tickets_sold FROM {p}_shows')[0]['tickets_sold'] == 4

    def test_soft_deleted_class_comes_back_on_resync(self, tenant):
        p = P(tenant)
        sync.sync_events_into(tenant, _events())
        from vessel_engine.db._helpers import _db
        db = _db(tenant)
        db.execute(f"UPDATE {p}_classes SET deleted_at = '2026-11-01', is_active = 0")
        db.commit()
        out = sync.sync_events_into(tenant, _events())
        row = _rows(tenant, f'SELECT deleted_at, is_active FROM {p}_classes')
        assert out['restored_classes'] == 1 and out['new_classes'] == 0
        assert len(row) == 1 and row[0]['deleted_at'] is None and row[0]['is_active'] == 1

    def test_deactivated_class_stays_deactivated(self, tenant):
        p = P(tenant)
        sync.sync_events_into(tenant, _events())
        from vessel_engine.db._helpers import _db
        db = _db(tenant)
        db.execute(f"UPDATE {p}_classes SET is_active = 0")
        db.commit()
        out = sync.sync_events_into(tenant, _events())
        assert out['restored_classes'] == 0
        assert _rows(tenant, f'SELECT is_active FROM {p}_classes')[0]['is_active'] == 0


class TestManualEditsSurviveResync:
    def test_instructor_and_minimum_are_not_overwritten(self, tenant):
        from vessel_engine.db._helpers import _db
        p = P(tenant)
        sync.sync_events_into(tenant, _events())
        db = _db(tenant)
        db.execute(f"UPDATE {p}_classes SET instructor = 'Someone Else', min_attendees = 4")
        db.commit()
        sync.sync_events_into(tenant, _events())
        row = _rows(tenant, f'SELECT instructor, min_attendees FROM {p}_classes')[0]
        assert (row['instructor'], row['min_attendees']) == ('Someone Else', 4)


class TestConfirmation:
    def test_pending_below_minimum_confirmed_at_minimum(self):
        from vessel_engine.db.session_rsvps import confirmation
        assert confirmation(2, 6) == {'min': 6, 'rsvp': 2, 'pct': 33, 'confirmed': False}
        assert confirmation(6, 6)['confirmed'] is True
        assert confirmation(9, 6)['pct'] == 100          # capped
        assert confirmation(0, 6)['pct'] == 0 and confirmation(None, 6)['confirmed'] is False
        assert confirmation(3, None) is None and confirmation(3, 0) is None


class TestReadHelpers:
    def test_empty_before_first_sync(self, tenant):
        from vessel_engine.db.session_rsvps import get_last_sync, get_next_sessions, get_session_rsvps
        assert get_session_rsvps(tenant, '2026-01-01', '2026-12-31') == {}
        assert get_next_sessions(tenant, '2026-11-09') == {}
        assert get_last_sync(tenant) is None

    def test_after_sync(self, tenant):
        from vessel_engine.db.session_rsvps import get_last_sync, get_next_sessions, get_session_rsvps
        sync.sync_events_into(tenant, _events())
        cid = _rows(tenant, f"SELECT id FROM {P(tenant)}_classes")[0]['id']
        rs = get_session_rsvps(tenant, '2026-11-01', '2026-11-30')
        assert rs[(cid, '2026-11-11')]['rsvp'] == 9
        assert rs[(cid, '2026-11-25')]['status'] == 'cancelled'
        nxt = get_next_sessions(tenant, '2026-11-09')[cid]
        assert (nxt['date'], nxt['rsvp']) == ('2026-11-11', 9)
        assert get_last_sync(tenant)


class TestScraperSelection:
    def test_vessel_specific_scraper_with_bigyes_fallback(self):
        from vessel_engine.routes.schedule import _scraper
        assert _scraper({'vessel_slug': 'improvazilla'}).__name__ == 'scrape_improvazilla'
        assert _scraper({'vessel_slug': 'bigyes'}).__name__ == 'scrape_bigyes'
        assert _scraper().__name__ == 'scrape_bigyes'
        assert _scraper({'vessel_slug': 'unknown-vessel'}).__name__ == 'scrape_bigyes'


# --- full attendee list (gql2) ------------------------------------------------------------

def _node(name, guests=0, status='YES'):
    return {'node': {'status': status, 'guestsCount': guests, 'member': {'name': name}}}


class _Resp:
    def __init__(self, payload):
        self._p = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._p


def _page(edges, more=False, cursor=None):
    return _Resp({'data': {'event': {'rsvps': {
        'edges': edges, 'pageInfo': {'hasNextPage': more, 'endCursor': cursor}}}}})


class TestFetchRsvps:
    def test_paginates_parses_guests_and_filters_non_yes(self):
        pages = [_page([_node('Alexander Holmes', 1), _node('Waiter', status='WAITLIST')], True, 'c1'),
                 _page([_node('Aya Sato')])]
        sent = []

        def post(url, json=None, **kw):
            sent.append(json['variables'])
            return pages.pop(0)

        got = sync.fetch_event_rsvps('2', post=post)
        assert got == [{'name': 'Alexander Holmes', 'guests': 1}, {'name': 'Aya Sato', 'guests': 0}]
        assert [v['after'] for v in sent] == [None, 'c1']

    def test_graphql_errors_raise(self):
        post = lambda *a, **k: _Resp({'errors': [{'message': 'nope'}]})
        with pytest.raises(ValueError):
            sync.fetch_event_rsvps('2', post=post)

    def test_runaway_pagination_raises(self):
        post = lambda *a, **k: _page([_node('A')], True, 'again')
        with pytest.raises(ValueError):
            sync.fetch_event_rsvps('2', post=post)


class TestAttachRsvps:
    def test_skips_cancelled_past_and_shows_and_counts_failures(self):
        events = _events()
        calls = []

        def fetch(eid):
            calls.append(eid)
            if eid == '3':
                raise RuntimeError('blocked')
            return [{'name': 'A', 'guests': 0}]

        failures = sync.attach_rsvps(events, fetch=fetch)
        by_id = {e['id']: e for e in events}
        assert sorted(calls) == ['2', '3'] and failures == 1
        assert by_id['2']['rsvps'] == [{'name': 'A', 'guests': 0}] and by_id['3']['rsvps'] is None


class TestSyncFullList:
    def _sync(self, tenant, rsvps, attendees=None):
        events = _events()
        for e in events:
            if e['id'] == '2':
                e['rsvps'] = rsvps
                if attendees is not None:
                    e['attendees'] = attendees
        return sync.sync_events_into(tenant, events)

    def test_full_list_mirrors_meetup_with_guests_and_removes_cancellations(self, tenant):
        self._sync(tenant, [{'name': 'Alexander Holmes', 'guests': 1}, {'name': 'Aya Sato', 'guests': 0}])
        rows = _rows(tenant, 'SELECT meetup_name, guests FROM ' + P(tenant) + '_session_attendees ORDER BY meetup_name')
        assert [(r['meetup_name'], r['guests']) for r in rows] == [('Alexander Holmes', 1), ('Aya Sato', 0)]
        stats = self._sync(tenant, [{'name': 'Alexander Holmes', 'guests': 1}])
        assert stats['signups_removed'] == 1
        assert len(_rows(tenant, 'SELECT id FROM ' + P(tenant) + '_session_attendees')) == 1

    def test_failed_fetch_keeps_existing_and_never_prunes(self, tenant):
        self._sync(tenant, [{'name': 'Alexander Holmes', 'guests': 1}, {'name': 'Aya Sato', 'guests': 0}])
        stats = self._sync(tenant, None, attendees=['Alexander Holmes'])
        assert stats['signups_removed'] == 0
        assert len(_rows(tenant, 'SELECT id FROM ' + P(tenant) + '_session_attendees')) == 2

"""FR-15 and FR-16 use the same fixed creation period and clock."""
import pytest

import lifecycle
from db import connect


PERIOD = '?start=2026-01-01&end=2026-01-02'
API = '/api/desk/reports'


@pytest.fixture
def records(manager, settings, monkeypatch):
    monkeypatch.setattr(lifecycle, 'now', lambda: '2026-01-03T00:00:00+00:00')
    with connect(settings.database) as db:
        db.execute("INSERT INTO requesters(email,name) VALUES ('a@example.test','A')")
        db.execute("INSERT INTO technicians VALUES (1,'tech@example.test','Alex',1)")
        db.executemany('''INSERT INTO tickets
            (id,description,requester_email,category_id,technician_id,created_at,due_at,resolved_at,status)
            VALUES (?,'Example','a@example.test',(SELECT id FROM categories WHERE name=?),?,?,?,?,?)''', [
            (1, 'Printer', 1, '2026-01-01T00:00:00+00:00', '2026-01-01T02:00:00+00:00',
             '2026-01-01T02:00:00+00:00', 'closed'),
            (2, 'Network', 1, '2026-01-01T12:00:00+00:00', '2026-01-01T16:00:00+00:00',
             '2026-01-01T18:00:00+00:00', 'resolved'),
            (3, 'Printer', None, '2026-01-02T00:00:00+00:00', '2026-01-02T04:00:00+00:00', None, 'open'),
            (4, None, None, '2026-01-02T23:59:59+00:00', None, None, 'open'),
            (5, 'Printer', None, '2025-12-31T23:59:59+00:00', '2026-01-01T01:00:00+00:00', None, 'open'),
            (6, None, None, '2026-01-03T00:00:00+00:00', None, None, 'open')])
        db.execute("""INSERT INTO tickets(description,created_at,status)
                      VALUES ('Demo','2026-01-01T12:00:00+00:00','open')""")
        for _ in range(2):
            lifecycle.event(db, 2, 'tech@example.test', 'resolve', 'Fixed', 'open', 'resolved')
            lifecycle.event(db, 2, 'a@example.test', 'feedback', 'Still broken', 'resolved', 'open')
        lifecycle.event(db, 2, 'tech@example.test', 'resolve', 'Fixed again', 'open', 'resolved')
    return manager


def test_FR_15_counts_and_filters(records):
    """FR-15 includes both creation dates and counts each matching desk ticket once."""
    for query, expected in [
        ('', {'Printer': 2, 'Network': 1, None: 1}),
        ('&category=Printer', {'Printer': 2}),
        ('&technician_id=1', {'Printer': 1, 'Network': 1}),
        ('&category=Printer&technician_id=1', {'Printer': 1}),
        ('&technician_id=99', {})]:
        result = records.get(API + PERIOD + query).json
        assert {r['category']: r['count'] for r in result['categories']} == expected
        assert result['total'] == sum(expected.values())
    page = records.get('/admin/reports' + PERIOD).text
    assert 'Unclassified' in page and 'Total tickets' in page and '<strong>4</strong>' in page


def test_FR_16_resolution_times_and_reopens(records):
    """FR-16 counts distinct reopens and distinguishes missing medians from zero hours."""
    result = records.get(API + PERIOD).json
    assert result['median_hours'] == 4  # 2 and 6 hours
    assert result['overdue'] == 2  # late resolution and unresolved past due
    assert result['reopened'] == 1
    assert records.get(API + PERIOD + '&category=Printer').json['median_hours'] == 2
    day = '?start=2026-01-02&end=2026-01-02'
    result = records.get(API + day).json
    assert result['median_hours'] is None and result['overdue'] == 1 and not result['reopened']
    assert 'no data' in records.get('/admin/reports' + day).text
    assert '4 hours' in records.get('/admin/reports' + PERIOD).text


def test_FR_15_FR_16_invalid_period_and_access(manager, student, client):
    for query in ('?start=2026-01-03&end=2026-01-02', '?start=2026-02-30&end=2026-03-01',
                  '?end=2026-01-02', PERIOD + '&technician_id=-1'):
        response = manager.get(API + query)
        assert response.status_code == 400 and response.json['error']
        assert manager.get('/admin/reports' + query).status_code == 400
    assert client.get(API + PERIOD).status_code == 401
    assert student.get(API + PERIOD).status_code == 403

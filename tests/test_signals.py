"""SISE item 6 / SR-01. Synthetic inputs only."""
from datetime import datetime, timedelta

import pytest

from db import connect, init_db
from signals import MASK, redact


def rows(settings):
    with connect(settings.database) as db:
        return [dict(r) for r in db.execute('SELECT * FROM signals ORDER BY id')]


@pytest.mark.parametrize('example', [
    'PaSSword = "demo value with spaces!"', 'pwd: demo789', 'my password is demo-value',
    'access_token=demo123', 'Access Token: demo456', 'API key demo1234',
    'Authorization: Basic ZGVtbzpkZW1v', 'Bearer demo.12345-ABC',
    'credentials: demo-user:demo-password', 'username=demo password=demo123',
    'https://demo-user:demo-pass@example.test/private',
    'github_pat_demo12345', 'eyJdemo.eyJpayload.demo123',
    'private_key: -----BEGIN PRIVATE KEY-----\ndemo\n-----END PRIVATE KEY-----',
    '-----BEGIN PRIVATE KEY-----\ndemo\n-----END PRIVATE KEY-----',
])
def test_sr01_secret_formats(example):
    assert redact('VPN unavailable. ' + example) == 'VPN unavailable. ' + MASK
    assert redact('I need a password reset for Moodle') == 'I need a password reset for Moodle'


def test_sr01_redaction_and_commit_before_ai(student, retriever, monkeypatch, settings):
    seen = []

    def retrieve(description, exclude=()):
        seen.append((description, rows(settings)))
        from smart.adapter import RetrievalResult
        return RetrievalResult(None, None, None, 'Empty catalog', 'stub', 1., 'no_match')

    monkeypatch.setattr(retriever, 'retrieve', retrieve)
    text = 'Network connection keeps failing.\nPassword: demo123\nBearer demo.token'
    result = student.post('/api/tickets', json={'description': text})
    assert result.status_code == 201
    expected = 'Network connection keeps failing.\n[REDACTED]\n[REDACTED]'
    assert len(seen) == 1 and seen[0][0] == expected
    signal, = seen[0][1]
    assert signal['source'] == 'ai_demo' and signal['event_type'] == 'ticket_submitted'
    assert signal['ticket_id'] == result.json['ticket_id']
    assert signal['description_length'] == len(expected)
    assert datetime.fromisoformat(signal['occurred_at']).utcoffset() == timedelta(0)
    assert 'demo123' not in str(signal) and 'sam@example.test' not in str(signal)
    with connect(settings.database) as db:
        assert db.execute('SELECT description FROM tickets').fetchone()[0] == expected


def test_sr01_feedback_becomes_previous_failure(student, sign_in, known_issue, settings):
    def submit(browser, description):
        result = browser.post('/api/tickets', json={'description': description})
        assert result.status_code == 201
        return result.json['ticket_id']

    tid = submit(student, known_issue)
    url = f'/api/tickets/{tid}/feedback'
    assert student.post(url, json={}).status_code == 400
    assert student.post(url, json={'outcome': 'failed'}).status_code == 200
    assert student.post(url, json={'outcome': 'failed'}).status_code == 409
    second = submit(student, '   ' + known_issue.upper().replace(' ', '  '))
    # The same text failed before, so a person must approve the article first.
    assert student.post(f'/api/tickets/{second}/feedback', json={'outcome': 'helpful'}).status_code == 409
    helpdesk = sign_in('desk@example.test', 'agent')
    review = next(r for r in helpdesk.get('/api/reviews').json if r['ticket_id'] == second)
    assert helpdesk.post(f"/api/reviews/{review['id']}/approve",
                         json={'reason': 'The article fits this issue.'}).status_code == 200
    assert student.post(f'/api/tickets/{second}/feedback', json={'outcome': 'helpful'}).status_code == 200
    submit(student, known_issue)
    submit(student, 'A completely different incident.')
    submit(sign_in('new@example.test', 'requester'), known_issue)
    records = rows(settings)
    assert [(r['event_type'], r['repeated_incident_count'], r['previous_failed_solutions'])
            for r in records] == [
        ('ticket_submitted', 0, 0), ('solution_failed', 0, 0),
        ('ticket_submitted', 1, 1), ('solution_helpful', 1, 1),
        ('ticket_submitted', 2, 1), ('ticket_submitted', 0, 0), ('ticket_submitted', 0, 0)]
    assert records[1]['ticket_id'] == tid and records[1]['article_id'] == 1


def test_sr01_desk_submission_and_missing_inputs(client, student, settings, retriever, monkeypatch):
    monkeypatch.setattr(retriever, 'retrieve', lambda *_, **__: pytest.fail('Unexpected model call'))
    form = dict(email='sam@example.test', name='Sam', subject='password: demo987')
    for invalid in (None, '', 42, '   ', 'too short'):
        data = {'description': invalid}
        assert student.post('/api/tickets', json=data).status_code == 400
        assert client.post('/api/desk/tickets', json=dict(form, **data)).status_code == 400
    assert not rows(settings)
    for secret in ('demo123', 'demo456'):
        result = client.post('/api/desk/tickets', json=dict(
            form, description='Campus Wi-Fi is not connecting. token=' + secret))
        assert result.status_code == 201
        assert result.json['support_queue'] == 'IT security and accounts'
        assert result.json['article'] is None
    assert [(r['source'], r['repeated_incident_count']) for r in rows(settings)] == [
        ('desk', 0), ('desk', 1)]
    with connect(settings.database) as db:
        for table in ('tickets', 'history', 'outbox', 'signals'):
            for row in db.execute('SELECT * FROM ' + table):
                assert all(secret not in str(tuple(row)) for secret in ('demo123', 'demo456', 'demo987'))
    secret_only = student.post('/api/tickets', json={'description': 'access_token=demo12345'})
    assert secret_only.json['status'] == 'escalated'


def test_sr01_no_fake_monitoring_inputs(manager, settings):
    assert manager.post('/api/demo/evaluate').status_code == 200
    assert not rows(settings)


def test_sr01_upgrade_without_backfill(settings):
    init_db(settings.database)
    with connect(settings.database) as db:
        db.execute('DROP TABLE signals')
        db.execute("INSERT INTO tickets(description,status,created_at) VALUES ('Legacy','open','2026')")
    init_db(settings.database)
    init_db(settings.database)
    assert not rows(settings)

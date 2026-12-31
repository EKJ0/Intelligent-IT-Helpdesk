"""Unit 10, Pattern 4: Data Export API (SEC-05).

These checks use only HTTP and the saved rows, so they do not depend on how the export is written.
"""
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest

from config import Settings
from smart.adapter import RetrievalResult

URL = '/api/export'
SAM, ROBIN = 'sam@example.test', 'robin@example.test'
REASON = 'Internal note about this case.'


def rows(settings, sql, *values):
    db = sqlite3.connect(settings.database)
    try:
        result = db.execute(sql, values).fetchall()
        db.commit()
        return result
    finally:
        db.close()


@pytest.fixture
def robin(sign_in):
    return sign_in(ROBIN, 'requester')


@pytest.fixture
def uncertain(retriever, monkeypatch):
    """The model is not certain, so every suggestion waits for a person."""
    monkeypatch.setattr(retriever, 'retrieve', lambda *_, **__: RetrievalResult(
        2, 0.3, None, 'Closest article.', 'test-model', 1.0, None, 1))


def desk_ticket(browser, email, text, **extra):
    data = dict(name='Test Person', email=email, description=text, **extra)
    response = browser.post('/api/desk/tickets', json=data)
    assert response.status_code == 201
    return response.json['ticket_id']


def test_export_needs_sign_in(client, settings):
    assert client.get(URL).status_code == 401
    assert rows(settings, 'SELECT count(*) FROM export_requests') == [(0,)]


def test_export_contains_profile_tickets_feedback_and_ai_decisions(student, known_issue):
    desk = desk_ticket(student, SAM, 'The monitor in the library stays dark.', department='History', phone='555-0100')
    shown = student.post('/api/tickets', json={'description': known_issue}).json
    student.post(f"/api/tickets/{shown['ticket_id']}/feedback", json={'outcome': 'helpful', 'comment': 'Thanks a lot'})

    assert URL in student.get('/').text and URL in student.get('/desk').text
    response = student.get(URL)
    assert response.status_code == 200 and response.mimetype == 'application/json'
    assert 'attachment' in response.headers['Content-Disposition']
    assert response.headers['Cache-Control'] == 'no-store'
    data = json.loads(response.data)
    assert data['schema_version'] == 1 and datetime.fromisoformat(data['exported_at']).tzinfo
    assert data['profile']['email'] == SAM and data['profile']['role'] == 'requester'
    assert data['profile']['contact'] == dict(name='Test Person', department='History', phone='555-0100')
    assert [t['id'] for t in data['tickets']] == [desk, shown['ticket_id']]
    assert data['tickets'][0]['description'] == 'The monitor in the library stays dark.'
    assert data['tickets'][0]['history'][0]['author'] == 'you'
    assert [(f['ticket_id'], f['outcome'], f['comment'], f['article_id']) for f in data['feedback']] == [
        (shown['ticket_id'], 'helpful', 'Thanks a lot', 1)]
    decision = next(d for d in data['ai_decisions'] if d['ticket_id'] == shown['ticket_id'])
    assert decision['shown_article']['article_id'] == 1 and decision['shown_article']['method'] == 'model'
    assert decision['proposal']['similarity'] == pytest.approx(shown['similarity'])


def test_export_never_contains_data_of_another_user(student, robin, known_issue):
    desk_ticket(student, SAM, 'Private text of Sam about a scanner.')
    ticket = student.post('/api/tickets', json={'description': known_issue}).json['ticket_id']
    student.post(f'/api/tickets/{ticket}/feedback', json={'outcome': 'failed', 'comment': 'Comment of Sam'})
    own = desk_ticket(robin, ROBIN, 'Private text of Robin about a keyboard.')

    export = robin.get(URL)
    assert [t['id'] for t in export.json['tickets']] == [own]
    assert export.json['feedback'] == []
    for private in (SAM, 'of Sam', known_issue):
        assert private not in export.text
    assert ROBIN not in student.get(URL).text


@pytest.mark.parametrize('role', ['requester', 'agent', 'technician', 'manager'])
def test_nobody_can_name_another_user(student, sign_in, settings, role):
    desk_ticket(student, SAM, 'Private text of Sam about a scanner.')
    other = sign_in('other@example.test', role)
    for query in ('?email=' + SAM, '?user_id=1', '?account=1', '?ticket_id=1'):
        refused = other.get(URL + query)
        assert refused.status_code == 403 and 'of Sam' not in refused.text
    assert other.get(URL + '/1').status_code == 404
    own = other.get(URL, headers={'X-User': SAM, 'X-Role': 'manager'}, json={'email': SAM})
    assert own.json['profile']['email'] == 'other@example.test' and own.json['tickets'] == []
    assert [r[0] for r in rows(settings, 'SELECT outcome FROM export_requests ORDER BY id')] == [
        'refused'] * 4 + ['exported']


def test_staff_details_and_internal_reasons_are_left_out(student, sign_in, uncertain, manager):
    agent, tech = sign_in('desk@example.test', 'agent'), sign_in('tech@example.test', 'technician')
    manager.post('/api/desk/categories', json={'name': 'Display'})
    manager.post('/api/desk/rules', json=dict(category='Display', urgency='high', impact='one',
                                              priority='high', response_hours=8))
    technician = manager.post('/api/desk/technicians', json=dict(
        name='Alex Private', email='tech@example.test', skills=['Display'], available=True)).json['id']
    desk = desk_ticket(student, SAM, 'The monitor in the library stays dark.')
    url = f'/api/desk/tickets/{desk}'
    assert agent.post(url + '/classify', json=dict(category='Display', urgency='high', impact='one')).status_code == 200
    assert agent.post(url + '/assign', json={'technician_id': technician}).status_code == 200
    assert tech.post(url + '/resolve', json=dict(cause='Loose cable', solution_steps='Cable replaced')).status_code == 200
    assert student.post(url + '/feedback', json={'outcome': 'solved', 'comment': 'Works'}).status_code == 200

    ticket = student.post('/api/tickets', json={'description': 'My university VPN disconnects often.'}).json
    review = agent.get('/api/reviews').json[0]['id']
    assert agent.post(f'/api/reviews/{review}/override', json=dict(reason=REASON, article_id=2)).status_code == 200

    export = student.get(URL)
    for private in ('desk@example.test', 'tech@example.test', 'Alex Private', REASON):
        assert private not in export.text
    assert export.json['tickets'][0]['solution_steps'] == 'Cable replaced'
    assert export.json['feedback'][0]['text'] == 'solved Works'
    decision = next(d for d in export.json['ai_decisions'] if d['ticket_id'] == ticket['ticket_id'])
    assert decision['proposal']['article_id'] == 1 and decision['shown_article']['article_id'] == 2
    assert decision['human_review']['decisions'][0]['decision'] == 'override'
    assert decision['human_review']['decisions'][0]['written_reason_recorded'] is True


def test_export_does_not_bypass_the_human_review(student, uncertain):
    """An article that waits for a person is announced, but not named."""
    ticket = student.post('/api/tickets', json={'description': 'My university VPN disconnects often.'}).json
    for status in ('pending', 'withdrawn'):
        decision = student.get(URL).json['ai_decisions'][0]
        assert decision['human_review']['status'] == status and decision['proposal_withheld'] is True
        assert decision['proposal'] is None and decision['shown_article'] is None
        assert decision['human_review']['routing_reasons'] is None
        student.post(f"/api/tickets/{ticket['ticket_id']}/feedback", json={'outcome': 'needs_human'})


def test_rate_limit_counts_each_account_and_ends(app, student, robin, settings):
    app.config['EXPORT_LIMIT'] = 2
    assert [student.get(URL).status_code for _ in range(3)] == [200, 200, 429]
    blocked = student.get(URL)
    assert 0 < int(blocked.headers['Retry-After']) <= 3600 and 'profile' not in blocked.json
    assert robin.get(URL).status_code == 200
    earlier = (datetime.now(timezone.utc) - timedelta(hours=1, seconds=1)).isoformat()
    rows(settings, "UPDATE export_requests SET requested_at=? WHERE outcome='exported'", earlier)
    assert student.get(URL).status_code == 200


def test_parallel_requests_cannot_pass_the_limit(app, student, sign_in):
    app.config['EXPORT_LIMIT'] = 2
    cookie = student.get_cookie('helpwise_session').value

    def request(_):
        browser = app.test_client()
        browser.set_cookie('helpwise_session', cookie)
        return browser.get(URL).status_code
    with ThreadPoolExecutor(6) as pool:
        assert sorted(pool.map(request, range(6))) == [200, 200, 429, 429, 429, 429]


def test_every_export_request_is_logged(app, student, settings):
    app.config['EXPORT_LIMIT'] = 1
    student.get(URL)
    student.get(URL)
    student.get(URL + '?email=' + ROBIN)
    log = rows(settings, '''SELECT a.email,e.outcome,e.requested_at FROM export_requests e
                            JOIN accounts a ON a.id=e.account_id ORDER BY e.id''')
    assert [r[:2] for r in log] == [(SAM, 'exported'), (SAM, 'rate_limited'), (SAM, 'refused')]
    assert all(datetime.fromisoformat(r[2]).tzinfo for r in log)
    audit = [json.loads(r[0]) for r in rows(settings, 'SELECT payload FROM decision_audit')]
    assert [e['event'] for e in audit] == ['data_export'] and SAM not in str(audit)
    assert app.test_cli_runner().invoke(args=['verify-audit']).exit_code == 0


def test_no_data_leaves_without_a_log_entry(student, settings, monkeypatch):
    from smart import audit

    def fail(*args, **kwargs):
        raise audit.AuditError('Write failed')
    monkeypatch.setattr(audit, '_append', fail)
    response = student.get(URL)
    assert response.status_code == 500 and SAM not in response.text


@pytest.mark.parametrize('value', ['0', '-1', '101', 'many'])
def test_the_limit_cannot_be_switched_off(monkeypatch, value):
    monkeypatch.setenv('HELPWISE_EXPORT_LIMIT', value)
    with pytest.raises(ValueError, match='HELPWISE_EXPORT_LIMIT'):
        Settings.from_env()

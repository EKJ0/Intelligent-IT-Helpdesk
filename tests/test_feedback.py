"""SR-13 feedback on recommended articles: saved once, linked, and followed by an action."""
from concurrent.futures import ThreadPoolExecutor

import pytest

from db import connect, init_db
from signals import MASK

SAM = 'sam@example.test'
VPN = 'My university VPN disconnects every five minutes.'


def query(settings, sql, *params):
    with connect(settings.database) as db:
        return [dict(r) for r in db.execute(sql, params)]


@pytest.fixture
def agent(sign_in):
    return sign_in('agent@example.test', 'agent')


@pytest.fixture
def suggested(student, known_issue):
    result = student.post('/api/tickets', json={'description': known_issue}).json
    assert result['status'] == 'solution_suggested'
    return result['ticket_id']


def answer(browser, ticket, outcome, **extra):
    return browser.post(f'/api/tickets/{ticket}/feedback', json=dict(outcome=outcome, **extra))


@pytest.mark.parametrize('outcome, event, action, status', [
    ('helpful', 'solution_helpful', 'resolved', 'resolved'),
    ('failed', 'solution_failed', 'handed_to_staff', 'open'),
    ('needs_human', 'human_requested', 'handed_to_staff', 'open')])
def test_feedback_is_an_event_linked_to_ticket_and_recommendation(
        student, suggested, settings, outcome, event, action, status):
    result = answer(student, suggested, outcome, comment=' password: demo123 ')
    assert result.status_code == 200
    assert (result.json['next_action'], result.json['status']) == (action, status)
    row, = query(settings, '''SELECT f.*,r.article_id,r.article_version,r.method,r.similarity,
        s.event_type,s.source,s.ticket_id AS signal_ticket,s.article_id AS signal_article,s.occurred_at
        FROM feedback f JOIN recommendations r ON r.id=f.recommendation_id JOIN signals s ON s.id=f.signal_id''')
    assert row['ticket_id'] == row['signal_ticket'] == suggested
    assert (row['outcome'], row['next_action'], row['comment']) == (outcome, action, MASK)
    assert (row['event_type'], row['source'], row['signal_article']) == (event, 'ai_demo', 1)
    assert (row['article_id'], row['article_version'], row['method']) == (1, 1, 'model')
    assert row['similarity'] >= 0.70 and row['occurred_at']


def test_feedback_keeps_the_article_version_that_was_shown(student, suggested, settings):
    with connect(settings.database) as db:
        db.execute("UPDATE articles SET version=2,title='New' WHERE id=1")
    answer(student, suggested, 'failed')
    row, = query(settings, 'SELECT article_version FROM recommendations')
    assert row['article_version'] == 1


def test_failed_article_reaches_staff_and_can_be_solved(student, agent, sign_in, suggested, settings):
    assert agent.get('/api/desk/tickets').json == []
    answer(student, suggested, 'failed', comment='Still disconnects')
    ticket, = agent.get('/api/desk/tickets?queue=triage').json
    assert (ticket['id'], ticket['status'], ticket['category']) == (suggested, 'open', None)
    assert (ticket['requester_email'], ticket['support_queue'], ticket['article_id']) == (SAM, 'General IT support', 1)
    entry, = agent.get(f'/api/desk/tickets/{suggested}').json['history']
    assert entry['type'] == 'handover' and 'Still disconnects' in entry['text']
    assert query(settings, 'SELECT recipient FROM outbox') == [{'recipient': SAM}]

    manager = sign_in('manager@example.test', 'manager')
    rule = dict(category='VPN', urgency='high', impact='one', priority='high', response_hours=4)
    tech = dict(email='tech@example.test', name='Alex', skills=['VPN'], available=True)
    assert manager.post('/api/desk/rules', json=rule).status_code == 200
    tech_id = manager.post('/api/desk/technicians', json=tech).json['id']
    url = f'/api/desk/tickets/{suggested}/'
    assert agent.post(url + 'classify', json=rule).status_code == 200
    assert agent.post(url + 'assign', json={'technician_id': tech_id}).status_code == 200
    worker = sign_in(tech['email'], 'technician')
    assert worker.post(url + 'resolve', json=dict(cause='Profile', solution_steps='New profile')).status_code == 200
    assert student.post(url + 'feedback', json={'outcome': 'solved'}).json['status'] == 'closed'


def test_person_can_be_requested_without_an_article(student, agent, settings):
    ticket = student.post('/api/tickets', json={'description': 'My coffee machine is leaking water.'}).json
    assert ticket['status'] == 'escalated'
    assert answer(student, ticket['ticket_id'], 'failed').status_code == 409
    assert answer(student, ticket['ticket_id'], 'needs_human').json['next_action'] == 'handed_to_staff'
    assert query(settings, 'SELECT recommendation_id FROM feedback') == [{'recommendation_id': None}]
    assert [t['support_queue'] for t in agent.get('/api/desk/tickets').json] == ['General IT support']


@pytest.mark.parametrize('second', ['failed', 'helpful', 'needs_human'])
def test_second_answer_is_rejected_and_changes_nothing(student, suggested, settings, second):
    tables = ('tickets', 'feedback', 'signals', 'history', 'outbox')
    answer(student, suggested, 'failed')
    before = [query(settings, f'SELECT * FROM {t}') for t in tables]
    result = answer(student, suggested, second)
    assert result.status_code == 409 and 'already recorded' in result.json['error']
    assert [query(settings, f'SELECT * FROM {t}') for t in tables] == before


def test_answers_sent_at_the_same_time_are_saved_once(app, student, suggested, settings):
    import feedback
    from tickets import TicketError

    def send(_):
        with app.app_context():
            try:
                feedback.submit(suggested, SAM, {'outcome': 'failed'})
                return 200
            except TicketError as exc:
                return exc.status
    with ThreadPoolExecutor(4) as pool:
        assert sorted(pool.map(send, range(4))) == [200, 409, 409, 409]
    for table in ('feedback', 'history', 'outbox'):
        assert len(query(settings, f'SELECT * FROM {table}')) == 1
    assert len(query(settings, "SELECT * FROM signals WHERE event_type='solution_failed'")) == 1


def test_error_during_handover_saves_nothing(app, student, suggested, settings, monkeypatch):
    import feedback

    def broken(*_):
        raise RuntimeError
    monkeypatch.setattr(feedback, 'hand_over', broken)
    with app.app_context(), pytest.raises(RuntimeError):
        feedback.submit(suggested, SAM, {'outcome': 'failed'})
    assert query(settings, 'SELECT * FROM feedback') == []
    assert query(settings, 'SELECT status FROM tickets') == [{'status': 'solution_suggested'}]


def test_invalid_and_foreign_feedback(student, sign_in, suggested, settings):
    for body in ({}, {'outcome': 'maybe'}, {'outcome': ['failed']}, {'outcome': 'failed', 'comment': 5}):
        assert student.post(f'/api/tickets/{suggested}/feedback', json=body).status_code == 400
    assert answer(sign_in('robin@example.test', 'requester'), suggested, 'failed').status_code == 404
    assert query(settings, 'SELECT * FROM feedback') == []


@pytest.mark.parametrize('outcome, action, status', [
    ('helpful', 'closed', 'closed'), ('failed', 'kept_in_queue', 'open'), ('needs_human', 'kept_in_queue', 'open')])
def test_feedback_on_a_rule_based_article(client, student, agent, settings, outcome, action, status):
    client.post('/api/desk/tickets', json=dict(name='Sam', email=SAM, description=VPN))
    assert answer(student, 1, outcome).json['next_action'] == action
    ticket = agent.get('/api/desk/tickets/1').json
    assert ticket['status'] == status and bool(ticket['resolved_at']) == (status == 'closed')
    assert ticket['history'][-1]['type'] == 'article feedback'
    signal = query(settings, 'SELECT * FROM signals')[-1]
    assert (signal['source'], signal['article_id'], signal['history_id']) == ('desk', 1, ticket['history'][-1]['id'])
    assert query(settings, 'SELECT method FROM recommendations') == [{'method': 'rules'}]
    assert answer(student, 1, outcome).status_code == 409


def test_desk_ticket_without_article_or_with_technician_gets_no_article_feedback(client, student, settings):
    for text in ('My coffee machine is leaking water.', VPN):
        client.post('/api/desk/tickets', json=dict(name='Sam', email=SAM, description=text))
    with connect(settings.database) as db:
        db.execute("INSERT INTO technicians VALUES (1,'tech@example.test','Alex',1)")
        db.execute("UPDATE tickets SET technician_id=1,status='assigned' WHERE id=2")
    assert [answer(student, n, 'failed').status_code for n in (1, 2)] == [409, 409]


def test_late_model_answer_does_not_take_a_ticket_back_from_staff(app, student, settings):
    import feedback
    import tickets
    with app.app_context():
        tid, _ = tickets.create_ticket(VPN, SAM)
        feedback.submit(tid, SAM, {'outcome': 'needs_human'})
        decision = dict(status='solution_suggested', article_id=1, similarity=.9)
        assert tickets.apply_decision(tid, decision) is None
    assert query(settings, 'SELECT status,category_id FROM tickets') == [{'status': 'open', 'category_id': None}]


def test_older_signal_table_is_upgraded_without_loss(student, suggested, settings):
    with connect(settings.database) as db:
        old = db.execute("SELECT sql FROM sqlite_master WHERE name='signals'").fetchone()[0]
        rows = [tuple(r) for r in db.execute('SELECT * FROM signals')]
        db.execute('DROP TABLE feedback')
        db.execute('DROP TABLE recommendations')
        db.execute('DROP TABLE signals')
        db.execute(old.replace(",'human_requested'", ''))
        db.execute("CREATE UNIQUE INDEX submission_signal ON signals(ticket_id) WHERE event_type='ticket_submitted'")
        db.executemany('INSERT INTO signals VALUES (?,?,?,?,?,?,?,?,?,?,?)', rows)
    init_db(settings.database)
    init_db(settings.database)
    with connect(settings.database) as db:
        assert [tuple(r) for r in db.execute('SELECT * FROM signals')] == rows
        indexes = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='signals'")}
        assert {'submission_signal', 'incident_signals'} <= indexes
        assert not db.execute('PRAGMA foreign_key_check').fetchall()
    assert answer(student, suggested, 'needs_human').status_code == 200

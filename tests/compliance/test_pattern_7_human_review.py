"""Unit 10, Pattern 7: a person decides, and the decision with its reason is preserved (SR-04, SR-12).

These checks use only HTTP, the command `verify-audit` and the saved rows.
"""
import json
import sqlite3

import pytest

from smart.adapter import RetrievalResult

VPN = 'My university VPN disconnects every five minutes.'
REASON = 'The description fits another article better.'


def execute(settings, *statements):
    db = sqlite3.connect(settings.database)
    try:
        with db:
            for sql in statements:
                rows = db.execute(sql).fetchall()
        return rows
    finally:
        db.close()


def events(settings, kind):
    return [e for (p,) in execute(settings, 'SELECT payload FROM decision_audit ORDER BY sequence')
            if (e := json.loads(p))['event'] == kind]


def verify(app):
    return app.test_cli_runner().invoke(args=['verify-audit'])


@pytest.fixture
def agent(sign_in):
    return sign_in('desk@example.test', 'agent')


@pytest.fixture
def ask(student, retriever, monkeypatch):
    def send(article=1, score=0.3):
        monkeypatch.setattr(retriever, 'retrieve', lambda *_, **__: RetrievalResult(
            article, score, None, 'Closest article.', 'test-model', 1.0, None, 1))
        return student.post('/api/tickets', json={'description': VPN}).json
    return send


@pytest.fixture
def held(ask, agent):
    """A contested suggestion: model and rules name different articles."""
    ticket = ask(article=2, score=0.99)
    assert ticket['article'] is None
    review = agent.get('/api/reviews').json[0]
    assert review['reasons'] == ['contested']
    return dict(ticket=ticket['ticket_id'], url=f"/api/reviews/{review['id']}")


@pytest.mark.parametrize('decision,extra', [
    ('approve', {}), ('override', {'article_id': 1}), ('override', {}),
    ('request_information', {'question': 'Which VPN client do you use?'})])
def test_every_decision_is_linked_to_the_audit_log(app, agent, settings, held, decision, extra):
    assert agent.post(f"{held['url']}/{decision}", json=dict(extra, reason=REASON)).status_code == 200
    saved = agent.get(held['url']).json['decisions'][0]
    proposal, record = events(settings, 'decision')[0], events(settings, 'review')[0]
    assert saved['reason'] == REASON and saved['reviewer'] == 'desk@example.test'
    assert saved['audit_sequence'] == 2 and record['decision_id'] == saved['id']
    assert record['reviewer_outcome'] == decision and record['overridden'] is (decision == 'override')
    assert record['contested'] is True and record['routing_reasons'] == proposal['reasons'] == ['contested']
    assert record['ticket_ref'] == proposal['ticket_ref'] and len(record['reason_hash']) == 64
    # The log proves the reason without copying the text or the name of the reviewer.
    assert REASON not in str(record) and 'desk@example.test' not in str(record)
    assert verify(app).exit_code == 0


@pytest.mark.parametrize('reason', [None, '', 'too short'])
def test_no_decision_without_a_written_reason(agent, settings, held, reason):
    assert agent.post(held['url'] + '/override', json={'reason': reason}).status_code == 400
    assert events(settings, 'review') == [] and agent.get(held['url']).json['status'] == 'pending'


def test_all_steps_of_a_review_are_kept(app, agent, student, settings, held):
    agent.post(held['url'] + '/request_information', json=dict(reason=REASON, question='Which client do you use?'))
    student.post(f"/api/tickets/{held['ticket']}/information", json={'answer': 'Client 5'})
    agent.post(held['url'] + '/override', json=dict(reason='The answer shows another cause.', article_id=1))
    decisions = agent.get(held['url']).json['decisions']
    assert [(d['decision'], d['reason']) for d in decisions] == [
        ('request_information', REASON), ('override', 'The answer shows another cause.')]
    assert decisions[0]['answer'] == 'Client 5'
    first, second = events(settings, 'review')
    assert (first['decision_id'], second['decision_id']) == tuple(d['id'] for d in decisions)
    assert first['reason_hash'] != second['reason_hash'] and verify(app).exit_code == 0


CHANGES = [
    "UPDATE review_decisions SET reason='Another reason that nobody wrote'",
    "UPDATE review_decisions SET reviewer='other@example.test'",
    "UPDATE review_decisions SET decision='approve'",
    'UPDATE review_decisions SET article_id=3',
    "UPDATE reviews SET reasons='spot_check'",
    'DELETE FROM review_decisions',
]


@pytest.mark.parametrize('sql', CHANGES + [
    "INSERT OR REPLACE INTO review_decisions SELECT * FROM review_decisions"])
def test_database_refuses_to_change_a_decision(app, agent, settings, held, sql):
    agent.post(held['url'] + '/override', json=dict(reason=REASON, article_id=1))
    with pytest.raises(sqlite3.IntegrityError):
        execute(settings, sql)
    assert verify(app).exit_code == 0


@pytest.mark.parametrize('sql', CHANGES + [
    '''INSERT INTO review_decisions(review_id,reviewer,decision,reason,created_at)
       VALUES (1,'desk@example.test','override','Added later without a record','2026-01-01')'''])
def test_verification_finds_a_change_even_without_the_triggers(app, agent, settings, held, sql):
    agent.post(held['url'] + '/override', json=dict(reason=REASON, article_id=1))
    execute(settings, 'DROP TRIGGER decision_no_update', 'DROP TRIGGER decision_no_delete',
            'DROP TRIGGER keep_routing_reasons', sql)
    result = verify(app)
    assert result.exit_code != 0 and 'Review decision' in result.output


def test_decision_and_record_are_saved_together(agent, settings, held, monkeypatch):
    from smart import audit

    def fail(*args, **kwargs):
        raise audit.AuditError('Write failed')
    monkeypatch.setattr(audit, '_append', fail)
    assert agent.post(held['url'] + '/override', json=dict(reason=REASON, article_id=1)).status_code == 500
    assert execute(settings, 'SELECT count(*) FROM review_decisions') == [(0,)]
    assert agent.get(held['url']).json['status'] == 'pending'


@pytest.mark.parametrize('outcome', ['failed', 'needs_human'])
def test_requester_contests_a_shown_article(app, ask, student, settings, outcome):
    ticket = ask(score=0.99)
    assert ticket['article']['id'] == 1
    student.post(f"/api/tickets/{ticket['ticket_id']}/feedback", json={'outcome': outcome, 'comment': 'Still broken'})
    contest, = events(settings, 'contest')
    assert contest['requester_outcome'] == outcome and contest['contested'] is True
    assert contest['contested_article_id'] == 1 and contest['contested_method'] == 'model'
    assert contest['ticket_ref'] == events(settings, 'decision')[0]['ticket_ref']
    assert 'Still broken' not in str(contest) and verify(app).exit_code == 0


def test_requester_contests_the_decision_of_a_reviewer(app, agent, student, settings, held):
    agent.post(held['url'] + '/override', json=dict(reason=REASON, article_id=1))
    student.post(f"/api/tickets/{held['ticket']}/feedback", json={'outcome': 'failed'})
    contest, = events(settings, 'contest')
    assert contest['contested_method'] == 'human' and contest['review_status'] == 'overridden'
    # The earlier decision is still complete, and the ticket is with the staff.
    assert agent.get(held['url']).json['decisions'][0]['reason'] == REASON
    assert held['ticket'] in [t['id'] for t in agent.get('/api/desk/tickets').json]
    assert verify(app).exit_code == 0


def test_requester_leaves_an_open_review(app, agent, student, settings, held):
    student.post(f"/api/tickets/{held['ticket']}/feedback", json={'outcome': 'needs_human'})
    contest, = events(settings, 'contest')
    assert contest['review_status'] == 'pending' and contest['contested_article_id'] is None
    assert agent.get(held['url']).json['reasons'] == ['contested'] and verify(app).exit_code == 0


def test_a_helpful_answer_is_not_a_contest(ask, student, settings):
    ticket = ask(score=0.99)
    student.post(f"/api/tickets/{ticket['ticket_id']}/feedback", json={'outcome': 'helpful'})
    assert events(settings, 'contest') == []


def test_erasing_the_ticket_text_keeps_the_reason(app, agent, manager, settings, held):
    agent.post(held['url'] + '/override', json=dict(reason=REASON))
    action = agent.post('/api/actions', json=dict(ticket_id=held['ticket'], action='erase_ticket_text',
                                                  reason='The requester asked for this.')).json['id']
    assert manager.post(f'/api/actions/{action}/approve', json={'reason': 'Identity was checked.'}).status_code == 200
    assert VPN not in agent.get(held['url']).text
    assert agent.get(held['url']).json['decisions'][0]['reason'] == REASON
    assert verify(app).exit_code == 0


def test_decisions_from_before_the_link_are_accepted(app, agent, ask, settings, held):
    """Older databases have decisions without a record. Only later gaps are an error."""
    execute(settings, '''INSERT INTO review_decisions(review_id,reviewer,decision,reason,created_at)
        VALUES (1,'old@example.test','request_information','Decision from an older version','2026-01-01')''')
    assert verify(app).exit_code == 0
    assert agent.get(held['url']).json['decisions'][0]['audit_sequence'] is None
    agent.post(held['url'] + '/override', json=dict(reason=REASON, article_id=1))
    assert verify(app).exit_code == 0


def test_late_model_answer_does_not_replace_the_review(app, agent, student, settings, monkeypatch):
    """A person asked and got an answer while the model was still running."""
    from smart import policy
    from smart import review as service
    original = policy.decide

    def slow(*args):
        waiting = service.queue()[0]
        service.decide(waiting['id'], 'desk@example.test', 'request_information', dict(reason=REASON, question=REASON))
        service.answer(waiting['ticket_id'], 'sam@example.test', {'answer': 'Client 5'})
        return original(*args)
    monkeypatch.setattr(policy, 'decide', slow)
    assert student.post('/api/tickets', json={'description': VPN}).json['article'] is None
    review = agent.get('/api/reviews').json[0]
    assert review['reasons'] == ['no_decision'] and review['status'] == 'pending'
    assert events(settings, 'decision')[0]['route'] == 'superseded' and verify(app).exit_code == 0

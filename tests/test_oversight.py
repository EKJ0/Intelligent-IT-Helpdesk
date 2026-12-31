"""SR-03, SR-04, SR-15: uncertain and risky work cannot bypass a person."""
import sqlite3

import pytest

import approvals
from app import create_app
from config import ROOT, Settings
from db import connect, init_db
from smart import policy
from smart.adapter import RetrievalResult

VPN = 'My university VPN disconnects every five minutes.'  # Rule for article 1
UNKNOWN = 'The purple lamp above the staircase hums all day.'  # No rule
REASON = {'reason': 'Checked against the description.'}


def answer(article_id=1, score=0.95, error=None):
    if error:
        return RetrievalResult(None, None, None, 'AI unavailable (test).', 'test-model', 1.0, error, None)
    return RetrievalResult(article_id, score, None, 'Closest article.', 'test-model', 1.0, None, 1)


@pytest.fixture
def model(retriever, monkeypatch):
    """Set the next model answers."""
    def use(*args, **kwargs):
        monkeypatch.setattr(retriever, 'retrieve', lambda *_, **__: answer(*args, **kwargs))
    use()
    return use


@pytest.fixture
def agent(sign_in):
    return sign_in('desk@example.test', 'agent')


@pytest.fixture
def ask(student):
    def send(description=VPN):
        response = student.post('/api/tickets', json={'description': description})
        assert response.status_code == 201
        return response.json
    return send


def held(agent, ticket):
    """Check that nothing was shown and return the waiting review."""
    assert ticket['article'] is None and ticket['status'] == 'escalated'
    assert ticket['review'] == 'pending'
    return next(r for r in agent.get('/api/reviews').json if r['ticket_id'] == ticket['ticket_id'])


# Decision engine

def test_safe_and_certain_article_is_shown(ask, agent, model):
    ticket = ask()
    assert ticket['article']['id'] == 1 and ticket['review'] is None
    assert agent.get('/api/reviews').json == []


@pytest.mark.parametrize('description,article,score,reason', [
    (VPN, 2, 0.2, 'low_confidence'),  # The rules name article 1, so they do not confirm the model
    (UNKNOWN, 1, 0.2, 'low_confidence'),
    ('Someone stole my password and my mailbox was hacked.', 1, 0.99, 'unsafe'),
    ('Smoke is coming from the printer in room 12.', 1, 0.99, 'unsafe'),
    (UNKNOWN, 14, 0.99, 'unsafe'),  # Account access is not on the low-risk list
    (VPN, 2, 0.99, 'contested'),    # Model and rules disagree
])
def test_uncertain_and_risky_cases_wait(ask, agent, student, model, settings, description, article, score, reason):
    model(article, score)
    ticket = ask(description)
    assert reason in held(agent, ticket)['reasons']
    with connect(settings.database) as db:
        assert db.execute('SELECT count(*) FROM recommendations').fetchone()[0] == 0
    # The requester is told that a person checks, but gets no article through any route.
    own = student.get(f"/api/tickets/{ticket['ticket_id']}").json
    assert own['article'] is None and own['review'] == 'pending'
    assert 'reasons' not in own and 'unsafe' not in str(ticket)
    feedback = student.post(f"/api/tickets/{ticket['ticket_id']}/feedback", json={'outcome': 'helpful'})
    assert feedback.status_code == 409


def test_score_at_the_limit_is_certain(ask, agent, model):
    limit = Settings.similarity_threshold
    model(1, limit)
    assert ask(UNKNOWN)['article']['id'] == 1
    model(1, limit - 0.001)
    held(agent, ask(UNKNOWN))


def test_unsure_model_uses_the_rules_if_both_name_the_same_article(ask, agent, student, model):
    """Without the model the rules would show this article, so an unsure model may not block it."""
    model(1, 0.2)
    ticket = ask()
    assert ticket['article']['id'] == 1 and ticket['similarity'] is None and 'rules' in ticket['notice']
    # The other safeguards stay.
    assert held(agent, ask('My mailbox was hacked, the VPN disconnects.'))['reasons'] == ['unsafe', 'low_confidence']
    student.post(f"/api/tickets/{ticket['ticket_id']}/feedback", json={'outcome': 'failed'})
    assert 'contested' in held(agent, ask())['reasons']


def test_earlier_failure_makes_the_next_suggestion_contested(ask, agent, student, model):
    first = ask()
    student.post(f"/api/tickets/{first['ticket_id']}/feedback", json={'outcome': 'failed'})
    assert 'contested' in held(agent, ask())['reasons']


def test_spot_check_holds_a_certain_article(ask, agent, app, model, monkeypatch):
    app.config['SPOT_CHECK_RATE'] = 0.1
    monkeypatch.setattr(policy.random, 'random', lambda: 0.1)
    assert ask()['article']['id'] == 1
    monkeypatch.setattr(policy.random, 'random', lambda: 0.099)
    assert held(agent, ask())['reasons'] == ['spot_check']


@pytest.mark.parametrize('error', ['timeout', 'unavailable', 'invalid_output'])
def test_model_failure_uses_the_rules_or_a_person(ask, agent, model, error):
    model(error=error)
    ticket = ask()
    assert ticket['article']['id'] == 1 and ticket['similarity'] is None
    unknown = ask(UNKNOWN)
    assert 'AI unavailable' in unknown['notice']
    assert held(agent, unknown)['reasons'] == ['no_recommendation']
    held(agent, ask('Someone stole my password and my mailbox was hacked.'))


@pytest.mark.parametrize('score', [float('nan'), 1.5, None, '0.99'])
def test_broken_score_never_counts_as_certain(ask, agent, model, score):
    model(1, score)
    held(agent, ask(UNKNOWN))


def test_crash_leaves_the_ticket_in_the_queue(app, agent, student, monkeypatch):
    def crash(*args):
        raise RuntimeError('test')
    monkeypatch.setattr(policy, 'decide', crash)
    assert student.post('/api/tickets', json={'description': VPN}).status_code == 500
    assert agent.get('/api/reviews').json[0]['reasons'] == ['no_decision']


def test_article_withdrawn_during_the_decision(ask, agent, settings, monkeypatch, model):
    original = policy.decide

    def withdraw(*args):
        decision = original(*args)
        with connect(settings.database) as db:
            db.execute('UPDATE articles SET approved=0 WHERE id=1')
        return decision
    monkeypatch.setattr(policy, 'decide', withdraw)
    held(agent, ask())


# Review

def test_reviewer_sees_everything_and_approves(ask, agent, student, model, settings):
    model(2, 0.3)
    ticket = ask()
    url = f"/api/reviews/{held(agent, ticket)['id']}"
    detail = agent.get(url).json
    assert detail['article']['id'] == 1 and detail['article']['content']
    assert detail['similarity'] == 0.3 and detail['confidence'] is None
    assert 'similarity 0.30' in detail['explanation'] and detail['reasons'] == ['low_confidence']
    assert detail['description'] == VPN and 'demo_owner' not in detail

    assert agent.post(url + '/approve', json=REASON).json['status'] == 'approved'
    own = student.get(f"/api/tickets/{ticket['ticket_id']}").json
    assert own['article']['id'] == 1
    assert agent.post(url + '/approve', json=REASON).status_code == 409
    assert agent.post(url + '/override', json=REASON).status_code == 409
    with connect(settings.database) as db:
        saved = db.execute('SELECT * FROM review_decisions').fetchall()
        assert len(saved) == 1 and saved[0]['reviewer'] == 'desk@example.test'
        assert saved[0]['reason'] == REASON['reason']
    feedback = student.post(f"/api/tickets/{ticket['ticket_id']}/feedback", json={'outcome': 'helpful'})
    assert feedback.status_code == 200


@pytest.mark.parametrize('decision', ['approve', 'override', 'request_information'])
@pytest.mark.parametrize('reason', [None, '', '   ok     ', 5])
def test_every_decision_needs_a_written_reason(ask, agent, model, decision, reason):
    model(2, 0.3)
    rid = held(agent, ask())['id']
    data = {'reason': reason, 'question': 'Which building are you in?'}
    assert agent.post(f'/api/reviews/{rid}/{decision}', json=data).status_code == 400
    assert agent.get(f'/api/reviews/{rid}').json['status'] == 'pending'


def test_override_with_another_article(ask, agent, student, model, settings):
    model(2, 0.3)
    ticket = ask()
    url = f"/api/reviews/{held(agent, ticket)['id']}/override"
    assert agent.post(url, json=dict(REASON, article_id=1)).status_code == 400  # That is an approval
    assert agent.post(url, json=dict(REASON, article_id=18)).status_code == 400  # Not approved
    assert agent.post(url, json=dict(REASON, article_id=2)).json['status'] == 'overridden'
    assert student.get(f"/api/tickets/{ticket['ticket_id']}").json['article']['id'] == 2
    with connect(settings.database) as db:
        assert db.execute('SELECT method FROM recommendations').fetchone()[0] == 'human'


def test_override_without_article_goes_to_the_helpdesk(ask, agent, student, model):
    model(2, 0.3)
    ticket = ask()
    rid = held(agent, ticket)['id']
    assert agent.post(f'/api/reviews/{rid}/override', json=REASON).json['status'] == 'overridden'
    desk = agent.get('/api/desk/tickets').json
    assert [t['status'] for t in desk if t['id'] == ticket['ticket_id']] == ['open']
    # The internal reason is not shown to the requester.
    assert REASON['reason'] not in student.get(f"/api/desk/tickets/{ticket['ticket_id']}").text


def test_request_information_and_answer(ask, agent, student, sign_in, model):
    model(2, 0.3)
    ticket = ask()
    rid = held(agent, ticket)['id']
    url = f"/api/tickets/{ticket['ticket_id']}"
    assert student.post(url + '/information', json={'answer': 'Too early'}).status_code == 409
    question = dict(REASON, question='Which VPN client do you use?')
    assert agent.post(f'/api/reviews/{rid}/request_information', json=REASON).status_code == 400
    assert agent.post(f'/api/reviews/{rid}/request_information', json=question).status_code == 200
    assert agent.post(f'/api/reviews/{rid}/approve', json=REASON).status_code == 409
    own = student.get(url).json
    assert own['question'] == question['question'] and own['article'] is None

    other = sign_in('other@example.test', 'requester')
    assert other.get(url).status_code == 404
    assert other.post(url + '/information', json={'answer': 'Not mine'}).status_code == 404
    assert student.post(url + '/information', json={'answer': ' '}).status_code == 400
    assert student.post(url + '/information', json={'answer': 'Client 5\npassword: demo123'}).status_code == 200
    detail = agent.get(f'/api/reviews/{rid}').json
    assert detail['status'] == 'pending'  # The answer does not release the article
    assert detail['decisions'][0]['answer'].startswith('Client 5') and 'demo123' not in str(detail)


def test_changed_article_cannot_be_approved(ask, agent, model, settings):
    model(2, 0.3)
    rid = held(agent, ask())['id']
    with connect(settings.database) as db:
        db.execute('UPDATE articles SET version=2 WHERE id=1')
    assert agent.get(f'/api/reviews/{rid}').json['article_changed'] is True
    assert agent.post(f'/api/reviews/{rid}/approve', json=REASON).status_code == 409


def test_requester_can_choose_a_person_during_review(ask, agent, student, model):
    model(2, 0.3)
    ticket = ask()
    rid = held(agent, ticket)['id']
    url = f"/api/tickets/{ticket['ticket_id']}/feedback"
    assert student.post(url, json={'outcome': 'needs_human'}).status_code == 200
    assert agent.get('/api/reviews').json == []
    assert agent.get('/api/reviews?status=closed').json[0]['status'] == 'withdrawn'
    assert agent.post(f'/api/reviews/{rid}/approve', json=REASON).status_code == 409


@pytest.mark.parametrize('role', ['requester', 'technician', 'manager'])
def test_only_the_helpdesk_reviews(ask, agent, sign_in, model, role):
    model(2, 0.3)
    rid = held(agent, ask())['id']
    other = sign_in('wrong@example.test', role)
    assert other.get('/api/reviews').status_code == 403
    assert other.get(f'/api/reviews/{rid}').status_code == 403
    for decision in ('approve', 'override', 'request_information'):
        assert other.post(f'/api/reviews/{rid}/{decision}', json=REASON).status_code == 403
    assert agent.get(f'/api/reviews/{rid}').json['status'] == 'pending'


def test_queue_survives_a_restart(ask, agent, model, settings, retriever):
    model(2, 0.3)
    rid = held(agent, ask())['id']
    with create_app(settings, retriever).app_context():
        from smart import review
        assert [r['id'] for r in review.queue()] == [rid]


def test_database_refuses_to_skip_the_review(ask, agent, model, settings):
    model(2, 0.3)
    held(agent, ask())
    for sql in ("UPDATE tickets SET status='solution_suggested'", "UPDATE reviews SET status='approved'",
                "UPDATE reviews SET status='overridden'", 'DELETE FROM reviews'):
        with pytest.raises(sqlite3.IntegrityError):
            with connect(settings.database) as db:
                db.execute(sql)


# High-stakes actions

@pytest.fixture
def locked(student, settings):
    """A desk ticket of a requester whose account is locked."""
    response = student.post('/api/desk/tickets', json={
        'email': 'sam@example.test', 'name': 'Sam', 'subject': 'Locked out',
        'description': 'Private text about my locked account.'})
    assert response.status_code == 201
    with connect(settings.database) as db:
        db.execute("UPDATE accounts SET failed_logins=5,locked_until='2999-01-01' WHERE role='requester'")
        return db.execute('SELECT max(id) FROM tickets').fetchone()[0]


def state(settings):
    with connect(settings.database) as db:
        return (db.execute("SELECT locked_until FROM accounts WHERE email='sam@example.test'").fetchone()[0],
                db.execute('SELECT description FROM tickets').fetchone()[0],
                [r[0] for r in db.execute('SELECT status FROM action_requests ORDER BY id')])


def test_action_waits_for_a_second_person(locked, agent, manager, settings):
    data = dict(REASON, ticket_id=locked, action='unlock_account')
    created = agent.post('/api/actions', json=dict(data, status='executed', decided_by='x'))
    assert created.status_code == 201 and created.json['status'] == 'pending'
    assert state(settings)[0] and state(settings)[2] == ['pending']  # Still locked
    url = f"/api/actions/{created.json['id']}"
    assert agent.post('/api/actions', json=data).status_code == 409
    assert agent.post(url + '/approve', json=REASON).status_code == 403
    assert manager.post(url + '/approve', json={'reason': 'ok'}).status_code == 400
    assert state(settings)[0]
    assert manager.get('/api/actions').json[0]['account'] == 'sam@example.test'
    assert manager.post(url + '/approve', json=REASON).json['status'] == 'executed'
    assert state(settings)[0] is None
    assert manager.post(url + '/reject', json=REASON).status_code == 409


def test_rejected_action_never_runs(locked, agent, manager, settings):
    rid = agent.post('/api/actions', json=dict(REASON, ticket_id=locked, action='erase_ticket_text')).json['id']
    assert manager.post(f'/api/actions/{rid}/reject', json=REASON).json['status'] == 'rejected'
    assert manager.post(f'/api/actions/{rid}/approve', json=REASON).status_code == 409
    assert state(settings)[1].startswith('Private text')


def test_erase_removes_the_text_everywhere(locked, agent, manager, settings):
    rid = agent.post('/api/actions', json=dict(REASON, ticket_id=locked, action='erase_ticket_text')).json['id']
    assert b'Private text' in settings.database.read_bytes()
    assert manager.post(f'/api/actions/{rid}/approve', json=REASON).status_code == 200
    assert b'Private text' not in settings.database.read_bytes()
    assert state(settings)[1] == approvals.ERASED


def test_nobody_approves_an_own_request(app, locked, agent, settings, sign_in):
    rid = agent.post('/api/actions', json=dict(REASON, ticket_id=locked, action='unlock_account')).json['id']
    promoted = sign_in('desk@example.test', 'manager')  # Same person with a new role
    assert promoted.post(f'/api/actions/{rid}/approve', json=REASON).status_code == 403
    assert state(settings)[0]


def test_failed_execution_stays_pending(app, locked, agent, manager, settings, monkeypatch):
    rid = agent.post('/api/actions', json=dict(REASON, ticket_id=locked, action='unlock_account')).json['id']

    def fail(db, ticket):
        db.execute('UPDATE accounts SET locked_until=NULL')
        raise RuntimeError('test')
    monkeypatch.setitem(approvals.ACTIONS, 'unlock_account', ('Unlock', fail))
    assert manager.post(f'/api/actions/{rid}/approve', json=REASON).status_code == 500
    assert state(settings)[0] and state(settings)[2] == ['pending']


@pytest.mark.parametrize('change', [
    {'action': 'delete_database'}, {'action': None}, {'action': []}, {'reason': ''}, {'ticket_id': 'x'}])
def test_invalid_action_requests(locked, agent, settings, change):
    data = dict(REASON, ticket_id=locked, action='unlock_account')
    assert agent.post('/api/actions', json=dict(data, **change)).status_code == 400
    assert state(settings)[2] == []


def test_who_may_request_actions(locked, student, manager, sign_in, settings):
    data = dict(REASON, ticket_id=locked, action='unlock_account')
    assert student.post('/api/actions', json=data).status_code == 403
    assert manager.post('/api/actions', json=data).status_code == 403
    # This technician is not assigned to the ticket.
    assert sign_in('tech@example.test', 'technician').post('/api/actions', json=data).status_code in (403, 404)
    assert state(settings)[2] == []


def test_database_refuses_unapproved_execution(locked, agent, settings):
    agent.post('/api/actions', json=dict(REASON, ticket_id=locked, action='unlock_account'))
    for sql in ("UPDATE action_requests SET status='executed'",
                """UPDATE action_requests SET status='executed',decided_by=requested_by,
                   decision_reason='I allow it myself',decided_at='2026-01-01'""",
                """INSERT INTO action_requests(ticket_id,action,status,requested_by,reason,requested_at,
                   decided_by,decision_reason,decided_at) VALUES (1,'erase_ticket_text','executed','a',
                   'long enough reason','x','b','long enough reason','x')"""):
        with pytest.raises(sqlite3.IntegrityError):
            with connect(settings.database) as db:
                db.execute(sql)


def test_smart_layer_never_uses_approvals():
    for path in (ROOT / 'smart').glob('*.py'):
        assert 'approvals' not in path.read_text(encoding='utf-8'), path


# Settings, dashboard and older databases

@pytest.mark.parametrize('name,value', [
    ('HELPWISE_SPOT_CHECK_RATE', '1.1'), ('HELPWISE_SPOT_CHECK_RATE', '-0.1'), ('HELPWISE_SPOT_CHECK_RATE', 'nan'),
    ('HELPWISE_SIMILARITY_THRESHOLD', '0'), ('HELPWISE_SIMILARITY_THRESHOLD', '-1'),
    ('HELPWISE_SIMILARITY_THRESHOLD', 'nan')])
def test_settings_cannot_switch_the_review_off_by_mistake(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(ValueError):
        Settings.from_env()


def test_dashboard_counts_open_work(ask, locked, agent, manager, model):
    model(2, 0.3)
    ask()
    agent.post('/api/actions', json=dict(REASON, ticket_id=locked, action='unlock_account'))
    assert manager.get('/api/dashboard').json['oversight'] == {'open_reviews': 1, 'pending_actions': 1}


def test_older_database_is_upgraded(ask, student, model, settings):
    shown = ask()
    student.post(f"/api/tickets/{shown['ticket_id']}/feedback", json={'outcome': 'helpful'})
    waiting = ask(UNKNOWN)
    # Rebuild the state before this feature.
    raw = sqlite3.connect(settings.database)
    raw.executescript("""PRAGMA foreign_keys=OFF; PRAGMA legacy_alter_table=ON;
        DROP TABLE review_decisions; DROP TRIGGER keep_review; DROP TRIGGER no_article_before_review;
        DROP TABLE reviews; DROP TABLE action_requests;
        ALTER TABLE recommendations RENAME TO new_one;
        CREATE TABLE recommendations (
            id INTEGER PRIMARY KEY, ticket_id INTEGER NOT NULL UNIQUE REFERENCES tickets(id),
            article_id INTEGER NOT NULL, article_version INTEGER NOT NULL,
            method TEXT NOT NULL CHECK(method IN ('model','rules')), similarity REAL, created_at TEXT NOT NULL);
        INSERT INTO recommendations SELECT * FROM new_one; DROP TABLE new_one;""")
    raw.execute("UPDATE tickets SET status='escalated' WHERE id=?", (waiting['ticket_id'],))
    raw.commit()
    raw.close()
    for _ in range(2):
        init_db(settings.database)
        with connect(settings.database) as db:
            assert db.execute('SELECT count(*) FROM recommendations').fetchone()[0] >= 1
            assert db.execute('PRAGMA foreign_key_check').fetchall() == []
            links = db.execute("SELECT sql FROM sqlite_master WHERE name='feedback'").fetchone()[0]
            assert 'REFERENCES recommendations(id)' in links
            assert [tuple(r) for r in db.execute('SELECT ticket_id,reasons FROM reviews')] == [
                (waiting['ticket_id'], 'no_decision')]

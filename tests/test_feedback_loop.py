"""SISE item 8: feedback on one decision is an input for the next one."""
import re
import subprocess
import sys

import pytest

import approvals
import stakes
import tickets
from config import ROOT
from db import connect
from scripts import feedback_cycles
from scripts.feedback_cycles import AGAIN, ISSUE
from smart import policy

SAM = 'sam@example.test'
REASON = {'reason': 'Checked against the description.'}


@pytest.fixture
def agent(sign_in):
    return sign_in('desk@example.test', 'agent')


@pytest.fixture
def ask(student):
    def send(description=ISSUE, previous=None, browser=None, expect=201):
        data = {'description': description}
        if previous is not None:
            data['previous_ticket'] = previous
        response = (browser or student).post('/api/tickets', json=data)
        assert response.status_code == expect
        return response.json
    return send


@pytest.fixture
def answer(student):
    def send(ticket, outcome):
        response = student.post(f"/api/tickets/{ticket['ticket_id']}/feedback", json={'outcome': outcome})
        assert response.status_code == 200
    return send


def review_of(agent, ticket):
    row = next(r for r in agent.get('/api/reviews').json if r['ticket_id'] == ticket['ticket_id'])
    return agent.get(f"/api/reviews/{row['id']}").json


# The next decision depends on earlier feedback

@pytest.mark.parametrize('outcome', [None, 'helpful', 'failed', 'needs_human'])
def test_same_text_gets_a_decision_that_depends_only_on_feedback(ask, answer, agent, outcome):
    first = ask()
    assert first['article']['id'] == 1
    if outcome:
        answer(first, outcome)
    second = ask()
    if outcome in (None, 'helpful'):
        assert second['article']['id'] == 1 and second['review'] is None
        return
    assert second['article'] is None and second['review'] == 'pending'
    review = review_of(agent, second)
    if outcome == 'failed':
        assert review['article_id'] != 1 and review['failed_articles'] == [1]
        assert 'contested' in review['reasons'] and 'Excluded articles: 1.' in review['explanation']
    else:
        assert review['article_id'] == 1 and review['reasons'] == ['human_requested']


def test_reworded_follow_up_belongs_to_the_same_incident(ask, answer, agent):
    first = ask()
    answer(first, 'failed')
    assert ask(AGAIN)['article']['id'] == 1  # Other text without a link, so nothing is excluded
    second = ask(AGAIN, first['ticket_id'])
    assert review_of(agent, second)['failed_articles'] == [1]
    # The link is also kept over several tickets.
    third = ask('Now the connection is gone completely, please help.', second['ticket_id'])
    assert review_of(agent, third)['failed_articles'] == [1]


def test_reviewer_cannot_release_a_failed_article(ask, answer, agent, student):
    first = ask()
    answer(first, 'failed')
    second = ask()
    review = review_of(agent, second)
    assert 1 not in [c['id'] for c in review['choices']]
    url = f"/api/reviews/{review['id']}"
    assert agent.post(url + '/override', json=dict(REASON, article_id=1)).status_code == 409
    assert agent.get(url).json['status'] == 'pending' and agent.get(url).json['decisions'] == []
    assert student.get(f"/api/tickets/{second['ticket_id']}").json['article'] is None


def test_article_that_fails_while_another_review_waits(ask, answer, agent, app, monkeypatch):
    shown = ask()
    app.config['SPOT_CHECK_RATE'] = 1
    waiting = ask()
    review = review_of(agent, waiting)
    assert review['article_id'] == 1 and review['reasons'] == ['spot_check']
    answer(shown, 'failed')
    assert agent.post(f"/api/reviews/{review['id']}/approve", json=REASON).status_code == 409


def test_solved_incident_lifts_the_exclusion_but_failures_still_count(ask, answer, agent):
    answer(ask(), 'failed')
    second = ask()
    review = review_of(agent, second)
    other = 2 if review['article_id'] != 2 else 8
    response = agent.post(f"/api/reviews/{review['id']}/override", json=dict(REASON, article_id=other))
    assert response.status_code == 200
    answer(second, 'helpful')
    third = review_of(agent, ask())
    assert third['article_id'] == 1 and third['failed_articles'] == []
    assert third['reasons'] == ['contested']


def test_feedback_of_another_person_or_problem_has_no_effect(ask, answer, sign_in, settings):
    first = ask()
    answer(first, 'failed')
    robin = sign_in('robin@example.test', 'requester')
    assert ask(browser=robin)['article']['id'] == 1
    with connect(settings.database) as db:
        before = db.execute('SELECT count(*) FROM tickets').fetchone()[0]
    ask(previous=first['ticket_id'], browser=robin, expect=404)
    for wrong in (999, 0, '1', True, [1], 2**70):
        ask(previous=wrong, expect=404)
    with connect(settings.database) as db:
        assert db.execute('SELECT count(*) FROM tickets').fetchone()[0] == before


def test_rules_also_leave_the_failed_article_out(ask, answer, agent, retriever):
    def offline():
        raise OSError
    retriever.load_model = offline
    first = ask()
    assert first['article']['id'] == 1 and first['similarity'] is None
    answer(first, 'failed')
    assert review_of(agent, ask())['article'] is None


def test_support_form_uses_feedback_only_for_the_signed_in_owner(student, client, ask, answer):
    form = dict(name='Sam', email=SAM, description=ISSUE)
    assert student.post('/api/desk/tickets', json=form).json['article']['id'] == 1
    answer(ask(), 'failed')
    assert student.post('/api/desk/tickets', json=form).json['article'] is None
    # A visitor who types this address learns nothing about the earlier feedback.
    assert client.post('/api/desk/tickets', json=form).json['article']['id'] == 1


def test_all_articles_failed(app, retriever):
    with app.app_context():
        assert retriever.retrieve(ISSUE, exclude=[1]).article_id != 1
        result = retriever.retrieve(ISSUE, exclude=range(1, 100))
        assert result.error_status == 'no_match' and result.article_id is None
        assert retriever.retrieve(ISSUE).article_id == 1


# Every decision and answer changes the stored ticket

def test_decision_and_answer_are_stored(ask, answer, settings):
    def ticket():
        with connect(settings.database) as db:
            return dict(db.execute('SELECT * FROM tickets ORDER BY id DESC LIMIT 1').fetchone())
    first = ask()
    assert (ticket()['status'], ticket()['article_id']) == ('solution_suggested', 1)
    answer(first, 'helpful')
    assert ticket()['status'] == 'resolved' and ticket()['resolved_at']
    assert ticket()['solution_steps'] == 'Article 1: VPN disconnects repeatedly'
    second = ask()
    answer(second, 'failed')
    assert ticket()['status'] == 'open' and ticket()['requester_email'] == SAM
    ask()
    assert ticket()['status'] == 'escalated'
    with connect(settings.database) as db:
        assert db.execute("SELECT count(*) FROM reviews WHERE reasons<>'no_decision'").fetchone()[0] == 1


# Connected cycles

def test_connected_cycles(app):
    cycles = feedback_cycles.run(app)
    feedback_cycles.verify(cycles)
    assert [c['feedback'] for c in cycles] == [
        'solution_helpful', 'solution_failed', 'solution_failed', 'solution_helpful', 'human_requested']
    assert [c['final_status'] for c in cycles] == ['resolved', 'open', 'open', 'closed', 'open']


def test_verify_notices_a_loop_that_ignores_feedback(app, monkeypatch):
    original = policy.decide
    monkeypatch.setattr(policy, 'decide', lambda retriever, text, limit, incident, rate:
                        original(retriever, text, limit, None, rate))
    with pytest.raises(RuntimeError):
        feedback_cycles.verify(feedback_cycles.run(app))


def test_script_gives_the_same_output_twice():
    runs = [subprocess.run([sys.executable, '-m', 'scripts.feedback_cycles'], cwd=ROOT,
                           capture_output=True, text=True, timeout=120) for _ in range(2)]
    assert runs[0].returncode == 0, runs[0].stderr
    assert runs[0].stdout == runs[1].stdout and 'Cycle 5' in runs[0].stdout


# Stakes and reversibility

def test_only_low_stakes_and_reversible_actions_run_automatically():
    for action, (stake, reversal, who, _) in stakes.GRID.items():
        assert stake in ('low', 'high') and reversal in ('easy', 'hard')
        assert stakes.automatic(action) == (who == 'system') == ((stake, reversal) == ('low', 'easy'))
    assert not stakes.automatic('unknown')
    # Both high-stakes and hard to reverse: only with a second person.
    worst = {a for a, row in stakes.GRID.items() if row[:2] == ('high', 'hard')}
    assert worst == set(approvals.ACTIONS)


def test_readme_shows_the_same_grid():
    text = (ROOT / 'README.md').read_text(encoding='utf-8')
    rows = {stake: re.search(rf'^\| \*\*{stake} stakes\*\* \|(.+)\|(.+)\|$', text, re.M | re.I)
            for stake in ('low', 'high')}
    for stake, reversal, _, label in stakes.GRID.values():
        cell = {'easy': 1, 'hard': 2}[reversal]
        assert label in rows[stake].group(cell) and label not in rows[stake].group(3 - cell)


def test_decision_engine_mistake_cannot_show_a_sensitive_article(app, settings):
    with app.app_context():
        tid, _ = tickets.create_ticket('My account does not open any more today.', SAM)
        decision = dict(status='solution_suggested', article_id=14, article_version=1, method='model', similarity=.99)
        assert tickets.apply_decision(tid, decision) is None
    with connect(settings.database) as db:
        assert db.execute('SELECT status FROM tickets').fetchone()[0] == 'escalated'
        assert db.execute('SELECT status FROM reviews').fetchone()[0] == 'pending'


@pytest.mark.parametrize('role', ['requester', 'agent', 'technician'])
def test_only_an_administrator_switches_the_ai_on(sign_in, manager, role):
    manager.post('/api/demo/evaluate')
    assert sign_in('other@example.test', role).post('/api/monitoring/recover', json=REASON).status_code == 403
    assert manager.get('/health').json['ai_recommendations_enabled'] is False

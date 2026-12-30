"""The three selected Unit 10 patterns work together on one case: 4 (export), 6 (audit log), 7 (review)."""
import json

from db import connect
from smart.adapter import RetrievalResult

REASON = 'The other article fits the description better.'


def test_patterns_4_6_and_7_are_operational(app, student, sign_in, settings, retriever, monkeypatch):
    agent = sign_in('desk@example.test', 'agent')
    monkeypatch.setattr(retriever, 'retrieve', lambda *_, **__: RetrievalResult(
        1, 0.3, None, 'Closest article.', 'test-model', 1.0, None, 1))
    ticket = student.post('/api/tickets', json={'description': 'My university VPN disconnects often.'}).json
    # Pattern 7: nothing is shown until a person decides with a written reason.
    assert ticket['article'] is None
    url = f"/api/reviews/{agent.get('/api/reviews').json[0]['id']}"
    assert agent.post(url + '/override', json={'article_id': 2}).status_code == 400
    assert agent.post(url + '/override', json={'article_id': 2, 'reason': REASON}).status_code == 200
    student.post(f"/api/tickets/{ticket['ticket_id']}/feedback", json={'outcome': 'failed'})
    # Pattern 4: the person gets the own data and the result of the review.
    export = student.get('/api/export')
    decision = export.json['ai_decisions'][0]
    assert decision['shown_article']['article_id'] == 2 and decision['human_review']['status'] == 'overridden'
    assert export.json['feedback'][0]['outcome'] == 'failed'
    # Pattern 6: every step is in the log, in order, and the log is intact.
    with connect(settings.database) as db:
        log = [json.loads(r[0]) for r in db.execute('SELECT payload FROM decision_audit ORDER BY sequence')]
    assert [e['event'] for e in log] == ['decision', 'review', 'contest', 'data_export']
    assert len({e['subject_ref'] for e in log}) == 1
    result = app.test_cli_runner().invoke(args=['verify-audit'])
    assert result.exit_code == 0 and result.output.startswith('4:')

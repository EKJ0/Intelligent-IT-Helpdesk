"""Retrieval, safe degradation, demo monitoring and recovery."""
import pytest

from config import Settings
from db import connect
from smart.monitoring import metric_alarms
from smart.retrieval import Retriever


def test_metric_alarms():
    good = dict(accuracy=.9, wrong_high_confidence=.05, escalation=.2, feedback_coverage=.9)
    assert metric_alarms(good) == []
    bad = dict(accuracy=.6, wrong_high_confidence=.2, escalation=.5, feedback_coverage=.5)
    assert len(metric_alarms(bad)) == 4


def test_demo_switches_ai_off_and_recovery_switches_it_on(student, manager, known_issue):
    assert manager.post('/api/demo/evaluate').json['evaluation_periods'] == 6
    assert manager.get('/health').json['ai_recommendations_enabled'] is False
    data = manager.get('/api/dashboard').json
    assert [e['alarm'] for e in data['evaluations']] == [0, 0, 0, 1, 1, 0]
    assert len(data['alerts']) == 2

    ticket = student.post('/api/tickets', json={'description': known_issue}).json
    assert ticket['status'] == 'escalated'
    assert ticket['similarity'] is None
    assert ticket['notice'] == 'AI degraded; human routing active'

    manager.post('/api/demo/recover')
    assert all(a['acknowledged'] for a in manager.get('/api/dashboard').json['alerts'])
    ticket = student.post('/api/tickets', json={'description': known_issue}).json
    assert ticket['status'] == 'solution_suggested'


def test_only_approved_articles_are_retrieved(app, retriever, known_issue):
    with app.app_context():
        assert retriever.retrieve(known_issue).article_id == 1
        with connect() as conn:
            conn.execute('UPDATE articles SET approved=0 WHERE id=1')
        retriever.rebuild_index()
        assert retriever.retrieve(known_issue).article_id != 1
        with connect() as conn:
            conn.execute('UPDATE articles SET approved=0')
        retriever.rebuild_index()
        assert retriever.retrieve(known_issue).error_status == 'no_match'


@pytest.mark.model
def test_real_model_finds_the_vpn_article(app):
    with app.app_context():
        result = Retriever(Settings.model_name, timeout_seconds=300).retrieve(
            'My university VPN disconnects every five minutes.')
    assert result.article_id == 1
    assert result.raw_similarity >= 0.70

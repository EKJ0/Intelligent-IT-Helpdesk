from app import app, metric_alarms


def test_metric_alarms():
    good = dict(accuracy=.9, wrong_high_confidence=.05, escalation=.2, feedback_coverage=.9)
    assert metric_alarms(good) == []
    bad = dict(accuracy=.6, wrong_high_confidence=.2, escalation=.5, feedback_coverage=.5)
    assert len(metric_alarms(bad)) == 4


def test_missing_description_returns_400():
    with app.test_client() as client:
        assert client.post('/api/tickets', json={'description': 'VPN'}).status_code == 400


def test_dashboard_is_accessible():
    with app.test_client() as client:
        result = client.get('/api/dashboard')
        assert result.status_code == 200
        assert 'degraded' in result.json

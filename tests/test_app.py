"""Routes and ticket handling of the existing prototype."""
import pytest

UNKNOWN_ISSUE = 'My coffee machine is leaking water.'


def submit(client, description):
    return client.post('/api/tickets', json={'description': description})


def test_home_page_is_served(client):
    result = client.get('/')
    assert result.status_code == 200
    assert b'Submit a request to the helpdesk' in result.data


@pytest.mark.parametrize('body', [{'description': 'VPN'}, {'description': ' ' * 20}, {}])
def test_missing_description_returns_400(student, manager, body):
    assert student.post('/api/tickets', json=body).status_code == 400
    assert manager.get('/api/dashboard').json['ticket_counts'] == {}


def test_matching_ticket_gets_the_article(student, known_issue):
    result = submit(student, known_issue)
    assert result.status_code == 201
    assert result.json['status'] == 'solution_suggested'
    assert result.json['article']['id'] == 1
    assert result.json['notice'] is None


def test_unknown_issue_is_escalated_without_article(student):
    result = submit(student, UNKNOWN_ISSUE).json
    assert result['status'] == 'escalated'
    assert result['article'] is None
    assert result['similarity'] < 0.70


def test_model_failure_still_saves_the_ticket(student, manager, retriever, known_issue):
    def broken():
        raise OSError('no model')
    retriever.load_model = broken
    result = submit(student, known_issue)
    assert result.status_code == 201
    assert result.json['status'] == 'escalated'
    assert 'AI unavailable (OSError)' in result.json['notice']
    assert manager.get('/api/dashboard').json['ticket_counts'] == {'escalated': 1}


@pytest.mark.parametrize('outcome, status', [('helpful', 'resolved'), ('failed', 'open'),
                                             ('needs_human', 'open')])
def test_feedback_changes_the_status_once(student, known_issue, outcome, status):
    ticket_id = submit(student, known_issue).json['ticket_id']
    url = f'/api/tickets/{ticket_id}/feedback'
    assert student.post(url, json={'outcome': outcome}).json['status'] == status
    assert student.post(url, json={'outcome': outcome}).status_code == 409


def test_wrong_feedback_is_rejected(student):
    ticket_id = submit(student, UNKNOWN_ISSUE).json['ticket_id']
    url = f'/api/tickets/{ticket_id}/feedback'
    assert student.post(url, json={'outcome': 'maybe'}).status_code == 400
    assert student.post(url, json={'outcome': 'helpful'}).status_code == 409
    assert student.post('/api/tickets/999/feedback', json={'outcome': 'helpful'}).status_code == 404


def test_dashboard_is_accessible(manager):
    result = manager.get('/api/dashboard')
    assert result.status_code == 200
    assert result.json['degraded'] is False

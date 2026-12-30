"""Requester pages combine both ticket paths without exposing pending articles."""


def test_history_and_handoff(student, known_issue, sign_in):
    tid = student.post('/api/tickets', json={'description': known_issue}).json['ticket_id']
    detail = f'/?ticket={tid}'
    assert detail in student.get('/desk').text
    page = student.get(detail).text
    assert 'AI recommendation' in page and 'AI match score' in page

    other = sign_in('other@example.test', 'requester')
    assert detail not in other.get('/?view=history').text
    assert other.get(detail).status_code == 404
    assert other.get('/?ticket=99999999999999999999999999').status_code == 404

    student.post(f'/api/tickets/{tid}/feedback', json={'outcome': 'needs_human'})
    assert student.get('/?view=history').text.count(detail) == 1
    page = student.get(detail).text
    assert 'Human review requested' in page and 'value="helpful"' not in page


def test_pending_review_hides_candidate(app, student, known_issue):
    app.config['SPOT_CHECK_RATE'] = 1
    result = student.post('/api/tickets', json={'description': known_issue}).json
    page = student.get(f"/?ticket={result['ticket_id']}").text
    assert 'In human review' in page
    assert 'AI match score' not in page and 'value="helpful"' not in page


def test_direct_request_history(student):
    result = student.post('/api/desk/tickets', json={
        'name': 'Sam', 'email': 'sam@example.test', 'subject': 'VPN connection',
        'description': 'My university VPN disconnects every five minutes.'}).json
    assert result['article']
    assert 'VPN connection' in student.get('/?view=history').text
    page = student.get(f"/?ticket={result['ticket_id']}").text
    assert 'Rule-based suggestion' in page and 'AI match score' not in page

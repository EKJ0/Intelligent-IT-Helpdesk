"""Each status allows only its own actions. Everything else is refused and changes nothing."""
import pytest

from db import connect

SAM, TECH = 'sam@example.test', 'tech@example.test'
REASON = {'reason': 'Checked against the description.'}
ACTIONS = {
    'classify': ('agent', dict(category='Printer', urgency='high', impact='lab')),
    'assign': ('agent', dict(technician_id=1)),
    'note': ('technician', dict(text='Checked the tray.')),
    'question': ('technician', dict(text='Which printer is it?')),
    'reply': ('requester', dict(text='The blue one.')),
    'resolve': ('technician', dict(cause='Jam', solution_steps='Clear the tray')),
    'feedback': ('requester', dict(outcome='solved'))}
# FR-06 to FR-12. The ticket is classified and has a technician. `open` is then a reopened ticket,
# which keeps its technician and is not assigned again.
ALLOWED = {
    'open': {'note': 'in progress', 'question': 'waiting for reply', 'resolve': 'resolved'},
    'assigned': {'note': 'in progress', 'question': 'waiting for reply', 'resolve': 'resolved'},
    'in progress': {'note': 'in progress', 'question': 'waiting for reply', 'resolve': 'resolved'},
    'waiting for reply': {'reply': 'waiting for reply'},  # A note follows after the reply
    'resolved': {'feedback': 'closed'},
    'closed': {}}


@pytest.fixture
def browsers(sign_in, manager):
    manager.post('/api/desk/rules', json=dict(category='Printer', urgency='high', impact='lab',
                                              priority='high', response_hours=4))
    manager.post('/api/desk/technicians', json=dict(name='Alex', email=TECH, skills=['Printer'], available=True))
    return dict(requester=sign_in(SAM, 'requester'), agent=sign_in('agent@example.test', 'agent'),
                technician=sign_in(TECH, 'technician'), manager=manager)


@pytest.fixture
def ticket(browsers):
    data = dict(name='Sam', email=SAM, description='The printer in the library is jammed.')
    tid = browsers['requester'].post('/api/desk/tickets', json=data).json['ticket_id']
    for action in ('classify', 'assign'):
        role, data = ACTIONS[action]
        assert browsers[role].post(f'/api/desk/tickets/{tid}/{action}', json=data).status_code == 200
    return tid


def content(settings):
    with connect(settings.database) as db:
        return list(db.iterdump())


@pytest.mark.parametrize('status', ALLOWED)
@pytest.mark.parametrize('action', ACTIONS)
def test_ticket(browsers, ticket, settings, status, action):
    with connect(settings.database) as db:
        db.execute('UPDATE tickets SET status=? WHERE id=?', (status, ticket))
    before = content(settings)
    role, data = ACTIONS[action]
    response = browsers[role].post(f'/api/desk/tickets/{ticket}/{action}', json=data)
    if action in ALLOWED[status]:
        assert (response.status_code, response.json['status']) == (200, ALLOWED[status][action])
    else:
        assert response.status_code == 409 and content(settings) == before
        for other in set(browsers) - {role}:
            assert browsers[other].post(f'/api/desk/tickets/{ticket}/{action}', json=data).status_code == 403


def test_finished_decisions_stay_final(browsers, ticket, settings):
    """A review, a high-stakes request and an alert cannot be decided again."""
    agent, manager = browsers['agent'], browsers['manager']
    browsers['requester'].post('/api/tickets', json={'description': 'The purple lamp hums all day.'})
    assert agent.post('/api/reviews/1/override', json=REASON).status_code == 200
    for action in ('erase_ticket_text', 'unlock_account'):
        agent.post('/api/actions', json=dict(REASON, ticket_id=ticket, action=action))
    assert manager.post('/api/actions/1/reject', json=REASON).status_code == 200
    assert manager.post('/api/actions/2/approve', json=REASON).status_code == 200
    manager.post('/api/demo/evaluate')
    assert manager.post('/api/alerts/1/acknowledge', json=REASON).status_code == 200
    with connect(settings.database) as db:
        db.execute("UPDATE alerts SET status='resolved'")
    before = content(settings)
    for path in ('approve', 'override', 'request_information'):
        data = dict(REASON, question='Which lamp is it?')
        assert agent.post(f'/api/reviews/1/{path}', json=data).status_code == 409
    for path in ('actions/1/approve', 'actions/1/reject', 'actions/2/approve', 'actions/2/reject',
                 'alerts/1/acknowledge', 'alerts/1/escalate'):
        assert manager.post('/api/' + path, json=REASON).status_code == 409, path
    assert content(settings) == before

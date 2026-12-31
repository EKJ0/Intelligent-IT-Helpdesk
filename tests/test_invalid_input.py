"""Malformed input and missing records are refused with a clear answer, never with a server error."""
import re

import pytest

from db import connect

SAM = 'sam@example.test'
REASON = 'Checked against the description.'
FORM = dict(name='Sam', email=SAM, description='The printer in the library is jammed.')
HUGE = 10**30  # Does not fit into a database number
# Every route that reads JSON: role, path (1 is the ID of a record) and valid data.
INPUTS = [
    (None, '/api/auth/login', dict(email=SAM, password='synthetic-password')),
    (None, '/api/desk/tickets', FORM),
    ('requester', '/api/tickets', dict(description=FORM['description'])),
    ('requester', '/api/tickets/1/information', dict(answer='It is the blue one.')),
    ('requester', '/api/tickets/1/feedback', dict(outcome='helpful', comment='Thanks')),
    ('requester', '/api/desk/tickets/1/reply', dict(text='It is the blue one.')),
    ('agent', '/api/desk/tickets/1/classify', dict(category='Printer', urgency='high', impact='lab')),
    ('agent', '/api/reviews/1/override', dict(reason=REASON)),
    ('agent', '/api/actions', dict(ticket_id=1, action='erase_ticket_text', reason=REASON)),
    ('manager', '/api/actions/1/reject', dict(reason=REASON)),
    ('manager', '/api/alerts/1/acknowledge', dict(reason=REASON)),
    ('manager', '/api/monitoring/recover', dict(reason=REASON)),
    ('manager', '/api/articles', dict(title='New', category='VPN', content='Text', approved=False)),
    ('manager', '/api/audit/verify', dict(checkpoint='')),
    ('manager', '/api/desk/categories', dict(name='Beamer')),
    ('manager', '/api/desk/rules', dict(category='Printer', urgency='high', impact='lab', priority='high',
                                        response_hours=4)),
    ('manager', '/api/desk/technicians', dict(name='Alex', email='tech@example.test', skills=['Printer'],
                                              available=True))]
NO_INPUT = {'/api/auth/logout', '/api/articles/rebuild', '/api/demo/evaluate', '/api/monitoring/cycles'}
MALFORMED = {'empty': b'', 'cut off': b'{"reason": "', 'list': b'[]', 'text': b'"text"', 'null': b'null',
             'not UTF-8': b'{"reason": "\xff\xfe"}', 'too deep': b'[' * 100_000,
             'half character': b'{"reason": "\\ud800"}', 'NUL character': b'{"reason": "Long enough\\u0000"}',
             'hidden in a list': b'{"skills": ["\\ud800"]}',
             'hidden in an object': b'{"attachment": {"file_name": "\\ud800", "content": "YQ=="}}'}


@pytest.fixture
def browser(client, sign_in):
    open_ones = {None: client}

    def get(role):
        if role not in open_ones:
            open_ones[role] = sign_in(SAM if role == 'requester' else f'{role}@example.test', role)
        return open_ones[role]
    return get


def content(settings):
    with connect(settings.database) as db:
        return list(db.iterdump())


def test_every_route_with_input_is_listed(app):
    """A new POST route has to be added to INPUTS, so it is tested too."""
    listed = {app.url_map.bind('').match(path, method='POST')[0] for _, path, _ in INPUTS}
    assert listed == {rule.endpoint for rule in app.url_map.iter_rules()
                      if 'POST' in rule.methods and rule.rule not in NO_INPUT}


@pytest.mark.parametrize('kind', MALFORMED)
def test_malformed_body_is_refused_and_saves_nothing(app, browser, settings, kind):
    app.testing = False  # Answer like the real server instead of raising
    for role in ('requester', 'agent', 'manager'):
        browser(role)
    before = content(settings)
    for role, path, _ in INPUTS:
        answer = browser(role).post(path, data=MALFORMED[kind], content_type='application/json')
        assert (answer.status_code, bool(answer.json and answer.json['error'])) == (400, True), path
    assert content(settings) == before


@pytest.mark.parametrize('number, expected', [(999_999, {404}), (HUGE, {400, 404})])
def test_missing_records(app, browser, settings, number, expected):
    app.testing = False
    reads = [('requester', '/api/tickets/1'), ('requester', '/api/desk/tickets/1'), ('agent', '/api/reviews/1'),
             ('agent', '/api/desk/tickets/1'), ('agent', '/api/desk/tickets/1/candidates'),
             ('agent', '/api/desk/tickets/1/attachments/1'), ('agent', '/desk/tickets/1'),
             ('agent', '/desk/reviews/1'), ('requester', '/?ticket=1')]
    calls = [(role, path, None) for role, path in reads] + [i for i in INPUTS if re.search(r'/1\b', i[1])]
    for role in ('requester', 'agent', 'manager'):
        browser(role)
    before = content(settings)
    for role, path, data in calls:
        path = re.sub(r'\b1\b', str(number), path)
        answer = browser(role).open(path, json=data, method='POST' if data else 'GET')
        assert answer.status_code in expected, path
    for data in (dict(ticket_id=number, action='erase_ticket_text', reason=REASON),):
        assert browser('agent').post('/api/actions', json=data).status_code in expected
    assert content(settings) == before

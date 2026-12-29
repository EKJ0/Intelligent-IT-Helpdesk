"""Conventional lifecycle acceptance tests. All contacts and incidents are synthetic."""
from datetime import datetime, timedelta

import pytest

from db import connect, init_db

FORM = dict(name='Sam', email='sam@example.test', department='Lab', phone='123',
            description='  The printer is jammed again.  ', device_number='LAB-1', subject='Paper')
RULE = dict(category='Printer', urgency='high', impact='lab', priority='high', response_hours=4)
TECH = dict(email='tech@example.test', name='Alex', skills=['Printer'], available=True)
FIX = dict(cause='Jam', solution_steps='Clear tray')


USERS = {
    'owner': (FORM['email'], 'requester'), 'other': ('other@example.test', 'requester'),
    'agent': ('desk@example.test', 'agent'), 'manager': ('manager@example.test', 'manager'),
    'tech': (TECH['email'], 'technician'), 'second': ('two@example.test', 'technician')}


@pytest.fixture
def api(client, sign_in):
    browsers = {'public': client}

    def call(path, who='agent', data=None, code=200):
        if who not in browsers:
            browsers[who] = sign_in(*USERS[who])
        response = browsers[who].open('/api/desk/' + path, json=data,
                                      method='POST' if data is not None else 'GET')
        assert response.status_code == code, response.data
        if code >= 400:
            assert response.json['error']
        return response.json
    return call


@pytest.fixture
def ticket(api):
    tid = api('tickets', 'public', FORM, 201)['ticket_id']
    return f'tickets/{tid}'


@pytest.fixture
def classified(api, ticket):
    api('rules', 'manager', RULE)
    api(ticket + '/classify', 'agent', {k: RULE[k] for k in ('category', 'urgency', 'impact')})
    return ticket


@pytest.fixture
def assigned(api, classified):
    tech = api('technicians', 'manager', TECH)
    api(classified + '/assign', 'agent', {'technician_id': tech['id']})
    return classified


def test_FR_01_FR_03_registration_and_confirmation(api, ticket, settings, client):
    assert b'Privacy notice' in client.get('/').data
    first = api(ticket, 'owner')
    assert first['status'] == 'open' and first['category'] is None
    assert first['requester_email'] == FORM['email']
    assert all(first[k] == v for k, v in FORM.items() if k != 'email')
    second = api('tickets', 'public', dict(FORM, name='Sam Lee'), 201)
    assert second['ticket_id'] > first['id']
    assert api(ticket)['name'] == FORM['name']
    with connect(settings.database) as db:
        assert db.execute('SELECT count(*) FROM requesters').fetchone()[0] == 1
        notices = db.execute('SELECT * FROM outbox').fetchall()
        assert len(notices) == 2 and notices[0]['recipient'] == FORM['email']
        assert all(str(first[k]) in notices[0]['body'] for k in ('id', 'created_at', 'subject', 'status'))


@pytest.mark.parametrize('value', [None, 33, '   12345678901234   ', [], {}])
def test_FR_02_all_errors_atomic(api, value, client):
    error = api('tickets', 'public', dict(FORM, name=' ', email='x@', description=value), 400)
    assert all(k in error['error'] for k in ('name', 'email', 'description'))
    assert api('tickets') == []
    assert client.post('/api/tickets', json=['bad']).status_code == 400


def test_FR_04_FR_05_visibility_and_filters(api, assigned):
    api('tickets', 'public', dict(FORM, email='other@example.test'), 201)
    api(assigned, 'other', code=404)
    api(assigned, 'second', code=404)
    api(assigned, 'public', code=401)
    assert len(api('tickets?status=open', 'owner')) == 1
    assert not api('tickets?status=closed', 'owner')
    filters = ['status=assigned', 'category=Printer', 'priority=high', 'technician_id=1']
    for query in filters + ['&'.join(filters + ['keyword=paper'])]:
        assert [t['id'] for t in api('tickets?' + query)] == [1]
    assert not api('tickets?keyword=missing')
    assert len(api('tickets?keyword=jammed')) == 2


def test_FR_06_FR_07_FR_13_rules_and_order(api, ticket):
    for _ in range(2):
        api('tickets', 'public', FORM, 201)
    assert [t['id'] for t in api('tickets?queue=triage')] == [1, 2, 3]
    api('categories', 'manager', {'name': 'printer'}, 409)
    api('categories', 'agent', {'name': 'Lab'}, 403)
    cat = api('categories', 'manager', {'name': 'Lab'})
    api('categories', 'manager', dict(cat, name='Lab PC'))
    data = dict(category='Lab PC', urgency='high', impact='lab')
    api(ticket + '/classify', 'agent', data, 400)
    api('rules', 'manager', dict(RULE, category='Lab PC'))
    api(ticket + '/classify', 'agent', dict(data, category='unknown'), 400)
    assert api(ticket)['category'] is None
    first = api(ticket + '/classify', 'agent', data)
    assert first['priority'] == 'high' and first['status'] == 'open'
    assert datetime.fromisoformat(first['due_at']) == datetime.fromisoformat(first['created_at']) + timedelta(hours=4)
    api('rules', 'manager', dict(RULE, category='Lab PC', priority='critical'))
    for i in (2, 3):
        api(f'tickets/{i}/classify', 'agent', data)
    assert api(ticket)['due_at'] == first['due_at'] and api(ticket)['priority'] == 'high'
    assert [t['id'] for t in api('tickets?queue=assignment')] == [2, 3, 1]


def test_FR_08_FR_14_skills_availability_workload(api, assigned):
    api('technicians', 'manager', dict(TECH, skills=[]), 400)
    api('technicians', 'manager', dict(TECH, name=''), 400)
    api('technicians', 'manager', dict(TECH, email='other@example.test', skills=['Network']))
    second = dict(TECH, email='two@example.test', available=False)
    tech = api('technicians', 'manager', second)
    api('tickets', 'public', FORM, 201)
    api('tickets/2/assign', 'agent', {'technician_id': 1}, 409)
    api('tickets/2/classify', 'agent', RULE)
    assert [r['id'] for r in api('tickets/2/candidates')] == [1]
    api('tickets/2/assign', 'agent', {'technician_id': tech['id']}, 400)
    api('technicians', 'manager', dict(second, available=True))
    assert [r['workload'] for r in api('tickets/2/candidates')] == [0, 1]
    assert api(assigned)['assigned_at']


def test_FR_09_FR_10_history_reply_and_attachment(api, assigned):
    note = assigned + '/note'
    api(note, 'second', {'text': 'wrong tech'}, 404)
    api(note, 'owner', {'text': 'wrong role'}, 403)
    assert api(note, 'tech', {'text': 'Investigating'})['status'] == 'in progress'
    api(assigned + '/question', 'tech', {'text': 'Which tray?'})
    api(note, 'tech', {'text': 'Resume'}, 409)
    file = dict(file_name='test.bin', content='AP8=')
    reply = dict(text='Top', attachment=file)
    api(assigned + '/reply', 'other', reply, 404)
    api(assigned + '/reply', 'owner', dict(reply, attachment=dict(file, content='!')), 400)
    assert api(assigned + '/reply', 'owner', reply)['status'] == 'waiting for reply'
    entries = api(assigned, 'tech')['history']
    assert [r['type'] for r in entries] == ['created', 'classify', 'assign', 'note', 'question', 'reply']
    assert entries[-1]['author'] == FORM['email'] and entries[-1]['created_at']
    url = assigned + '/attachments/' + str(entries[-1]['id'])
    assert api(url, 'tech') == file
    api(url, 'other', code=404)
    assert api(note, 'tech', {'text': 'Resume'})['status'] == 'in progress'


def test_FR_11_FR_12_resolution_reopen_and_closure(api, assigned, settings):
    resolve, feedback = assigned + '/resolve', assigned + '/feedback'
    api(resolve, 'tech', {'cause': 'Jam'}, 400)
    api(resolve, 'second', FIX, 404)
    api(feedback, 'owner', {'outcome': 'solved'}, 409)
    assert api(resolve, 'tech', FIX)['resolved_at']
    api(feedback, 'other', {'outcome': 'solved'}, 404)
    api(feedback, 'owner', {'outcome': 'unknown'}, 400)
    reopened = api(feedback, 'owner', dict(outcome='not solved', comment='Still jammed'))
    assert reopened['status'] == 'open' and reopened['technician_id'] == 1
    assert not reopened['resolved_at']
    api(resolve, 'tech', dict(FIX, solution_steps='Replace tray'))
    api(feedback, 'owner', {'outcome': 'solved'})
    assert not api('tickets?status=open', 'owner')
    assert api('tickets?status=closed', 'owner')[0]['solution_steps'] == 'Replace tray'
    api(assigned + '/note', 'tech', {'text': 'late'}, 409)
    entries = api(assigned)['history']
    assert [(r['old_status'], r['new_status']) for r in entries if r['type'] == 'feedback'] == [
        ('resolved', 'open'), ('resolved', 'closed')]
    with connect(settings.database) as db:
        # SR-01 only accepted requester feedback enters the input loop.
        signals = db.execute("""SELECT event_type,previous_failed_solutions,history_id
                                FROM signals WHERE source='desk' ORDER BY id""").fetchall()
        assert [tuple(row) for row in signals] == [
            ('ticket_submitted', 0, entries[0]['id']),
            ('solution_failed', 0, entries[-3]['id']),
            ('solution_helpful', 1, entries[-1]['id'])]
        mail = db.execute('SELECT * FROM outbox ORDER BY id').fetchall()
        assert len(mail) == 6 and 'Still jammed' in mail[3]['body']
        assert mail[1]['recipient'] == mail[3]['recipient'] == TECH['email']


def test_FR_06_demo_category_is_derived(student, settings):
    with connect(settings.database) as db:
        text = ' '.join(db.execute('SELECT category,title,content FROM articles WHERE id=3').fetchone())
    student.post('/api/tickets', json={'description': text})
    with connect(settings.database) as db:
        assert db.execute('SELECT categories.name FROM tickets JOIN categories ON category_id=categories.id').fetchone()[0] == 'Network'


def test_FR_01_upgrade_preserves_demo(settings):
    with connect(settings.database) as db:
        db.execute('''CREATE TABLE tickets(id INTEGER PRIMARY KEY,description,category,status,
                    article_id,similarity,feedback,created_at)''')
        db.execute("INSERT INTO tickets VALUES(9,'Example','Email','resolved',4,0.8,'helpful','2026')")
    init_db(settings.database)
    init_db(settings.database)
    with connect(settings.database) as db:
        assert tuple(db.execute('''SELECT tickets.id,categories.name,feedback FROM tickets JOIN categories
                                 ON categories.id=tickets.category_id''').fetchone()) == (9, 'Email', 'helpful')
        assert not db.execute('PRAGMA foreign_key_check').fetchall()


def test_FR_04_desk_page(client, student, api):
    assert client.get('/desk').headers['Location'] == '/login'
    assert b'/desk' in student.get('/').data
    assert b'/static/desk.js' in student.get('/desk').data
    assert client.get('/static/desk.js').status_code == 200
    assert api('me', 'owner') == dict(role='requester', email=FORM['email'])
    api('me', 'public', code=401)

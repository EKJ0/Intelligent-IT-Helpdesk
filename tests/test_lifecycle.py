"""Conventional lifecycle acceptance tests. All contacts and incidents are synthetic."""
import sqlite3
from datetime import datetime, timedelta

import pytest

import lifecycle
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


def notices(settings):
    with connect(settings.database) as db:
        return [tuple(row) for row in db.execute('SELECT recipient,body FROM outbox ORDER BY id')]


def test_FR_01_FR_03_registration_and_confirmation(api, ticket, settings, client):
    """FR-01 and FR-03 preserve each submission and issue one confirmation per ID."""
    assert b'Privacy notice' in client.get('/').data
    first = api(ticket, 'owner')
    assert first['status'] == 'open' and first['category'] is None
    assert first['requester_email'] == FORM['email']
    assert all(first[k] == v for k, v in FORM.items() if k != 'email')
    second = api('tickets', 'public', dict(FORM, name='Sam Lee'), 201)
    assert second['ticket_id'] > first['id']
    assert api(ticket)['name'] == FORM['name']
    assert api('tickets/2')['name'] == 'Sam Lee'
    assert len(api('tickets')) == 2
    with connect(settings.database) as db:
        assert db.execute('SELECT count(*) FROM requesters').fetchone()[0] == 1
    assert notices(settings) == [
        (FORM['email'], f"Ticket #{t['id']}: {t['created_at']} | Paper | open")
        for t in (first, api('tickets/2'))]


def test_FR_01_storage_failure_rolls_back(api, settings, monkeypatch):
    def fail(*args, **kwargs):
        raise sqlite3.OperationalError('disk full')

    monkeypatch.setattr(lifecycle.signals, 'record', fail)
    api('tickets', 'public', FORM, 503)
    with connect(settings.database) as db:
        for table in ('requesters', 'tickets', 'history', 'outbox'):
            assert db.execute(f'SELECT count(*) FROM {table}').fetchone()[0] == 0


def test_FR_03_mail_failure_keeps_ticket(api, monkeypatch):
    def offline(*args):
        raise OSError('mail unavailable')

    monkeypatch.setattr(lifecycle, 'notify', offline)
    result = api('tickets', 'public', FORM, 201)
    assert api(f"tickets/{result['ticket_id']}", 'owner')['status'] == 'open'


def test_FR_02_required_fields_and_boundary(api, settings):
    """FR-02 rejects each missing field separately and accepts exactly 15 trimmed characters."""
    minimal = dict(name='Sam', email=FORM['email'], description=' 123456789012345 ')
    for field in minimal:
        for value in ('', None):
            bad = minimal.copy()
            if value is None:
                del bad[field]
            else:
                bad[field] = value
            assert field in api('tickets', 'public', bad, 400)['error']
    assert 'email' in api('tickets', 'public', dict(minimal, email='a@bad..test'), 400)['error']
    with connect(settings.database) as db:
        for table in ('requesters', 'tickets', 'history', 'outbox', 'signals'):
            assert not db.execute(f'SELECT * FROM {table}').fetchall()
    result = api('tickets', 'public', minimal, 201)
    assert api('tickets/1')['description'] == minimal['description']
    assert notices(settings) == [(FORM['email'], f"Ticket #1: {result['created_at']} |  | open")]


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


def test_FR_04_FR_05_mixed_history(api, assigned, sign_in):
    """FR-04 scopes history to its owner. FR-05 intersects independent agent filters."""
    api(assigned + '/note', 'tech', {'text': 'Inspecting tray'})
    api(assigned + '/resolve', 'tech', FIX)
    api(assigned + '/feedback', 'owner', {'outcome': 'solved'})
    api('tickets', 'public', dict(FORM, subject='Other printer'), 201)
    api('tickets/2/classify', 'agent', RULE)
    api('tickets', 'public', dict(FORM, email='other@example.test', subject='Private'), 201)
    for query, expected in [('status=open', [2]), ('status=closed', [1]), ('keyword=Private', [])]:
        assert [t['id'] for t in api('tickets?' + query, 'owner')] == expected
    for query, expected in [('category=Printer', [1, 2]), ('status=open', [2, 3]),
                            ('keyword=OTHER', [2]), ('category=Printer&status=open', [2])]:
        assert [t['id'] for t in api('tickets?' + query)] == expected
    api('tickets?queue=invalid', code=400)
    student = sign_in(*USERS['owner'])
    for status, shown, hidden in [('open', 2, 1), ('closed', 1, 2)]:
        page = student.get('/?view=history&status=' + status).text
        assert f'/?ticket={shown}' in page and f'/?ticket={hidden}' not in page and 'Private' not in page
    detail = student.get('/?ticket=1').text
    assert 'Inspecting tray' in detail and 'Clear tray' in detail and 'Closed' in detail


def test_FR_06_FR_07_FR_13_rules_and_order(api, ticket):
    """FR-06, FR-07 and FR-13 apply rule edits only to future classifications."""
    for _ in range(2):
        api('tickets', 'public', FORM, 201)
    assert [t['id'] for t in api('tickets?queue=triage')] == [1, 2, 3]
    api('categories', 'manager', {'name': 'printer'}, 409)
    api('categories', 'agent', {'name': 'Lab'}, 403)
    cat = api('categories', 'manager', {'name': 'Lab'})
    assert api('categories', 'manager', dict(cat, name='Lab PC')) == dict(cat, name='Lab PC')
    data = dict(category='Lab PC', urgency='high', impact='lab')
    api(ticket + '/classify', 'agent', data, 400)
    api('rules', 'manager', dict(RULE, category='Lab PC'))
    api(ticket + '/classify', 'agent', dict(data, category='unknown'), 400)
    assert api(ticket)['category'] is None
    first = api(ticket + '/classify', 'agent', data)
    assert first['priority'] == 'high' and first['status'] == 'open'
    assert datetime.fromisoformat(first['due_at']) == datetime.fromisoformat(first['created_at']) + timedelta(hours=4)
    updated = dict(RULE, category='Lab PC', priority='critical', response_hours=1)
    assert api('rules', 'manager', updated) == updated
    api('rules', 'manager', dict(updated, response_hours=0), 400)
    for i in (2, 3):
        saved = api(f'tickets/{i}/classify', 'agent', data)
        assert saved['category'] == 'Lab PC' and saved['priority'] == 'critical'
        assert datetime.fromisoformat(saved['due_at']) - datetime.fromisoformat(saved['created_at']) == timedelta(hours=1)
    assert api(ticket)['due_at'] == first['due_at'] and api(ticket)['priority'] == 'high'
    assert [t['id'] for t in api('tickets?queue=assignment')] == [2, 3, 1]


def test_FR_06_FR_07_FR_08_queue_order(api, settings):
    """FR-06 through FR-08 sort by creation in triage and by priority then due time for assignment."""
    for _ in range(3):
        api('tickets', 'public', FORM, 201)
    with connect(settings.database) as db:
        for tid, hour in enumerate((3, 1, 2), 1):
            db.execute('UPDATE tickets SET created_at=? WHERE id=?', (f'2026-01-01T0{hour}:00:00+00:00', tid))
    assert [t['id'] for t in api('tickets?queue=triage')] == [2, 3, 1]
    rules = [RULE, dict(RULE, urgency='low', priority='low', response_hours=1),
             dict(RULE, impact='campus', response_hours=2)]
    for tid, rule in enumerate(rules, 1):
        api('rules', 'manager', rule)
        data = {k: rule[k] for k in ('category', 'urgency', 'impact')}
        saved = api(f'tickets/{tid}/classify', 'agent', data)
        assert saved['priority'] == rule['priority']
        assert datetime.fromisoformat(saved['due_at']) == (
            datetime.fromisoformat(saved['created_at']) + timedelta(hours=rule['response_hours']))
        api(f'tickets/{tid}/classify', 'agent', data, 409)
    assert [t['id'] for t in api('tickets?queue=assignment')] == [3, 1, 2]
    assert api('tickets/3/candidates') == []


def test_FR_08_FR_14_skills_availability_workload(api, assigned, settings):
    """FR-08 and FR-14 exclude unsuitable technicians and refresh availability and workload."""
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
    saved = api(assigned)
    assert saved['assigned_at'] and saved['status'] == 'assigned' and saved['technician_id'] == 1
    assert notices(settings)[1:] == [(TECH['email'], 'Ticket #1: Assigned to you'),
                                    (FORM['email'], f"Ticket #2: {api('tickets/2')['created_at']} | Paper | open")]
    api('tickets/2/assign', 'agent', {'technician_id': 2}, 400)
    assert api('technicians', 'manager', second) == dict(second, id=tech['id'])
    assert [r['id'] for r in api('tickets/2/candidates')] == [1]
    api(assigned + '/resolve', 'tech', FIX)
    assert api('tickets/2/candidates')[0]['workload'] == 0


def test_FR_09_FR_10_history_reply_and_attachment(api, assigned, settings):
    """FR-09 and FR-10 restrict work and attachments to the participants in this exchange."""
    detail = api(assigned, 'tech')
    for key in ('subject', 'description', 'device_number'):
        assert detail[key] == FORM[key]
    assert detail['priority'] == 'high' and detail['due_at']
    note = assigned + '/note'
    api(note, 'second', {'text': 'wrong tech'}, 404)
    api(assigned + '/question', 'second', {'text': 'Wrong technician'}, 404)
    api(note, 'owner', {'text': 'wrong role'}, 403)
    assert api(note, 'tech', {'text': 'Investigating'})['status'] == 'in progress'
    api(note, 'tech', {'text': '  '}, 400)
    assert api(assigned + '/question', 'tech', {'text': 'Which tray?'})['status'] == 'waiting for reply'
    assert notices(settings)[2:] == [(FORM['email'], 'Ticket #1: Which tray?')]
    api(note, 'tech', {'text': 'Resume'}, 409)
    file = dict(file_name='test.bin', content='AP8=')
    reply = dict(text='Top', attachment=file)
    api(assigned + '/reply', 'other', reply, 404)
    api(assigned + '/reply', 'owner', dict(reply, attachment=dict(file, content='!')), 400)
    assert api(assigned + '/reply', 'owner', reply)['status'] == 'waiting for reply'
    entries = api(assigned, 'tech')['history']
    assert [r['type'] for r in entries] == ['created', 'classify', 'assign', 'note', 'question', 'reply']
    assert entries[-1]['author'] == FORM['email'] and entries[-1]['created_at']
    assert entries[-1]['text'] == 'Top'
    assert entries[3]['author'] == TECH['email'] and entries[3]['created_at']
    assert entries[3]['text'] == 'Investigating'
    url = assigned + '/attachments/' + str(entries[-1]['id'])
    assert api(url, 'tech') == file
    api(url, 'other', code=404)
    api(url, 'second', code=404)
    assert api(note, 'tech', {'text': 'Resume'})['status'] == 'in progress'


def test_FR_11_FR_12_resolution_reopen_and_closure(api, assigned, settings):
    """FR-11 and FR-12 preserve both attempts and notify the correct party at each transition."""
    resolve, feedback = assigned + '/resolve', assigned + '/feedback'
    api(resolve, 'tech', {'cause': 'Jam'}, 400)
    api(resolve, 'tech', {'solution_steps': 'Clear tray'}, 400)
    assert api(assigned)['status'] == 'assigned' and len(notices(settings)) == 2
    api(resolve, 'second', FIX, 404)
    api(feedback, 'owner', {'outcome': 'solved'}, 409)
    resolved = api(resolve, 'tech', FIX)
    assert resolved['resolved_at'] and resolved['status'] == 'resolved'
    assert all(resolved[key] == value for key, value in FIX.items())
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
    assert all(r['created_at'] for r in entries if r['type'] == 'feedback')
    assert notices(settings)[2:] == [
        (FORM['email'], 'Ticket #1: Clear tray Please confirm whether this solved the issue.'),
        (TECH['email'], 'Ticket #1: Reopened: Still jammed'),
        (FORM['email'], 'Ticket #1: Replace tray Please confirm whether this solved the issue.'),
        (FORM['email'], 'Ticket #1: Closed')]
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

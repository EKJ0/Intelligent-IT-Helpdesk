"""UC-17: sign-in, sessions, route permissions and ticket ownership."""
from datetime import datetime, timedelta, timezone

import pytest

import auth
from auth import DEMO_ACCOUNTS, MAX_FAILURES, PUBLIC, ROLES
from config import Settings
from conftest import PASSWORD
from db import connect, init_db

SAM = 'sam@example.test'
STAFF_ROLES = [role for role in ROLES if role != 'requester']


def login(client, email=SAM, password=PASSWORD):
    return client.post('/api/auth/login', json={'email': email, 'password': password})


def sql(settings, query, *values):
    with connect(settings.database) as conn:
        return conn.execute(query, values).fetchone()


# Passwords and sign-in

def test_password_is_stored_only_as_salted_hash(sign_in, settings):
    sign_in(SAM, 'requester')
    sign_in('robin@example.test', 'requester')
    with connect(settings.database) as conn:
        hashes = [r[0] for r in conn.execute('SELECT password_hash FROM accounts')]
    assert all(h.startswith('scrypt:') and PASSWORD not in h for h in hashes)
    assert hashes[0] != hashes[1]


@pytest.mark.parametrize('role', ROLES)
def test_valid_sign_in_opens_the_desk(sign_in, role):
    browser = sign_in('person@example.test', role)
    assert browser.get('/api/desk/me').json == {'role': role, 'email': 'person@example.test'}
    page = browser.get('/desk')
    assert page.status_code == 200 and ROLES[role].encode() in page.data
    assert browser.get('/login').headers['Location'] == '/desk'


def test_wrong_and_unknown_sign_in_look_the_same(student, client):
    wrong = login(client, password='wrong-password')
    unknown = login(client, email='nobody@example.test')
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json == unknown.json
    assert 'Set-Cookie' not in wrong.headers
    assert client.get('/api/desk/me').status_code == 401


@pytest.mark.parametrize('body', [{}, {'email': SAM}, {'email': 1, 'password': []},
                                  {'email': SAM, 'password': 'x' * 100_000}])
def test_malformed_sign_in_is_rejected(student, client, body):
    assert client.post('/api/auth/login', json=body).status_code == 401


def test_sign_in_accepts_only_json(student, client):
    form = {'email': SAM, 'password': PASSWORD}
    assert client.post('/api/auth/login', data=form).status_code == 400


def test_repeated_failures_block_the_account_for_a_while(student, client, settings):
    for _ in range(MAX_FAILURES):
        login(client, password='wrong-password')
    assert login(client).status_code == 401
    past = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
    with connect(settings.database) as conn:
        conn.execute('UPDATE accounts SET locked_until=?', (past,))
    assert login(client).status_code == 200


# Sessions

def test_session_cookie_flags(student, client, app):
    cookie = login(client).headers['Set-Cookie']
    assert 'HttpOnly' in cookie and 'SameSite=Lax' in cookie and 'Expires=' in cookie
    assert 'Secure' not in cookie
    app.config['SESSION_COOKIE_SECURE'] = True
    assert 'Secure' in login(client).headers['Set-Cookie']


def test_sign_out_also_stops_a_copied_cookie(student, app):
    copied = app.test_client()
    copied.set_cookie('helpwise_session', student.get_cookie('helpwise_session').value)
    assert copied.get('/api/desk/me').status_code == 200
    assert student.post('/api/auth/logout').status_code == 200
    assert student.get('/api/desk/me').status_code == 401
    assert copied.get('/api/desk/me').status_code == 401


def test_changed_cookie_is_ignored(student):
    value = student.get_cookie('helpwise_session').value
    student.set_cookie('helpwise_session', 'x' + value[1:])
    assert student.get('/api/desk/me').status_code == 401


def test_session_expires(student, app):
    app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(seconds=-1)
    assert student.get('/api/desk/me').status_code == 401


def test_password_reset_ends_sessions_and_role_changes_apply(student, app, settings):
    with connect(settings.database) as conn:
        conn.execute("UPDATE accounts SET role='manager'")
    assert student.get('/api/dashboard').status_code == 200
    with app.app_context():
        auth.save_account(SAM, 'Sam', 'requester', PASSWORD + '2')
    assert student.get('/api/desk/me').status_code == 401


@pytest.mark.parametrize('token', [None, 'wrong'])
def test_changes_need_the_csrf_token(manager, token):
    del manager.environ_base['HTTP_X_CSRF_TOKEN']
    headers = {'X-CSRF-Token': token} if token else {}
    for path in ('/api/demo/evaluate', '/api/desk/categories', '/api/auth/logout'):
        assert manager.post(path, json={'name': 'New'}, headers=headers).status_code == 403
    assert manager.get('/health').json['ai_recommendations_enabled'] is True


def test_private_answers_are_not_cached(student):
    assert student.get('/api/desk/tickets').headers['Cache-Control'] == 'no-store'
    assert student.get('/desk').headers['X-Frame-Options'] == 'DENY'


# Route permissions

def test_every_other_route_needs_sign_in(app, client):
    """Checks the route list itself, so new routes are covered automatically."""
    checked = 0
    for rule in app.url_map.iter_rules():
        if rule.endpoint in PUBLIC:
            continue
        path = rule.rule.replace('<int:tid>', '1').replace('<int:entry>', '1')
        path = path.replace('<int:ticket_id>', '1').replace('<action>', 'note')
        path = path.replace('<int:rid>', '1').replace('<decision>', 'approve')
        for method in rule.methods - {'HEAD', 'OPTIONS'}:
            assert client.open(path, method=method, json={}).status_code == 401, path
            checked += 1
    assert checked >= 15


def test_public_routes_do_not_show_private_data(client):
    assert client.post('/api/tickets', json={'description': 'My VPN is broken today'}).status_code == 401
    page = client.get('/').data
    assert b'AI demonstration' not in page and b'Monitoring dashboard' not in page


MANAGER_ONLY = [('GET', '/api/actions'), ('POST', '/api/actions/1/approve'), ('POST', '/api/actions/1/reject'),
                ('POST', '/api/articles/rebuild'), ('GET', '/api/dashboard'), ('POST', '/api/demo/evaluate'),
                ('POST', '/api/monitoring/recover'), ('GET', '/monitoring'),
                ('POST', '/api/alerts/1/acknowledge'), ('POST', '/api/alerts/1/escalate'), ('POST', '/api/desk/categories'),
                ('POST', '/api/desk/rules'), ('POST', '/api/desk/technicians'), ('GET', '/api/desk/reports')]


@pytest.mark.parametrize('role', ['requester', 'agent', 'technician'])
def test_administration_and_governance_need_the_administrator(sign_in, role):
    browser = sign_in('person@example.test', role)
    for method, path in MANAGER_ONLY:
        assert browser.open(path, method=method, json={}).status_code == 403, path
    assert browser.get('/health').json['ai_recommendations_enabled'] is True


@pytest.mark.parametrize('role', STAFF_ROLES)
def test_ai_demo_tickets_are_for_students(sign_in, role, known_issue):
    browser = sign_in('person@example.test', role)
    assert browser.post('/api/tickets', json={'description': known_issue}).status_code == 403


def test_agent_actions_are_closed_to_others(sign_in, client):
    form = dict(name='Sam', email=SAM, description='The printer is jammed again.')
    client.post('/api/desk/tickets', json=form)
    for email, role in ((SAM, 'requester'), ('tech@example.test', 'technician'),
                        ('manager@example.test', 'manager')):
        browser = sign_in(email, role)
        for action in ('classify', 'assign'):
            assert browser.post(f'/api/desk/tickets/1/{action}', json={}).status_code == 403
        assert browser.get('/api/desk/tickets/1/candidates').status_code == 403
    assert sign_in('manager@example.test', 'manager').get('/api/desk/tickets').status_code == 403
    assert sign_in('tech@example.test', 'technician').get('/api/desk/tickets').json == []


# Ticket ownership

def test_students_cannot_answer_for_an_ai_ticket_of_someone_else(student, sign_in, known_issue):
    ticket = student.post('/api/tickets', json={'description': known_issue}).json['ticket_id']
    url = f'/api/tickets/{ticket}/feedback'
    other = sign_in('robin@example.test', 'requester')
    assert other.post(url, json={'outcome': 'failed'}).status_code == 404
    assert student.post(url, json={'outcome': 'helpful'}).json['status'] == 'resolved'


def test_upgrade_adds_accounts_and_keeps_tickets(settings):
    init_db(settings.database)
    with connect(settings.database) as conn:
        conn.execute("INSERT INTO tickets(id,description,status,created_at) "
                     "VALUES (7,'Old demo ticket','solution_suggested','2026')")
        conn.execute('ALTER TABLE tickets DROP COLUMN demo_owner')
        conn.execute('DROP TABLE accounts')
    init_db(settings.database)
    init_db(settings.database)
    assert tuple(sql(settings, 'SELECT id,demo_owner FROM tickets')) == (7, None)
    assert sql(settings, 'SELECT COUNT(*) FROM accounts')[0] == 0


# Commands and settings

def test_demo_accounts_command(app, client):
    runner = app.test_cli_runner()
    short = runner.invoke(args=['create-demo-accounts', '--password', 'short'])
    assert short.exit_code == 1 and '12' in short.output
    done = runner.invoke(args=['create-demo-accounts', '--password', PASSWORD])
    assert done.exit_code == 0 and PASSWORD not in done.output
    assert {role for _, _, role in DEMO_ACCOUNTS} == set(ROLES)
    assert all(email.endswith('@example.test') for email, _, _ in DEMO_ACCOUNTS)
    for email, _, role in DEMO_ACCOUNTS:
        assert login(client, email).json['role'] == role


def test_create_account_command(app, client):
    runner = app.test_cli_runner()
    args = ['create-account', SAM, 'Sam', 'agent', '--password', PASSWORD]
    assert runner.invoke(args=args).exit_code == 0
    assert login(client).json['role'] == 'agent'
    args[3] = 'root'
    assert runner.invoke(args=args).exit_code != 0


def test_session_settings(monkeypatch):
    assert Settings().secret_key != Settings().secret_key
    assert Settings().secret_key not in repr(Settings())
    monkeypatch.setenv('HELPWISE_SECRET_KEY', 'too-short')
    with pytest.raises(ValueError, match='HELPWISE_SECRET_KEY'):
        Settings.from_env()
    monkeypatch.setenv('HELPWISE_SECRET_KEY', 'k' * 32)
    monkeypatch.setenv('HELPWISE_HTTPS_ONLY', '1')
    assert Settings.from_env().https_only is True

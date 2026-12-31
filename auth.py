"""Local accounts, sign-in sessions and route protection.

HelpWise keeps its own accounts. It is not connected to a university sign-in service.
"""
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import click
from flask import Blueprint, g, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from db import connect
from lifecycle import email as valid_email, require, text
from tickets import TicketError

ROLES = {'requester': 'Student / staff', 'agent': 'IT technician (helpdesk)',
         'technician': 'IT technician (support)', 'manager': 'Administrator'}

# Every other route needs a signed-in user, so a new route is protected by default.
# create_ticket checks the user itself, because it also accepts the public form.
PUBLIC = {'static', 'home', 'health', 'desk_page', 'auth.login_page', 'auth.login',
          'desk.submit', 'create_ticket'}

MIN_PASSWORD, MAX_PASSWORD = 12, 200
MAX_FAILURES, LOCK_TIME = 5, timedelta(minutes=15)
SIGN_IN_ERROR = 'Email or password is wrong, or the account is blocked for a short time.'

# Synthetic people. The reserved domain example.test cannot receive email.
DEMO_ACCOUNTS = [('sam@example.test', 'Sam Demo', 'requester'),
                 ('robin@example.test', 'Robin Demo', 'requester'),
                 ('agent@example.test', 'Kim Demo', 'agent'),
                 ('tech@example.test', 'Alex Demo', 'technician'),
                 ('tech2@example.test', 'Jo Demo', 'technician'),
                 ('manager@example.test', 'Chris Demo', 'manager'),
                 ('owner@example.test', 'Lee Demo', 'manager')]

# Checked when an email is unknown, so the answer takes about as long as for a real account.
_UNKNOWN_HASH = generate_password_hash(secrets.token_hex())

auth = Blueprint('auth', __name__, cli_group=None)


def save_account(address, name, role, password):
    """Create an account, or replace its details and end its sessions."""
    require(valid_email(address), 'Invalid email')
    require(text(name), 'Name required')
    require(role in ROLES, 'Invalid role')
    require(isinstance(password, str) and MIN_PASSWORD <= len(password) <= MAX_PASSWORD,
            f'Password must have {MIN_PASSWORD} to {MAX_PASSWORD} characters')
    with connect() as conn:
        conn.execute('''INSERT INTO accounts(email,name,role,password_hash) VALUES (?,?,?,?)
            ON CONFLICT(email) DO UPDATE SET name=excluded.name,role=excluded.role,
            password_hash=excluded.password_hash,session_version=session_version+1,
            failed_logins=0,locked_until=NULL''',
            (address, name, role, generate_password_hash(password)))


def check_login(address, password):
    """Return the account, or None. Several wrong passwords block the account for a while."""
    if not (isinstance(address, str) and isinstance(password, str)
            and len(password) <= MAX_PASSWORD):
        return None
    with connect() as conn:
        account = conn.execute('SELECT * FROM accounts WHERE email=?',
                               (address.strip(),)).fetchone()
    correct = check_password_hash(account['password_hash'] if account else _UNKNOWN_HASH, password)
    if not account:
        return None
    current = datetime.now(timezone.utc)
    if account['locked_until'] and datetime.fromisoformat(account['locked_until']) > current:
        return None
    with connect() as conn:
        if correct:
            conn.execute('UPDATE accounts SET failed_logins=0,locked_until=NULL WHERE id=?',
                         (account['id'],))
            return account
        conn.execute('''UPDATE accounts SET
            locked_until=CASE WHEN failed_logins+1>=? THEN ? END,
            failed_logins=CASE WHEN failed_logins+1>=? THEN 0 ELSE failed_logins+1 END
            WHERE id=?''', (MAX_FAILURES, (current + LOCK_TIME).isoformat(),
                            MAX_FAILURES, account['id']))
    return None


def current_account():
    """The signed-in account. Role and session are checked in the database every time."""
    if 'account' not in g:
        g.account = None
        if 'account_id' in session:
            with connect() as conn:
                g.account = conn.execute(
                    'SELECT * FROM accounts WHERE id=? AND session_version=?',
                    (session['account_id'], session.get('version'))).fetchone()
    return g.account


def identity(*roles):
    """Return (role, email) of the signed-in user, or reject the request."""
    account = current_account()
    require(account, 'Sign-in required', 401)
    require(not roles or account['role'] in roles, 'Action forbidden', 403)
    return account['role'], account['email']


def protect():
    """Runs before every request."""
    if request.endpoint is None:
        return
    if request.endpoint not in PUBLIC:
        identity()
    changes_data = request.method not in ('GET', 'HEAD', 'OPTIONS')
    if changes_data and request.endpoint != 'auth.login' and current_account():
        # Another website can make the browser send the cookie, but it cannot read this token.
        given = request.headers.get('X-CSRF-Token', '')
        require(hmac.compare_digest(given.encode(), session['csrf'].encode()),
                'Missing or invalid CSRF token', 403)


def add_headers(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    if request.endpoint != 'static':
        response.headers['Cache-Control'] = 'no-store'
    return response


def page_data():
    """Values for all templates."""
    account = current_account()
    return dict(user=account, role_name=ROLES[account['role']] if account else None,
                csrf_token=session['csrf'] if account else '')


def init_auth(app):
    app.register_blueprint(auth)
    app.before_request(protect)
    app.after_request(add_headers)
    app.context_processor(page_data)


def _check_text(value):
    """SQLite cannot store half characters, and its length checks stop at a NUL character."""
    if isinstance(value, str):
        value.encode('utf-8')
        require('\0' not in value, 'Text contains an invalid character')
    elif isinstance(value, (dict, list)):
        for item in value.values() if isinstance(value, dict) else value:
            _check_text(item)


def payload():
    """The JSON object of the request. All routes with input read it here."""
    try:
        data = request.get_json(silent=True)
        _check_text(data)
    except (RecursionError, UnicodeError):  # Nested too deeply, or half of a character pair
        raise TicketError('Invalid JSON text', 400) from None
    require(isinstance(data, dict), 'Expected a JSON object')
    return data


@auth.get('/login')
def login_page():
    return redirect(url_for('desk_page')) if current_account() else render_template('login.html')


@auth.post('/api/auth/login')
def login():
    # Only JSON is accepted. A form on another website cannot send it.
    data = payload()
    account = check_login(data.get('email'), data.get('password'))
    require(account, SIGN_IN_ERROR, 401)
    session.clear()
    session.permanent = True
    session.update(account_id=account['id'], version=account['session_version'],
                   csrf=secrets.token_urlsafe(32))
    return jsonify(role=account['role'], email=account['email'], csrf_token=session['csrf'])


@auth.post('/api/auth/logout')
def logout():
    """End all sessions of the account, so copied cookies stop working too."""
    with connect() as conn:
        conn.execute('UPDATE accounts SET session_version=session_version+1 WHERE id=?',
                     (current_account()['id'],))
    session.clear()
    return jsonify(signed_in=False)


password_option = click.option('--password', envvar='HELPWISE_NEW_PASSWORD', prompt=True,
                               hide_input=True, confirmation_prompt=True)


def _save_or_fail(*account):
    try:
        save_account(*account)
    except TicketError as exc:
        raise click.ClickException(str(exc)) from None


@auth.cli.command('create-account')
@click.argument('email')
@click.argument('name')
@click.argument('role', type=click.Choice(list(ROLES)))
@password_option
def create_account_command(email, name, role, password):
    """Create an account or reset an existing one."""
    _save_or_fail(email, name, role, password)
    click.echo(f'Saved {email} ({ROLES[role]})')


@auth.cli.command('create-demo-accounts')
@password_option
def create_demo_accounts_command(password):
    """Create or reset the synthetic demo accounts with one shared password."""
    for address, name, role in DEMO_ACCOUNTS:
        _save_or_fail(address, name, role, password)
        click.echo(f'{address}  {ROLES[role]}')

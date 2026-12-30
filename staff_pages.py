"""Pages for IT technicians and administrators.

The pages only read stored data. Every form sends its values to an existing API route,
which checks role, state and input again.
"""
import json

from flask import Blueprint, current_app, render_template, request

import approvals
import articles
import baseline
import lifecycle
import tickets
from auth import current_account, identity
from db import connect, now
from smart import alerts, audit, imbalance, monitoring, policy, recovery, review

pages = Blueprint('staff', __name__)

STATUSES = ('open', 'assigned', 'in progress', 'waiting for reply', 'resolved', 'closed')
PRIORITIES = ('critical', 'high', 'medium', 'low')
FILTERS = ('status', 'priority', 'category', 'keyword')
AGENT_FILTERS = ('queue', 'support_queue', 'technician_id')
AUDIT_ROWS = 50


@pages.errorhandler(tickets.TicketError)
def unavailable(exc):
    return render_template('staff/error.html', title='Page unavailable', message=str(exc)), exc.status


def desk():
    """Start page after sign-in: the ticket queue, or the overview of an administrator."""
    actor = identity('agent', 'technician', 'manager')
    return overview() if actor[0] == 'manager' else queue(actor)


def _overdue(ticket):
    return bool(ticket['due_at'] and ticket['due_at'] < now() and ticket['status'] not in ('resolved', 'closed'))


def queue(actor):
    names = FILTERS + (AGENT_FILTERS if actor[0] == 'agent' else ())
    filters = {name: request.args[name].strip() for name in names if request.args.get(name, '').strip()}
    with connect() as db:
        rows = [dict(t, overdue=_overdue(t)) for t in lifecycle.search(db, actor, filters)]
        counts = {name: len(lifecycle.search(db, actor, {'queue': name}))
                  for name in ('triage', 'assignment')} if actor[0] == 'agent' else {}
        return render_template(
            'staff/queue.html', active='queue', title='Ticket queue', rows=rows, filters=filters, counts=counts,
            open_reviews=review.open_count() if actor[0] == 'agent' else None,
            statuses=STATUSES, priorities=PRIORITIES, support_queues=baseline.QUEUES,
            categories=[r[0] for r in db.execute('SELECT name FROM categories ORDER BY name')],
            technicians=db.execute('SELECT id,name FROM technicians ORDER BY name').fetchall())


@pages.get('/desk/tickets/<int:tid>')
def ticket(tid):
    actor = identity('agent', 'technician')
    with connect() as db:
        t = lifecycle.get(db, actor, tid)
        t['overdue'] = _overdue(t)
        history = lifecycle.history(db, tid)
        rules = candidates = None
        if actor[0] == 'agent' and t['status'] == 'open' and not t['technician_id']:
            if t['category_id'] is None:
                rules = db.execute('''SELECT c.name AS category,r.* FROM priority_rules r
                    JOIN categories c ON c.id=r.category_id ORDER BY c.name,r.response_hours''').fetchall()
            else:
                candidates = lifecycle.candidates(db, t)
        article = db.execute('''SELECT m.article_id,m.article_version,m.method,a.title FROM recommendations m
            LEFT JOIN articles a ON a.id=m.article_id WHERE m.ticket_id=?''', (tid,)).fetchone()
        actions = db.execute('SELECT action,status,requested_at FROM action_requests WHERE ticket_id=? ORDER BY id',
                             (tid,)).fetchall()
    # The same rules as in lifecycle.change, so a form is shown only if it can be used.
    waiting = t['status'] == 'waiting for reply'
    working = actor[0] == 'technician' and t['status'] not in ('resolved', 'closed')
    return render_template(
        'staff/ticket.html', active='queue', title=f'Ticket #{tid}', t=t, history=history, rules=rules,
        candidates=candidates, article=article, actions=actions, labels=approvals.ACTIONS,
        can_note=working and (not waiting or history[-1]['type'] == 'reply'), can_resolve=working and not waiting)


@pages.get('/desk/reviews')
def reviews():
    identity('agent')
    closed = request.args.get('status') == 'closed'
    return render_template('staff/reviews.html', active='reviews', title='AI reviews', closed=closed,
                           rows=review.queue(show_closed=closed))


@pages.get('/desk/reviews/<int:rid>')
def review_page(rid):
    identity('agent')
    return render_template('staff/review.html', active='reviews', title='AI review', r=review.detail(rid))


def overview():
    with connect() as db:
        waiting = alerts.waiting(db)
    counts = tickets.count_by_status()
    return render_template('staff/overview.html', active='overview', title='Administration', counts=counts,
                           waiting=waiting, pending=approvals.pending_count(), open_reviews=review.open_count(),
                           degraded=policy.degraded())


@pages.get('/admin/approvals')
def approval_page():
    _, manager = identity('manager')
    return render_template('staff/approvals.html', active='approvals', title='Approvals', me=manager,
                           rows=approvals.listing())


@pages.get('/admin/articles')
def article_page():
    identity('manager')
    with connect() as db:
        categories = [r[0] for r in db.execute('SELECT name FROM categories ORDER BY name')]
    return render_template('staff/articles.html', active='articles', title='Knowledge base',
                           rows=articles.listing(), categories=categories, limits=articles.MAX_LENGTH)


@pages.get('/admin/reports')
def reports():
    identity('manager')
    with connect() as db:
        return render_template(
            'staff/reports.html', active='reports', title='Ticket reports', filters=request.args,
            result=lifecycle.report(db, request.args) if request.args else None,
            categories=[r[0] for r in db.execute('SELECT name FROM categories ORDER BY name')],
            technicians=db.execute('SELECT id,name,email FROM technicians ORDER BY name').fetchall())


@pages.get('/admin/setup')
def setup():
    identity('manager')
    with connect() as db:
        technicians = [dict(r, skills=(r['skills'] or '').split('\n')) for r in db.execute('''
            SELECT t.*, EXISTS(SELECT 1 FROM accounts a WHERE a.email=t.email AND a.role='technician') AS account,
                (SELECT group_concat(c.name,char(10)) FROM skills s JOIN categories c ON c.id=s.category_id
                 WHERE s.technician_id=t.id) AS skills,
                (SELECT count(*) FROM tickets k WHERE k.technician_id=t.id
                 AND k.status NOT IN ('resolved','closed')) AS workload
            FROM technicians t ORDER BY t.name''')]
        return render_template(
            'staff/setup.html', active='setup', title='Service setup', technicians=technicians,
            priorities=PRIORITIES, categories=db.execute('SELECT * FROM categories ORDER BY name').fetchall(),
            rules=db.execute('''SELECT c.name AS category,r.* FROM priority_rules r
                JOIN categories c ON c.id=r.category_id ORDER BY c.name,r.response_hours''').fetchall())


@pages.get('/monitoring')
def monitoring_page():
    identity('manager')
    with connect() as db:
        inbox, attempts = alerts.inbox(db), recovery.attempts(db)
        waiting = alerts.waiting(db)
    # The charts load the measured cycles from /api/dashboard.
    return render_template('staff/monitoring.html', active='monitoring', title='Monitoring', alerts=inbox,
                           waiting=waiting, attempts=attempts, degraded=policy.degraded(),
                           balance=imbalance.report(**current_app.config['IMBALANCE']))


@pages.get('/admin/audit')
def audit_page():
    identity('manager')
    kind = request.args.get('event', '')
    with connect() as db:
        kinds = [r[0] for r in db.execute(
            "SELECT DISTINCT json_extract(payload,'$.event') FROM decision_audit ORDER BY 1")]
        rows = [dict(json.loads(r['payload']), sequence=r['sequence']) for r in db.execute(
            '''SELECT sequence,payload FROM decision_audit WHERE ?='' OR json_extract(payload,'$.event')=?
               ORDER BY sequence DESC LIMIT ?''', (kind, kind, AUDIT_ROWS))]
    return render_template('staff/audit.html', active='audit', title='Audit log', rows=rows, kinds=kinds,
                           kind=kind, limit=AUDIT_ROWS)


@pages.app_context_processor
def staff_menu():
    """Menu entries of the signed-in staff role: page key, icon, label, address."""
    account = current_account()
    menu = {'agent': [('queue', 'ticket', 'Ticket queue', '/desk'), ('reviews', 'check', 'AI reviews', '/desk/reviews')],
            'technician': [('queue', 'ticket', 'My tickets', '/desk')],
            'manager': [('overview', 'home', 'Overview', '/desk'), ('approvals', 'check', 'Approvals', '/admin/approvals'),
                        ('articles', 'book', 'Knowledge base', '/admin/articles'),
                        ('setup', 'gear', 'Service setup', '/admin/setup'),
                        ('reports', 'chart', 'Ticket reports', '/admin/reports'),
                        ('monitoring', 'chart', 'Monitoring', '/monitoring'),
                        ('audit', 'lock', 'Audit log', '/admin/audit')]}
    return dict(staff_menu=menu.get(account['role'], []) if account else [])

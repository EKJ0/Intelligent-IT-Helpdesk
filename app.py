"""HelpWise AI: educational prototype, NOT a production IT support system.

Entry point and Flask routes. Start with `python app.py`.
"""
from datetime import timedelta
from pathlib import Path

import click
from dotenv import load_dotenv
from flask import Flask, current_app, jsonify, redirect, render_template, request, url_for

import approvals
import baseline
import feedback
import lifecycle
import staff_pages
import tickets
from signals import MASK
from smart.fallback import manual_handoff
from auth import current_account, identity, init_auth, payload
from config import ROOT, Settings
from db import connect, import_articles, init_db
from desk import desk, submit
from oversight import oversight
from smart import alerts, audit, imbalance, monitoring, policy, recovery, review
from smart.retrieval import Retriever


def create_app(settings=None, retriever=None):
    """Build the application. Tests pass their own settings and retriever."""
    if settings is None:
        load_dotenv(ROOT / '.env')
        settings = Settings.from_env()
    app = Flask(__name__)
    app.config.update(DATABASE=settings.database,
                      MONITOR_LIMITS=settings.monitor_limits,
                      ALERT_CONTACTS={alerts.ADMINISTRATOR: settings.admin_email,
                                      alerts.OWNER: settings.model_owner_email},
                      SIMILARITY_THRESHOLD=settings.similarity_threshold,
                      SPOT_CHECK_RATE=settings.spot_check_rate,
                      EXPORT_LIMIT=settings.export_limit,
                      HOST=settings.host, PORT=settings.port,
                      IMBALANCE=dict(min_sample=settings.imbalance_min_sample,
                                     window_days=settings.imbalance_window_days,
                                     max_excess=settings.imbalance_max_excess))
    app.config.update(SECRET_KEY=settings.secret_key, SESSION_COOKIE_NAME='helpwise_session',
                      SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
                      SESSION_COOKIE_SECURE=settings.https_only,
                      PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
                      SESSION_REFRESH_EACH_REQUEST=False)
    app.extensions['retriever'] = retriever or Retriever(settings.model_name)
    init_db(settings.database)
    audit.init_key(app)
    app.register_blueprint(desk)
    app.register_blueprint(oversight)
    app.register_blueprint(staff_pages.pages)
    init_auth(app)
    register_routes(app)

    @app.cli.command('verify-audit')
    @click.option('--checkpoint', help='Previously saved sequence:hash')
    def verify_audit(checkpoint):
        """Verify all decision audit records and print the current checkpoint.

        Reviewer decisions and their written reasons are compared with their records too.
        """
        try:
            with connect() as db:
                head = audit.check(db, checkpoint)['checkpoint']
        except audit.AuditError as exc:
            raise click.ClickException(str(exc)) from exc
        click.echo(head)

    @app.cli.command('init-db')
    def init_db_command():
        """Create missing tables and load the articles. Existing data is kept."""
        init_db(settings.database)
        click.echo(f'Database ready: {settings.database}')

    @app.cli.command('import-articles')
    @click.option('--source', type=click.Path(exists=True, dir_okay=False, path_type=Path),
                  default=ROOT / 'knowledge_base.json')
    def import_command(source):
        """Apply reviewed catalog changes to SQLite in one transaction."""
        try:
            with connect() as conn:
                conn.execute('BEGIN IMMEDIATE')
                count = import_articles(conn, source)
        except (ValueError, OSError) as exc:
            raise click.ClickException(str(exc)) from exc
        click.echo(f'{count} articles changed. Retrieval refreshes on next use.')

    @app.cli.command('label-ticket')
    @click.argument('ticket_id', type=int)
    @click.argument('target')
    def label_ticket(ticket_id, target):
        """Record an independently reviewed expected article ID or human."""
        with connect() as conn:
            if target != 'human':
                articles = conn.execute('SELECT * FROM articles WHERE approved=1')
                if not any(str(a['id']) == target and baseline.is_low_risk(a) for a in articles):
                    raise click.ClickException('Expected a low-risk approved article ID or human')
            if not conn.execute('UPDATE prediction_log SET label=? WHERE ticket_id=?',
                                (target, ticket_id)).rowcount:
                raise click.ClickException('No recorded decision for this ticket')
        click.echo(f'Label saved for ticket {ticket_id}')

    return app


def register_routes(app):
    app.add_url_rule('/', view_func=home, methods=['GET'])
    app.add_url_rule('/desk', view_func=desk_page, methods=['GET'])
    app.add_url_rule('/health', view_func=health, methods=['GET'])
    app.add_url_rule('/api/articles/rebuild', view_func=rebuild_articles, methods=['POST'])
    app.add_url_rule('/api/dashboard', view_func=dashboard, methods=['GET'])
    app.add_url_rule('/api/tickets', view_func=create_ticket, methods=['POST'])
    app.add_url_rule('/api/tickets/<int:ticket_id>/feedback', view_func=post_feedback,
                     methods=['POST'])
    app.add_url_rule('/api/demo/evaluate', view_func=evaluate_demo, methods=['POST'])
    app.add_url_rule('/api/monitoring/cycles', view_func=evaluate_tickets, methods=['POST'])
    app.add_url_rule('/api/monitoring/recover', view_func=recover, methods=['POST'])
    app.register_error_handler(
        tickets.TicketError, lambda exc: (jsonify(error=str(exc)), exc.status))


def home():
    account = current_account()
    view = request.args.get('view', 'home')
    if not account or account['role'] != 'requester':
        if view == 'history' or 'ticket' in request.args:
            return redirect(url_for('desk_page'))
        return render_template('index.html', view='home', requester=False)

    _, owner = identity('requester')
    with connect() as db:
        db.execute('BEGIN')
        if 'ticket' in request.args:
            tid = request.args.get('ticket', type=int)
            ticket = db.execute('''SELECT t.*, r.status AS review, c.name AS category
                FROM tickets t LEFT JOIN reviews r ON r.ticket_id=t.id
                LEFT JOIN categories c ON c.id=t.category_id
                WHERE t.id=? AND coalesce(t.requester_email,t.demo_owner)=? COLLATE NOCASE''',
                (tid if tid and 0 < tid < 2**63 else None, owner)).fetchone()
            if not ticket:
                return render_template('index.html', view='missing', requester=True), 404
            # Only show the exact approved version previously released to this requester.
            article = db.execute('''SELECT a.title,a.content,m.method,m.similarity
                FROM recommendations m LEFT JOIN articles a ON a.id=m.article_id
                AND a.version=m.article_version AND a.approved=1
                WHERE m.ticket_id=? AND m.article_id=?''', (tid, ticket['article_id'])).fetchone()
            questions = db.execute('''SELECT d.question,d.answer FROM review_decisions d
                JOIN reviews r ON r.id=d.review_id WHERE r.ticket_id=? AND d.question IS NOT NULL
                ORDER BY d.id''', (tid,)).fetchall()
            return render_template('index.html', view='detail', requester=True, t=ticket,
                                   article=article, questions=questions,
                                   events=lifecycle.history(db, tid))
        rows = db.execute('''SELECT t.id,t.subject,t.description,t.status,t.created_at,
            r.status AS review FROM tickets t LEFT JOIN reviews r ON r.ticket_id=t.id
            WHERE coalesce(t.requester_email,t.demo_owner)=? COLLATE NOCASE
            ORDER BY t.created_at DESC,t.id DESC''', (owner,)).fetchall()
    status = request.args.get('status')
    if view == 'history' and status in ('open', 'closed'):
        rows = [r for r in rows if (r['status'] == 'closed') == (status == 'closed')]
    return render_template('index.html', requester=True, rows=rows,
                           view=view if view in ('history', 'new') else 'home')


def desk_page():
    if not current_account():
        return redirect(url_for('auth.login_page'))
    if current_account()['role'] == 'requester':
        return home()
    return staff_pages.desk()


def health():
    return jsonify(status='ok', ai_recommendations_enabled=not policy.degraded())


def create_ticket():
    data = payload()
    if set(data) - {'description', 'previous_ticket'}:
        return submit()
    _, owner = identity('requester')
    ticket_id, description = tickets.create_ticket(data.get('description'), owner,
                                                   data.get('previous_ticket'))
    if not description.replace(MASK, '').strip():
        decision = manual_handoff('No issue text remains after redaction.')
    else:
        decision = policy.decide(current_app.extensions['retriever'], description,
                                 current_app.config['SIMILARITY_THRESHOLD'],
                                 tickets.incident_state(ticket_id),
                                 current_app.config['SPOT_CHECK_RATE'])
    article = tickets.apply_decision(ticket_id, decision, description)
    if decision['status'] == 'solution_suggested' and not article:
        return jsonify(ticket_id=ticket_id, status='escalated', article=None, similarity=None,
                       review='pending', notice='Article unavailable. Ticket escalated.'), 201
    return jsonify(ticket_id=ticket_id, status=decision['status'],
                   similarity=decision['similarity'], article=article,
                   review=None if article else 'pending', notice=decision['notice']), 201


def post_feedback(ticket_id):
    _, owner = identity('requester')
    return jsonify(feedback.submit(ticket_id, owner, payload()))


def rebuild_articles():
    identity('manager')
    try:
        count = current_app.extensions['retriever'].rebuild_index()
    except Exception:
        current_app.logger.exception('Article index rebuild failed')
        return jsonify(error='Could not rebuild the article index.'), 503
    return jsonify(indexed=count)


def dashboard():
    identity('manager')
    with connect() as conn:
        attempts = recovery.attempts(conn)
    return jsonify(degraded=policy.degraded(), ticket_counts=tickets.count_by_status(),
                   evaluation_type='Recorded benchmark and ticket snapshots',
                   oversight=dict(open_reviews=review.open_count(),
                                  pending_actions=approvals.pending_count()),
                   recoveries=attempts, limits=current_app.config['MONITOR_LIMITS'],
                   input_balance=imbalance.report(**current_app.config['IMBALANCE']),
                   **monitoring.dashboard_data())


def evaluate_demo():
    return evaluate_cycle('benchmark')


def evaluate_tickets():
    return evaluate_cycle('tickets')


def evaluate_cycle(source):
    identity('manager')
    cycle = monitoring.run_cycle(source)
    return jsonify(cycle=cycle, degraded=policy.degraded(), evaluation_periods=1)


def recover():
    _, actor = identity('manager')
    result = recovery.recover(current_app.extensions['retriever'],
                              current_app.config['SIMILARITY_THRESHOLD'], actor, payload())
    if result['recovered']:
        return jsonify(dict(result, degraded=False))
    return jsonify(dict(result, degraded=True, error='Recovery refused: ' + '; '.join(result['failures']))), 409


if __name__ == '__main__':
    helpwise = create_app()
    helpwise.run(debug=False, host=helpwise.config['HOST'], port=helpwise.config['PORT'])

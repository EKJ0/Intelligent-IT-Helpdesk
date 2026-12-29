"""HelpWise AI: educational prototype, NOT a production IT support system.

Entry point and Flask routes. Start with `python app.py`.
"""
import click
from dotenv import load_dotenv
from flask import Flask, current_app, jsonify, render_template, request

import tickets
from desk import desk, payload, submit
from auth import admin_required
from config import ROOT, Settings
from db import init_db
from smart import monitoring, policy, review
from smart.retrieval import Retriever


def create_app(settings=None, retriever=None):
    """Build the application. Tests pass their own settings and retriever."""
    if settings is None:
        load_dotenv(ROOT / '.env')
        settings = Settings.from_env()
    app = Flask(__name__)
    app.config.update(DATABASE=settings.database, ADMIN_TOKEN=settings.admin_token,
                      SIMILARITY_THRESHOLD=settings.similarity_threshold,
                      HOST=settings.host, PORT=settings.port)
    app.config['DESK_USERS'] = settings.desk_users
    app.extensions['retriever'] = retriever or Retriever(settings.model_name)
    init_db(settings.database)
    app.register_blueprint(desk)
    app.add_url_rule('/desk', 'desk_page', lambda: render_template('desk.html'))
    register_routes(app)

    @app.cli.command('init-db')
    def init_db_command():
        """Create missing tables and load the articles. Existing data is kept."""
        init_db(settings.database)
        click.echo(f'Database ready: {settings.database}')

    return app


def register_routes(app):
    app.add_url_rule('/', view_func=home, methods=['GET'])
    app.add_url_rule('/health', view_func=health, methods=['GET'])
    app.add_url_rule('/api/dashboard', view_func=dashboard, methods=['GET'])
    app.add_url_rule('/api/tickets', view_func=create_ticket, methods=['POST'])
    app.add_url_rule('/api/tickets/<int:ticket_id>/feedback', view_func=post_feedback,
                     methods=['POST'])
    app.add_url_rule('/api/demo/evaluate', view_func=evaluate_demo, methods=['POST'])
    app.add_url_rule('/api/demo/recover', view_func=recover_demo, methods=['POST'])
    app.register_error_handler(
        tickets.TicketError, lambda exc: (jsonify(error=str(exc)), exc.status))


def home():
    return render_template('index.html')


def health():
    return jsonify(status='ok', ai_recommendations_enabled=not policy.degraded())


def create_ticket():
    data = payload()
    if set(data) - {'description'}:
        return submit()
    description = tickets.validate_description(data.get('description', ''))
    decision = policy.decide(current_app.extensions['retriever'], description,
                             current_app.config['SIMILARITY_THRESHOLD'])
    ticket_id, article = tickets.create_ticket(
        description, decision['status'], decision['article_id'], decision['similarity'])
    return jsonify(ticket_id=ticket_id, status=decision['status'],
                   similarity=decision['similarity'], article=article,
                   notice=decision['notice']), 201


def post_feedback(ticket_id):
    data = payload()
    outcome = data.get('outcome')
    status = tickets.record_feedback(ticket_id, outcome)
    return jsonify(ticket_id=ticket_id, feedback=outcome, status=status)


def dashboard():
    return jsonify(degraded=policy.degraded(), ticket_counts=tickets.count_by_status(),
                   evaluation_type='synthetic class demo, not measured model quality',
                   **monitoring.dashboard_data())


@admin_required
def evaluate_demo():
    """Made-up time series for the class demonstration; NOT measured AI performance."""
    periods = monitoring.run_demo()
    return jsonify(message='Synthetic evaluation completed; incident recommendations safely '
                           'disabled pending admin review',
                   simulated=True, degraded=True, evaluation_periods=periods)


@admin_required
def recover_demo():
    review.recover_demo()
    return jsonify(degraded=False,
                   message='DEMO ONLY: admin recovery simulated; no real validation performed')


if __name__ == '__main__':
    helpwise = create_app()
    helpwise.run(debug=False, host=helpwise.config['HOST'], port=helpwise.config['PORT'])

"""Conventional ticket service. It owns all ticket changes and never loads the model."""
import signals
from db import connect, now

MIN_DESCRIPTION_LENGTH = 15


class TicketError(Exception):
    """A rejected request, with the HTTP status the route should return."""

    def __init__(self, message, status):
        super().__init__(message)
        self.status = status


def validate_description(value):
    description = value.strip() if isinstance(value, str) else ''
    if len(description) < MIN_DESCRIPTION_LENGTH:
        raise TicketError(
            f'Please describe the issue in at least {MIN_DESCRIPTION_LENGTH} characters.', 400)
    return description


def create_ticket(description, owner):
    """Commit a recoverable ticket and trigger before the slow model call."""
    description = signals.redact(validate_description(description))
    with connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        tid = conn.execute("""
            INSERT INTO tickets(description,status,demo_owner,created_at)
            VALUES (?,'escalated',?,?)
        """, (description, owner, now())).lastrowid
        safe_text = signals.record(conn, tid)
    return tid, safe_text


def apply_decision(ticket_id, decision):
    """Keep the initial handoff if the recommended article was withdrawn."""
    with connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        article = conn.execute("""SELECT id,title,content,category,approved,version,demo
                                  FROM articles WHERE id=? AND approved=1""",
                               (decision['article_id'],)).fetchone()
        if decision['status'] == 'solution_suggested' and not article:
            return None
        conn.execute("""
            UPDATE tickets SET category_id=(SELECT id FROM categories WHERE name=?),
                   status=?,article_id=?,similarity=? WHERE id=?
        """, (article['category'] if article else None, decision['status'],
              decision['article_id'], decision['similarity'], ticket_id))
    if article:
        return dict(article, approved=bool(article['approved']), demo=bool(article['demo']))
    return None


def record_feedback(ticket_id, outcome, owner):
    """Resolve or escalate the owner's AI demo ticket with a recommended solution."""
    if outcome not in ('helpful', 'failed'):
        raise TicketError("outcome must be 'helpful' or 'failed'", 400)
    with connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        ticket = conn.execute('SELECT status FROM tickets WHERE id=? AND demo_owner=?',
                              (ticket_id, owner)).fetchone()
        if not ticket:
            raise TicketError('Ticket not found', 404)
        if ticket['status'] != 'solution_suggested':
            raise TicketError('Only tickets with a recommended solution can receive '
                              'resolution feedback', 409)
        status = 'resolved' if outcome == 'helpful' else 'escalated'
        conn.execute('UPDATE tickets SET feedback=?,status=? WHERE id=?',
                     (outcome, status, ticket_id))
        signals.record(conn, ticket_id, outcome=outcome)
    return status


def count_by_status():
    with connect() as conn:
        return {r['status']: r['n'] for r in
                conn.execute('SELECT status,COUNT(*) n FROM tickets GROUP BY status')}

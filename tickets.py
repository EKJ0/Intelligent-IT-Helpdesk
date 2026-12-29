"""Conventional ticket service. It owns all ticket changes and never loads the model."""
import baseline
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
    # Only a queue name for staff and monitoring. The AI does not see it.
    queue = baseline.decide(description, [])['queue']
    with connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        tid = conn.execute("""
            INSERT INTO tickets(description,status,demo_owner,support_queue,created_at)
            VALUES (?,'escalated',?,?,?)
        """, (description, owner, queue, now())).lastrowid
        safe_text = signals.record(conn, tid)
    return tid, safe_text


def apply_decision(ticket_id, decision):
    """Keep the initial handoff if the recommended article was withdrawn."""
    with connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        article = conn.execute("""SELECT id,title,content,category,approved,version,demo
                                  FROM articles WHERE id=? AND approved=1""",
                               (decision['article_id'],)).fetchone()
        if decision['status'] == 'solution_suggested' and (
                not article or article['version'] != decision.get('article_version', article['version'])):
            return None
        changed = conn.execute("""
            UPDATE tickets SET category_id=(SELECT id FROM categories WHERE name=?),
                   status=?,article_id=?,similarity=?
            WHERE id=? AND status='escalated' AND requester_email IS NULL
        """, (article['category'] if article else None, decision['status'],
              decision['article_id'], decision['similarity'], ticket_id)).rowcount
        if not changed:
            return None  # Handed over to staff while the model was running
        if article:
            conn.execute('''INSERT INTO recommendations
                (ticket_id,article_id,article_version,method,similarity,created_at)
                VALUES (?,?,?,?,?,?)''',
                (ticket_id, article['id'], article['version'], decision.get('method', 'model'),
                 decision['similarity'], now()))
    if article:
        return dict(article, approved=bool(article['approved']), demo=bool(article['demo']))
    return None


def count_by_status():
    with connect() as conn:
        return {r['status']: r['n'] for r in
                conn.execute('SELECT status,COUNT(*) n FROM tickets GROUP BY status')}

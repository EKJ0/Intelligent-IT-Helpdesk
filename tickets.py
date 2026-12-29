"""Conventional ticket service. It owns all ticket changes and never loads the model."""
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


def create_ticket(description, status, article_id=None, similarity=None, owner=None):
    """Save an AI demo ticket and return its ID with the recommended article, if there is one."""
    with connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        article = conn.execute('''SELECT id,title,content,category,approved,version,demo
                                  FROM articles WHERE id=? AND approved=1''', (article_id,)).fetchone()
        if status == 'solution_suggested' and not article:
            status, article_id, similarity = 'escalated', None, None
        ticket_id = conn.execute(
            '''INSERT INTO tickets(description,category_id,status,article_id,similarity,demo_owner,created_at)
               VALUES (?,(SELECT id FROM categories WHERE name=?),?,?,?,?,?)''',
            (description, article['category'] if article else None, status,
             article_id, similarity, owner, now())).lastrowid
    if article:
        article = dict(article, approved=bool(article['approved']), demo=bool(article['demo']))
    return ticket_id, article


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
    return status


def count_by_status():
    with connect() as conn:
        return {r['status']: r['n'] for r in
                conn.execute('SELECT status,COUNT(*) n FROM tickets GROUP BY status')}

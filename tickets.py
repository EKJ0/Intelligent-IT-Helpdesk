"""Conventional ticket service. It owns all ticket changes and never loads the model."""
import baseline
import signals
import stakes
from db import connect, now
from smart import audit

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


def create_ticket(description, owner, previous_ticket=None):
    """Commit a recoverable ticket and trigger before the slow model call.

    `previous_ticket` is the ID of an own ticket about the same incident.
    """
    description = signals.redact(validate_description(description))
    # Only a queue name for staff and monitoring. The AI does not see it.
    queue = baseline.decide(description, [])['queue']
    with connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        previous = None
        if previous_ticket is not None:
            if type(previous_ticket) is int and 0 < previous_ticket < 2**63:
                previous = conn.execute("""SELECT * FROM tickets WHERE id=?
                    AND coalesce(requester_email,demo_owner)=? COLLATE NOCASE""",
                    (previous_ticket, owner)).fetchone()
            if not previous:
                raise TicketError('The earlier ticket was not found', 404)
        tid = conn.execute("""
            INSERT INTO tickets(description,status,demo_owner,support_queue,created_at)
            VALUES (?,'escalated',?,?,?)
        """, (description, owner, queue, now())).lastrowid
        safe_text = signals.record(conn, tid, follow_up_of=previous)
        # The ticket waits for a person from the start, so an error cannot skip the review.
        conn.execute("""INSERT INTO reviews(ticket_id,reasons,explanation,created_at)
            VALUES (?,'no_decision','No decision was completed for this ticket.',?)""", (tid, now()))
    return tid, safe_text


def incident_state(ticket_id):
    """Earlier feedback on the same incident. It is an input for the next decision."""
    with connect() as conn:
        return signals.ticket_incident(conn, ticket_id)


def show_article(conn, ticket_id, article, method, similarity):
    """Show an approved article to the requester and record exactly what was shown.

    An article that failed is refused until the incident is solved, also for a reviewer.
    """
    if article['id'] in signals.ticket_incident(conn, ticket_id)['failed_articles']:
        raise TicketError('This article already failed for the same unresolved incident', 409)
    conn.execute("""UPDATE tickets SET category_id=(SELECT id FROM categories WHERE name=?),
                    status='solution_suggested',article_id=?,similarity=? WHERE id=?""",
                 (article['category'], article['id'], similarity, ticket_id))
    conn.execute('''INSERT INTO recommendations
        (ticket_id,article_id,article_version,method,similarity,created_at) VALUES (?,?,?,?,?,?)''',
        (ticket_id, article['id'], article['version'], method, similarity, now()))


def apply_decision(ticket_id, decision, input_text=None):
    """Show the article, or fill in the waiting review. Return the article only if it is shown."""
    with connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        ticket = conn.execute('SELECT id,demo_owner,description FROM tickets WHERE id=?',
                              (ticket_id,)).fetchone()
        if not ticket or not ticket['demo_owner']:
            return None

        def finish(route, article=None):
            text = input_text if input_text is not None else signals.redact(ticket['description']).strip()
            audit.decision(conn, ticket, text, decision, article, route)
            if article:
                return dict(article, approved=bool(article['approved']), demo=bool(article['demo']))

        waiting = conn.execute("""SELECT 1 FROM tickets t JOIN reviews r ON r.ticket_id=t.id
            WHERE t.id=? AND t.status='escalated' AND t.requester_email IS NULL
            AND r.status='pending' AND r.reasons='no_decision'
            AND NOT EXISTS (SELECT 1 FROM review_decisions WHERE review_id=r.id)""", (ticket_id,)).fetchone()
        if not waiting:
            return finish('superseded')  # A person took over while the model was running
        # The initial route is a handoff unless every check below succeeds.
        m = decision.get('measurement', {})
        conn.execute("""INSERT INTO prediction_log
            (ticket_id,top_id,similarity,probability,model_version,latency_ms,created_at)
            VALUES (?,?,?,?,?,?,?)""", (ticket_id, m.get('top_id'), m.get('similarity'),
            m.get('probability'), m.get('model_version'), m.get('latency_ms'), now()))
        if decision['status'] != 'solution_suggested':
            review = decision['review']
            conn.execute("""UPDATE reviews SET reasons=:reasons,explanation=:explanation,article_id=:article_id,
                article_version=:article_version,method=:method,similarity=:similarity,
                confidence=:confidence,model_version=:model_version WHERE ticket_id=:ticket_id""",
                dict(review, reasons=','.join(review['reasons']), ticket_id=ticket_id))
            conn.execute('UPDATE tickets SET similarity=? WHERE id=?', (decision['similarity'], ticket_id))
            return finish('review')
        article = conn.execute("""SELECT id,title,content,category,approved,version,demo
                                  FROM articles WHERE id=? AND approved=1""",
                               (decision['article_id'],)).fetchone()
        if not article or article['version'] != decision['article_version']:
            return finish('catalog_changed')
        paused = conn.execute("SELECT value FROM settings WHERE key='degraded'").fetchone()[0] == '1'
        if paused and decision.get('method') == 'model':
            return finish('paused_during_call')
        # Check again here, so a mistake in the decision engine cannot show a risky article.
        action = 'show_low_risk_article' if baseline.is_low_risk(article) else 'show_other_article'
        if (not stakes.automatic(action) or article['id'] in
                signals.ticket_incident(conn, ticket_id)['failed_articles']):
            return finish('safety_block')
        conn.execute('DELETE FROM reviews WHERE ticket_id=?', (ticket_id,))
        show_article(conn, ticket_id, article, decision['method'], decision['similarity'])
        conn.execute('UPDATE prediction_log SET issued_id=? WHERE ticket_id=?',
                     (article['id'], ticket_id))
        return finish('issued', article)


def count_by_status():
    with connect() as conn:
        return {r['status']: r['n'] for r in
                conn.execute('SELECT status,COUNT(*) n FROM tickets GROUP BY status')}

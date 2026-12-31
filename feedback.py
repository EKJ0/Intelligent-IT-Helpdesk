"""Requester answers to a recommended article, and the action that follows (SR-13)."""
import signals
from db import connect, now
from lifecycle import event, identifier, notify, require
from smart import audit

OUTCOMES = {'helpful': 'The suggested article solved the problem.',
            'failed': 'The suggested article did not solve the problem.',
            'needs_human': 'The requester asked for help from a person.'}


def submit(ticket_id, owner, data):
    """Save one answer as an input event and act on it in the same transaction."""
    outcome, comment = data.get('outcome'), data.get('comment', '')
    require(isinstance(outcome, str) and outcome in OUTCOMES,
            "outcome must be 'helpful', 'failed' or 'needs_human'")
    require(isinstance(comment, str), 'Invalid comment')
    comment = signals.redact(comment.strip())
    with connect() as db:
        # The lock makes a second click wait, so it sees the first answer.
        db.execute('BEGIN IMMEDIATE')
        ticket = db.execute('''SELECT * FROM tickets WHERE id=?
            AND coalesce(requester_email,demo_owner)=? COLLATE NOCASE''', (identifier(ticket_id), owner)).fetchone()
        require(ticket, 'Ticket not found', 404)
        require(not db.execute('SELECT 1 FROM feedback WHERE ticket_id=?', (ticket_id,)).fetchone(),
                'Feedback for this ticket was already recorded', 409)
        desk = ticket['requester_email'] is not None
        if desk:
            allowed = ticket['article_id'] and ticket['status'] == 'open' and not ticket['technician_id']
        else:
            allowed = ticket['status'] == 'solution_suggested' or (
                ticket['status'] == 'escalated' and outcome == 'needs_human')
        require(allowed, 'Only tickets with a recommended solution can receive resolution feedback', 409)

        text = ' '.join([OUTCOMES[outcome], comment]).strip()
        entry = None
        if desk:
            action, status = (('closed', 'closed') if outcome == 'helpful' else ('kept_in_queue', 'open'))
            entry = event(db, ticket_id, owner, 'article feedback', text, 'open', status)
        else:
            action, status = (('resolved', 'resolved') if outcome == 'helpful' else ('handed_to_staff', 'open'))
        # Record the event first: a handover turns the demo ticket into a desk ticket.
        signals.record(db, ticket_id, history_id=entry, outcome=outcome)
        signal_id = db.execute('SELECT last_insert_rowid()').fetchone()[0]
        recommendation = db.execute('SELECT id,article_id,method FROM recommendations WHERE ticket_id=?', (ticket_id,)).fetchone()
        db.execute('''INSERT INTO feedback(ticket_id,recommendation_id,signal_id,outcome,comment,next_action)
                      VALUES (?,?,?,?,?,?)''',
                   (ticket_id, recommendation and recommendation['id'], signal_id, outcome, comment, action))
        if not desk and outcome != 'helpful':
            # Log the state before the handover withdraws an open review.
            review = db.execute('SELECT id,status FROM reviews WHERE ticket_id=?', (ticket_id,)).fetchone()
            audit.contest(db, ticket, outcome, recommendation and recommendation['article_id'],
                          recommendation and recommendation['method'], review)
        db.execute('UPDATE tickets SET feedback=?,status=? WHERE id=?', (outcome, status, ticket_id))
        if outcome == 'helpful':
            title = db.execute('SELECT title FROM articles WHERE id=?', (ticket['article_id'],)).fetchone()
            db.execute('UPDATE tickets SET solution_steps=?,resolved_at=? WHERE id=?',
                       (f"Article {ticket['article_id']}: {title['title'] if title else ''}", now(), ticket_id))
            if action == 'closed':
                notify(db, ticket_id, owner, 'Closed')
        elif action == 'handed_to_staff':
            hand_over(db, ticket, owner, text)
    return dict(ticket_id=ticket_id, feedback=outcome, status=status, next_action=action,
                support_queue=ticket['support_queue'])


def hand_over(db, ticket, owner, reason, author=None):
    """Move an AI demo ticket into the triage queue of the staff desk."""
    account = db.execute('SELECT name FROM accounts WHERE email=?', (owner,)).fetchone()
    db.execute('INSERT INTO requesters(email,name) VALUES (?,?) ON CONFLICT(email) DO NOTHING',
               (owner, account['name']))
    # The category came from the article that did not help, so staff classify again.
    db.execute("UPDATE tickets SET requester_email=?,name=?,category_id=NULL,status='open' WHERE id=?",
               (owner, account['name'], ticket['id']))
    db.execute("""UPDATE reviews SET status='withdrawn' WHERE ticket_id=?
                  AND status IN ('pending','waiting_for_requester')""", (ticket['id'],))
    event(db, ticket['id'], author or owner, 'handover', reason, ticket['status'], 'open')
    notify(db, ticket['id'], owner, 'A person from IT support will handle your request.')

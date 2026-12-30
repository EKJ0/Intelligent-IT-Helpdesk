"""Unit 10, Pattern 4: a signed-in person downloads the own data as JSON (SEC-05).

The account comes only from the session. There is no parameter that names another person.
"""
from datetime import datetime, timedelta, timezone

from flask import current_app

from db import connect, now
from lifecycle import require
from smart import audit

WINDOW = timedelta(hours=1)
STAFF = 'IT support'


def _log(db, account, outcome):
    db.execute('INSERT INTO export_requests(account_id,requested_at,outcome) VALUES (?,?,?)',
               (account['id'], now(), outcome))


def refuse_parameters(account, parameters):
    """A request that names something else is refused and logged, not quietly ignored."""
    if parameters:
        with connect() as db:
            _log(db, account, 'refused')
    require(not parameters, 'You can export only your own data. This address takes no parameters.', 403)


def export(account):
    """Return (data, None), or (None, seconds to wait) if the limit is reached."""
    with connect() as db:
        # The lock makes parallel requests count each other. It also gives one consistent state.
        db.execute('BEGIN IMMEDIATE')
        current = datetime.now(timezone.utc)
        recent = [r[0] for r in db.execute('''SELECT requested_at FROM export_requests
            WHERE account_id=? AND outcome='exported' AND requested_at>? ORDER BY requested_at DESC LIMIT ?''',
            (account['id'], (current - WINDOW).isoformat(), current_app.config['EXPORT_LIMIT']))]
        if len(recent) >= current_app.config['EXPORT_LIMIT']:
            _log(db, account, 'rate_limited')
            wait = datetime.fromisoformat(recent[-1]) + WINDOW - current
            return None, int(wait.total_seconds()) + 1
        data = collect(db, account)
        _log(db, account, 'exported')
        audit.export(db, account['email'], len(data['tickets']))
    return data, None


def collect(db, account):
    email = account['email']
    tickets = [dict(r) for r in db.execute('''SELECT t.id,t.created_at,t.status,t.subject,t.description,
        t.device_number,t.name,t.department,t.phone,c.name AS category,t.urgency,t.impact,t.priority,t.due_at,
        t.assigned_at,t.support_queue,t.cause,t.solution_steps,t.resolved_at
        FROM tickets t LEFT JOIN categories c ON c.id=t.category_id
        WHERE coalesce(t.requester_email,t.demo_owner)=? COLLATE NOCASE ORDER BY t.id''', (email,))]
    feedback, decisions = [], []
    for ticket in tickets:
        ticket['history'] = _history(db, ticket['id'], email)
        feedback += _feedback(db, ticket)
        decision = _ai_decision(db, ticket['id'])
        if decision:
            decisions.append(decision)
    return dict(format='helpwise-data-export', schema_version=1, exported_at=now(),
                profile=_profile(db, account), tickets=tickets, feedback=feedback, ai_decisions=decisions)


def _profile(db, account):
    contact = db.execute('SELECT name,department,phone FROM requesters WHERE email=?', (account['email'],)).fetchone()
    technician = db.execute('SELECT id,name,available FROM technicians WHERE email=? COLLATE NOCASE',
                            (account['email'],)).fetchone()
    skills = [r[0] for r in db.execute('''SELECT c.name FROM skills s JOIN categories c ON c.id=s.category_id
        WHERE s.technician_id=? ORDER BY c.name''', (technician['id'],))] if technician else []
    return dict(email=account['email'], name=account['name'], role=account['role'],
                contact=contact and dict(contact),
                technician=technician and dict(name=technician['name'], available=bool(technician['available']),
                                               skills=skills))


def _history(db, ticket_id, email):
    """Names and addresses of staff are data of other people, so they are left out."""
    result = []
    for row in db.execute('''SELECT h.id,h.created_at,h.author,h.type,h.text,h.old_status,h.new_status,a.file_name
            FROM history h LEFT JOIN attachments a ON a.history_entry_id=h.id
            WHERE h.ticket_id=? ORDER BY h.id''', (ticket_id,)):
        own = row['author'].casefold() == email.casefold()
        entry = dict(created_at=row['created_at'], author='you' if own else STAFF, type=row['type'],
                     text='Assigned to a technician' if row['type'] == 'assign' else row['text'],
                     old_status=row['old_status'], new_status=row['new_status'])
        if row['file_name']:
            entry['attachment'] = dict(file_name=row['file_name'],
                                       url=f"/api/desk/tickets/{ticket_id}/attachments/{row['id']}")
        result.append(entry)
    return result


def _feedback(db, ticket):
    """Answers to a suggested article, and answers to the solution of a technician."""
    article = [dict(r, about='article') for r in db.execute('''SELECT f.ticket_id,s.occurred_at AS created_at,
        f.outcome,f.comment,f.next_action,r.article_id FROM feedback f JOIN signals s ON s.id=f.signal_id
        LEFT JOIN recommendations r ON r.id=f.recommendation_id WHERE f.ticket_id=?''', (ticket['id'],))]
    solution = [dict(ticket_id=ticket['id'], created_at=h['created_at'], about='technician solution',
                     text=h['text']) for h in ticket['history'] if h['type'] == 'feedback']
    return article + solution


def _ai_decision(db, ticket_id):
    """What was suggested by the model or the rules, and what a person decided about it."""
    def one(sql):
        return db.execute(sql, (ticket_id,)).fetchone()
    shown = one('''SELECT r.article_id,r.article_version,a.title,r.method,r.similarity,r.created_at
                   FROM recommendations r LEFT JOIN articles a ON a.id=r.article_id WHERE r.ticket_id=?''')
    review = one('SELECT * FROM reviews WHERE ticket_id=?')
    prediction = one('SELECT * FROM prediction_log WHERE ticket_id=?')
    if not (shown or review or prediction):
        return None
    # A suggestion that no person has released must not reach the requester through the export.
    withheld = bool(review) and review['status'] not in ('approved', 'overridden')
    proposal = None
    if review and not withheld:
        proposal = dict(article_id=review['article_id'], similarity=review['similarity'],
                        confidence=review['confidence'], method=review['method'],
                        model_version=review['model_version'], explanation=review['explanation'])
    elif prediction and not review:
        proposal = dict(article_id=prediction['top_id'], similarity=prediction['similarity'],
                        confidence=prediction['probability'], method='model' if prediction['top_id'] else None,
                        model_version=prediction['model_version'], explanation=None)
    human = review and dict(
        status=review['status'], created_at=review['created_at'],
        routing_reasons=None if withheld else review['reasons'].split(','),
        decisions=[dict(r, written_reason_recorded=True) for r in db.execute(
            '''SELECT decision,created_at,article_id,question,answer FROM review_decisions
               WHERE review_id=? ORDER BY id''', (review['id'],))])
    return dict(ticket_id=ticket_id, shown_article=shown and dict(shown), proposal=proposal,
                proposal_withheld=withheld, human_review=human)

"""High-stakes actions (SR-15). A technician asks, and an administrator allows or rejects.

Nothing in HelpWise requests or runs these actions automatically.
"""
from db import connect, now
import stakes
from lifecycle import event, get, identifier, require, written_reason

ERASED = '[ERASED]'


def _account(db, ticket):
    return db.execute('SELECT id,role FROM accounts WHERE email=?', (ticket['requester_email'],)).fetchone()


def _unlock_account(db, ticket):
    account = _account(db, ticket)
    require(account and account['role'] == 'requester', 'The requester has no student or staff account', 409)
    db.execute('UPDATE accounts SET failed_logins=0,locked_until=NULL WHERE id=?', (account['id'],))


def _erase_ticket_text(db, ticket):
    tid = ticket['id']
    db.execute('PRAGMA secure_delete=ON')  # Also overwrite the old text in the database file
    db.execute('''UPDATE tickets SET description=?,subject=NULL,cause=NULL,
                  solution_steps=CASE WHEN solution_steps IS NULL THEN NULL ELSE ? END WHERE id=?''',
               (ERASED, ERASED, tid))
    db.execute('DELETE FROM attachments WHERE history_entry_id IN (SELECT id FROM history WHERE ticket_id=?)', (tid,))
    db.execute('UPDATE history SET text=? WHERE ticket_id=?', (ERASED, tid))
    db.execute('UPDATE outbox SET body=? WHERE ticket_id=?', (ERASED, tid))
    db.execute("UPDATE feedback SET comment='' WHERE ticket_id=?", (tid,))
    db.execute('''UPDATE review_decisions SET question=CASE WHEN question IS NULL THEN NULL ELSE ? END,
                  answer=CASE WHEN answer IS NULL THEN NULL ELSE ? END
                  WHERE review_id IN (SELECT id FROM reviews WHERE ticket_id=?)''', (ERASED, ERASED, tid))
    # The digest could still confirm a guessed text.
    db.execute('UPDATE signals SET incident_key=? WHERE ticket_id=?', (f'erased-{tid}', tid))


ACTIONS = {'unlock_account': ('Unlock the HelpWise account of the requester', _unlock_account),
           'erase_ticket_text': ('Erase all text and files of the ticket permanently', _erase_ticket_text)}


def request(actor, data):
    """Save a pending request. This never runs the action."""
    action = data.get('action')
    require(isinstance(action, str) and action in ACTIONS and not stakes.automatic(action), 'Unknown action')
    reason = written_reason(data)
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        ticket = get(db, actor, data.get('ticket_id'))  # Checks role access to this ticket
        if action == 'unlock_account':
            account = _account(db, ticket)
            require(account and account['role'] == 'requester',
                    'The requester has no student or staff account', 409)
        require(not db.execute("SELECT 1 FROM action_requests WHERE ticket_id=? AND action=? AND status='pending'",
                               (ticket['id'], action)).fetchone(), 'This action already waits for approval', 409)
        rid = db.execute('''INSERT INTO action_requests(ticket_id,action,requested_by,reason,requested_at)
                            VALUES (?,?,?,?,?)''', (ticket['id'], action, actor[1], reason, now())).lastrowid
    return dict(id=rid, ticket_id=ticket['id'], action=action, status='pending')


def decide(request_id, manager, decision, data):
    """Run or reject a pending action. This is the only place where an action is run."""
    require(decision in ('approve', 'reject'), 'Unknown decision', 404)
    reason = written_reason(data)
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT * FROM action_requests WHERE id=?', (identifier(request_id),)).fetchone()
        require(row, 'Request not found', 404)
        require(row['status'] == 'pending', 'This request was already decided', 409)
        require(row['requested_by'].casefold() != manager.casefold(), 'Another person must decide', 403)
        status = 'executed' if decision == 'approve' else 'rejected'
        # The table refuses this update without a second person and a reason, before anything runs.
        db.execute('UPDATE action_requests SET status=?,decided_by=?,decision_reason=?,decided_at=? WHERE id=?',
                   (status, manager, reason, now(), row['id']))
        ticket = db.execute('SELECT * FROM tickets WHERE id=?', (row['ticket_id'],)).fetchone()
        label, run = ACTIONS[row['action']]
        if decision == 'approve':
            run(db, ticket)
        event(db, ticket['id'], manager, 'action', f'{label}: {status}', ticket['status'], ticket['status'])
    return dict(id=row['id'], ticket_id=row['ticket_id'], action=row['action'], status=status)


def listing():
    with connect() as db:
        rows = db.execute("""SELECT a.*, CASE WHEN a.action='unlock_account' THEN t.requester_email END AS account
            FROM action_requests a JOIN tickets t ON t.id=a.ticket_id ORDER BY a.status<>'pending',a.id""")
        return [dict(r, label=ACTIONS[r['action']][0]) for r in rows]


def pending_count():
    with connect() as db:
        return db.execute("SELECT count(*) FROM action_requests WHERE status='pending'").fetchone()[0]

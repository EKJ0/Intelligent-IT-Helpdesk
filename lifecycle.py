"""Conventional ticket operations. Callers supply a transaction and verified identity."""
import base64
import binascii
import re
from collections import Counter
from datetime import date, datetime, timedelta
from statistics import median

import baseline
import signals
from db import now
from tickets import MIN_DESCRIPTION_LENGTH, TicketError


def require(condition, message, status=400):
    if not condition:
        raise TicketError(message, status)


def text(value):
    return isinstance(value, str) and bool(value.strip())


def email(value):
    return text(value) and re.fullmatch(
        r"[A-Za-z0-9_+%-]+(?:\.[A-Za-z0-9_+%-]+)*@(?:[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?\.)+[A-Za-z]{2,}", value)


def fields(data, *names):
    bad = [key for key in names if not text(data.get(key))]
    require(not bad, 'Required text: ' + ', '.join(bad))


def written_reason(data, name='reason'):
    """A real sentence, without secrets. Short answers like "ok" are rejected."""
    value = data.get(name)
    value = signals.redact(value.strip()) if isinstance(value, str) else ''
    require(10 <= len(value) <= 1000, f'Write a {name} with 10 to 1000 characters')
    return value


def identifier(value):
    require(type(value) is int and 0 < value < 2**63, 'Invalid ID')
    return value


def notify(db, ticket_id, recipient, body):
    db.execute('INSERT INTO outbox(ticket_id,recipient,body,created_at) VALUES (?,?,?,?)',
               (ticket_id, recipient, f'Ticket #{ticket_id}: {body}', now()))


def event(db, ticket_id, author, kind, message, old, new):
    return db.execute('''INSERT INTO history
        (ticket_id,author,created_at,type,text,old_status,new_status)
        VALUES (?,?,?,?,?,?,?)''', (ticket_id, author, now(), kind, message, old, new)).lastrowid


def register(db, data, account=None):
    """Save a support form. `account` is the email of the signed-in requester, if any."""
    optional = ('department', 'phone', 'subject', 'device_number')
    checks = {'name': text(data.get('name')), 'email': email(data.get('email')),
              'description': text(data.get('description')) and
              len(data['description'].strip()) >= MIN_DESCRIPTION_LENGTH}
    invalid = [key for key, valid in checks.items() if not valid]
    invalid.extend(k for k in data if k not in checks and
                   (k not in optional or not isinstance(data[k], str)))
    require(not invalid, 'Correct these fields: ' + ', '.join(invalid))
    data = dict(data, description=signals.redact(data['description']))
    if data.get('subject'):
        data['subject'] = signals.redact(data['subject'])
    values = {k: data.get(k) for k in optional}
    values.update(data, created_at=now())
    # The rule-based baseline only adds a hint. Staff still classify and close the ticket.
    articles = [dict(r) for r in db.execute(
        'SELECT id,version,category,title,content FROM articles WHERE approved=1')]
    # Only a signed-in owner's feedback counts. Otherwise a stranger could ask about it.
    if account and account.casefold() == data['email'].casefold():
        failed = signals.incident(db, account, signals.digest(data['description']))['failed_articles']
        articles = [a for a in articles if a['id'] not in failed]
    decision = baseline.decide(f"{values['subject'] or ''} {data['description']}", articles)
    article = next((a for a in articles if a['id'] == decision['article_id']), None)
    values.update(support_queue=decision['queue'], baseline_rule=decision['rule'],
                  article_id=decision['article_id'])
    db.execute('''INSERT INTO requesters(email,name,department,phone)
        VALUES (:email,:name,:department,:phone) ON CONFLICT(email) DO UPDATE SET
        name=excluded.name,department=excluded.department,phone=excluded.phone''', values)
    tid = db.execute('''INSERT INTO tickets
        (requester_email,name,department,phone,subject,device_number,description,status,created_at,
         support_queue,baseline_rule,article_id)
        VALUES (:email,:name,:department,:phone,:subject,:device_number,:description,'open',:created_at,
                :support_queue,:baseline_rule,:article_id)''',
        values).lastrowid
    if article:
        db.execute('''INSERT INTO recommendations(ticket_id,article_id,article_version,method,created_at)
            VALUES (?,?,?,'rules',?)''', (tid, article['id'], article['version'], values['created_at']))
    entry = event(db, tid, data['email'], 'created', data['description'], None, 'open')
    signals.record(db, tid, history_id=entry)
    try:
        notify(db, tid, data['email'], f"{values['created_at']} | {values['subject'] or ''} | open")
    except OSError:
        # UC-03 keeps the ticket ID available when the mail transport fails.
        import logging
        logging.getLogger(__name__).warning('Confirmation unavailable for ticket %s', tid)
    return dict(ticket_id=tid, created_at=values['created_at'], status='open',
                support_queue=decision['queue'], article=article)


SELECT = '''SELECT t.*, c.name AS category, tech.email AS technician_email
            FROM tickets t LEFT JOIN categories c ON c.id=t.category_id
            LEFT JOIN technicians tech ON tech.id=t.technician_id
            WHERE t.requester_email IS NOT NULL'''


def scope(actor):
    role, address = actor
    if role == 'requester':
        return ' AND t.requester_email=? COLLATE NOCASE', [address]
    if role == 'technician':
        return ' AND tech.email=?', [address]
    require(role == 'agent', 'Agent required', 403)
    return '', []


def search(db, actor, filters):
    clause, params = scope(actor)
    order = 't.created_at,t.id'
    for key, value in filters.items():
        if key == 'status' and actor[0] == 'requester' and value == 'open':
            clause += " AND t.status!='closed'"
        elif key in ('status', 'priority', 'technician_id', 'category_id', 'category',
                     'support_queue'):
            column = 'c.name' if key == 'category' else 't.' + key
            clause += f' AND {column}=?'
            params.append(value)
        elif key == 'keyword':
            clause += " AND instr(lower(coalesce(t.subject,'') || ' ' || t.description),lower(?))>0"
            params.append(value)
        elif key == 'queue' and value in ('triage', 'assignment'):
            clause += " AND t.status='open' AND t.technician_id IS NULL"
            if value == 'triage':
                clause += ' AND t.category_id IS NULL'
            else:
                clause += ' AND t.category_id IS NOT NULL'
                order = """CASE t.priority WHEN 'critical' THEN 1 WHEN 'high' THEN 2
                           WHEN 'medium' THEN 3 ELSE 4 END,t.due_at,t.id"""
        else:
            raise TicketError('Invalid filter: ' + key, 400)
    return [dict(r) for r in db.execute(SELECT + clause + ' ORDER BY ' + order, params)]


def get(db, actor, tid):
    clause, params = scope(actor)
    row = db.execute(SELECT + ' AND t.id=?' + clause, [identifier(tid), *params]).fetchone()
    require(row, 'Ticket not found', 404)
    return dict(row)


def history(db, tid):
    return [dict(r) for r in db.execute('''SELECT h.*,a.file_name FROM history h
        LEFT JOIN attachments a ON a.history_entry_id=h.id
        WHERE ticket_id=? ORDER BY h.id''', (tid,))]


def report(db, filters):
    """One row per conventional ticket created in the inclusive UTC period."""
    try:
        start, end = (date.fromisoformat(filters.get(key, '')) for key in ('start', 'end'))
    except ValueError:
        raise TicketError('Enter valid start and end dates', 400) from None
    require(start <= end, 'End date must be on or after start date')
    query = '''SELECT c.name AS category,t.created_at,t.due_at,t.resolved_at,
               EXISTS(SELECT 1 FROM history h WHERE h.ticket_id=t.id
                      AND h.old_status='resolved' AND h.new_status='open') AS reopened
               FROM tickets t LEFT JOIN categories c ON c.id=t.category_id
               WHERE t.requester_email IS NOT NULL AND substr(t.created_at,1,10) BETWEEN ? AND ?'''
    params = [start.isoformat(), end.isoformat()]
    if filters.get('category'):
        query += ' AND c.name=?'
        params.append(filters['category'])
    if tech := filters.get('technician_id'):
        require(tech.isdecimal() and len(tech) <= 19, 'Invalid technician')
        query += ' AND t.technician_id=?'
        params.append(identifier(int(tech)))

    counts = Counter()
    durations = []
    overdue = reopened = 0
    current = datetime.fromisoformat(now())
    for row in db.execute(query, params):
        counts[row['category']] += 1
        reopened += row['reopened']
        finish = current
        if row['resolved_at']:
            finish = datetime.fromisoformat(row['resolved_at'])
            durations.append((finish - datetime.fromisoformat(row['created_at'])).total_seconds())
        if row['due_at'] and finish > datetime.fromisoformat(row['due_at']):
            overdue += 1
    return dict(categories=[dict(category=name, count=n) for name, n in counts.items()],
                total=sum(counts.values()), overdue=overdue, reopened=reopened,
                median_hours=median(durations) / 3600 if durations else None)


def candidates(db, ticket):
    require(ticket['status'] == 'open' and ticket['category_id'] and not ticket['technician_id'],
            'Ticket is not awaiting assignment', 409)
    return [dict(r) for r in db.execute('''SELECT s.*, count(t.id) AS workload
        FROM technicians s JOIN skills k ON k.technician_id=s.id
        LEFT JOIN tickets t ON t.technician_id=s.id AND t.status NOT IN ('resolved','closed')
        WHERE s.available=1 AND k.category_id=? GROUP BY s.id ORDER BY workload,s.id''',
        (ticket['category_id'],))]


def classify(db, ticket, data):
    require(ticket['category_id'] is None, 'Already classified', 409)
    fields(data, 'category', 'urgency', 'impact')
    rule = db.execute('''SELECT r.* FROM priority_rules r JOIN categories c ON c.id=r.category_id
        WHERE c.name=? AND urgency=? AND impact=?''',
        (data['category'], data['urgency'], data['impact'])).fetchone()
    require(rule, 'Unknown category or missing urgency and impact rule')
    due = datetime.fromisoformat(ticket['created_at']) + timedelta(hours=rule['response_hours'])
    db.execute('''UPDATE tickets SET category_id=?, urgency=?, impact=?, priority=?, due_at=?
                  WHERE id=?''', (rule['category_id'], rule['urgency'], rule['impact'],
                                  rule['priority'], due.isoformat(), ticket['id']))
    return f"{data['category']} / {rule['urgency']} / {rule['impact']} / {rule['priority']}"


# Role and allowed source states. Ownership and assignment are checked by get().
ACTIONS = {
    'classify': ('agent', ('open',), 'open'),
    'assign': ('agent', ('open',), 'assigned'),
    'note': ('technician', ('assigned', 'open', 'in progress', 'waiting for reply'), 'in progress'),
    'question': ('technician', ('assigned', 'open', 'in progress'), 'waiting for reply'),
    'reply': ('requester', ('waiting for reply',), 'waiting for reply'),
    'resolve': ('technician', ('assigned', 'in progress', 'open'), 'resolved'),
    'feedback': ('requester', ('resolved',), 'closed'),
}


def change(db, actor, tid, action, data):
    require(action in ACTIONS, 'Unknown action', 404)
    role, allowed, target = ACTIONS[action]
    require(actor[0] == role, 'Action forbidden', 403)
    ticket = get(db, actor, tid)
    old = ticket['status']
    require(old in allowed, 'Action unavailable in this status', 409)
    owner = ticket['requester_email']
    if action == 'classify':
        message = classify(db, ticket, data)
    elif action == 'assign':
        tech_id = identifier(data.get('technician_id'))
        tech = next((t for t in candidates(db, ticket) if t['id'] == tech_id), None)
        require(tech, 'Unavailable or unsuitable technician')
        db.execute('UPDATE tickets SET assigned_at=?,technician_id=? WHERE id=?', (now(), tech_id, tid))
        message = tech['email']
        notify(db, tid, message, 'Assigned to you')
    elif action in ('note', 'question', 'reply'):
        fields(data, 'text')
        message = data['text']
        if action == 'question':
            notify(db, tid, owner, message)
        if action == 'note' and old == 'waiting for reply':
            last = db.execute('SELECT type FROM history WHERE ticket_id=? ORDER BY id DESC LIMIT 1',
                              (tid,)).fetchone()
            require(last and last['type'] == 'reply', 'Awaiting requester reply', 409)
    elif action == 'resolve':
        fields(data, 'cause', 'solution_steps')
        message = data['cause'] + '\n' + data['solution_steps']
        db.execute('UPDATE tickets SET cause=?,solution_steps=?,resolved_at=? WHERE id=?',
                   (data['cause'], data['solution_steps'], now(), tid))
        notify(db, tid, owner, data['solution_steps'] + ' Please confirm whether this solved the issue.')
    else:
        outcome = data.get('outcome')
        require(outcome in ('solved', 'not solved'), 'Expected solved or not solved')
        comment = data.get('comment', '')
        require(isinstance(comment, str), 'Invalid comment')
        comment = signals.redact(comment)
        message = outcome + ' ' + comment
        if outcome == 'solved':
            notify(db, tid, owner, 'Closed')
        else:
            target = 'open'
            db.execute('UPDATE tickets SET resolved_at=NULL,cause=NULL,solution_steps=NULL WHERE id=?', (tid,))
            notify(db, tid, ticket['technician_email'], 'Reopened: ' + comment)
    db.execute('UPDATE tickets SET status=? WHERE id=?', (target, tid))
    entry = event(db, tid, actor[1], action, message, old, target)
    if action == 'feedback':
        signals.record(db, tid, history_id=entry, outcome=outcome)
    if 'attachment' in data:
        file = data['attachment']
        require(action == 'reply' and isinstance(file, dict), 'Expected a reply attachment')
        fields(file, 'file_name', 'content')
        try:
            raw = base64.b64decode(file['content'], validate=True)
        except (ValueError, binascii.Error):
            raise TicketError('Invalid base64 attachment', 400) from None
        db.execute('INSERT INTO attachments VALUES (?,?,?)', (entry, file['file_name'], raw))
    return get(db, actor, tid)

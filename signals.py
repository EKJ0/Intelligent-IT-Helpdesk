"""SR-01 input acquisition. No model or network calls."""
import hashlib
import re

from db import now

MASK = '[REDACTED]'
# A labelled value can contain spaces, punctuation or several credentials.
# Sacrifice the rest of that line rather than guessing where the value ends.
_LABEL = re.compile(
    r"""(?ix)
    \b(?:my[ \t]+)?(?:pass(?:word|wd|phrase|code)|pwd|credentials?|username|
         (?:access|refresh|auth|session|id|bearer)?[ _-]?token|
         (?:x[ _-]?)?api[ _-]?key|(?:client[ _-]?)?secret|authorization|cookie|
         private[ _-]?key|one[ _-]?time[ _-]?code|recovery[ _-]?code|otp)
    \b["']?[ \t]*(?:[:=]+|\b(?:is|are)\b)[ \t]*(?:\r?\n[ \t]*)?[^\r\n]+"""
)
_INLINE = re.compile(
    r'(?i)\b(?:bearer|basic)\s+[a-z0-9._~+/=-]+'
    r'|\b(?:user|login|pin)\s*[:=]\s*[^\r\n]+'
    r'|\b(?:access[ _-]?token|api[ _-]?key|password|passwd|pwd|token|credentials?)'
    r'[ \t]+(?=[^\s]*[\d!@#$%&*+_=-])[^\s]+'
    r'|\b(?:gh[pousr]_|github_pat_|sk-|xox[baprs]-)[a-z0-9_-]{8,}'
    r'|\beyJ[\w-]+\.[\w-]+\.[\w-]+'
)
_BLOCK = re.compile(
    r'-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)'
    r'|\b[a-z][a-z0-9+.-]*://[^\s/?#@]+@[^\s]+',
    re.DOTALL | re.IGNORECASE,
)


def redact(value):
    """Mask common secret formats before persistence or text processing."""
    value = _BLOCK.sub(MASK, value)
    return _INLINE.sub(MASK, _LABEL.sub(MASK, value))


def digest(description):
    """Same text, ignoring case and spaces, gives the same incident key."""
    return hashlib.sha256(' '.join(redact(description).casefold().split()).encode()).hexdigest()


def incident_key(db, ticket):
    """The key saved at submission, so a follow-up ticket stays in its incident."""
    row = db.execute("""SELECT incident_key FROM signals
        WHERE ticket_id=? AND event_type='ticket_submitted'""", (ticket['id'],)).fetchone()
    return row[0] if row else digest(ticket['description'])


def incident(db, owner, key):
    """What earlier feedback of this person says about an incident.

    A solution that worked ends the incident. After that, no article is excluded any more,
    but `failures` still counts everything that failed before.
    """
    state = dict(failed_articles=[], human_requested=False, failures=0)
    for row in db.execute("""SELECT s.event_type,s.article_id FROM signals s JOIN tickets t ON t.id=s.ticket_id
            WHERE s.incident_key=? AND coalesce(t.requester_email,t.demo_owner)=? COLLATE NOCASE
            ORDER BY s.id""", (key, owner)):
        if row['event_type'] == 'solution_helpful':
            state.update(failed_articles=[], human_requested=False)
        elif row['event_type'] == 'human_requested':
            state['human_requested'] = True
        elif row['event_type'] == 'solution_failed':
            state['failures'] += 1
            if row['article_id'] and row['article_id'] not in state['failed_articles']:
                state['failed_articles'].append(row['article_id'])
    return state


def ticket_incident(db, ticket_id):
    """The incident state of a saved ticket."""
    ticket = db.execute('SELECT * FROM tickets WHERE id=?', (ticket_id,)).fetchone()
    return incident(db, ticket['requester_email'] or ticket['demo_owner'], incident_key(db, ticket))


def record(db, ticket_id, *, history_id=None, outcome=None, follow_up_of=None):
    """Append one observed event in the transaction that accepted it.

    Source and ownership come from the stored ticket, never from client metadata.
    Only the sanitized description is returned for retrieval.
    `follow_up_of` is an earlier ticket of the same person about the same incident.
    """
    ticket = db.execute('SELECT * FROM tickets WHERE id=?', (ticket_id,)).fetchone()
    desk = ticket['requester_email'] is not None
    source = 'desk' if desk else 'ai_demo'
    owner = ticket['requester_email'] if desk else ticket['demo_owner']
    description = redact(ticket['description']).strip()
    if not owner or not description:
        raise ValueError('A signal requires an owner and description')
    key = incident_key(db, follow_up_of or ticket)
    repeats, failures = db.execute("""
        SELECT count(CASE WHEN s.event_type='ticket_submitted' AND s.ticket_id<>?
                          THEN 1 END),
               count(CASE WHEN s.event_type='solution_failed' THEN 1 END)
        FROM signals s JOIN tickets t ON t.id=s.ticket_id
        WHERE s.source=? AND s.incident_key=?
          AND coalesce(t.requester_email,t.demo_owner)=? COLLATE NOCASE
    """, (ticket_id, source, key, owner)).fetchone()
    event = {None: 'ticket_submitted', 'failed': 'solution_failed',
             'not solved': 'solution_failed', 'helpful': 'solution_helpful',
             'solved': 'solution_helpful', 'needs_human': 'human_requested'}[outcome]
    # These two answers concern the technician's fix, not the recommended article.
    article_id = None if outcome in ('solved', 'not solved') else ticket['article_id']
    timestamp = ticket['created_at'] if outcome is None else now()
    db.execute("""
        INSERT INTO signals(source,event_type,occurred_at,ticket_id,history_id,article_id,
                            incident_key,description_length,repeated_incident_count,
                            previous_failed_solutions)
        VALUES (?,?,?,?,?,?,?,?,?,?)
    """, (source, event, timestamp, ticket_id, history_id,
          article_id, key, len(description), repeats, failures))
    return description

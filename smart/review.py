"""Human review queue (SR-04) and the demo recovery. Reviewers are helpdesk technicians."""
from db import connect, now
from feedback import hand_over
from lifecycle import identifier, notify, require, written_reason
from signals import redact, ticket_incident
from smart.policy import set_degraded
from tickets import show_article

OPEN = ('pending', 'waiting_for_requester')
DECISIONS = {'approve': 'approved', 'override': 'overridden',
             'request_information': 'waiting_for_requester'}


def queue(show_closed=False):
    """Oldest ticket first."""
    with connect() as db:
        rows = db.execute(f'''SELECT r.id,r.ticket_id,r.status,r.reasons,r.article_id,r.similarity,
            r.created_at,t.description,t.support_queue FROM reviews r JOIN tickets t ON t.id=r.ticket_id
            WHERE r.status {'NOT ' if show_closed else ''}IN (?,?) ORDER BY r.created_at,r.id''', OPEN)
        return [dict(r, reasons=r['reasons'].split(',')) for r in rows]


def _get(db, review_id):
    row = db.execute('''SELECT r.*,t.description,t.support_queue,t.demo_owner FROM reviews r
        JOIN tickets t ON t.id=r.ticket_id WHERE r.id=?''', (identifier(review_id),)).fetchone()
    require(row, 'Review not found', 404)
    return row


def _article(db, article_id):
    row = db.execute('''SELECT id,version,category,title,content FROM articles
                        WHERE id=? AND approved=1''', (article_id,)).fetchone()
    return dict(row) if row else None


def detail(review_id):
    """Everything a reviewer needs, without contact details."""
    with connect() as db:
        review = dict(_get(db, review_id))
        del review['demo_owner']
        article = _article(db, review['article_id'])
        failed = ticket_incident(db, review['ticket_id'])['failed_articles']
        changed = bool(article) and article['version'] != review['article_version']
        return dict(review, reasons=review['reasons'].split(','), article=article,
                    failed_articles=failed, article_changed=changed or bool(review['article_id'] and not article),
                    decisions=[dict(r) for r in db.execute(
                        'SELECT * FROM review_decisions WHERE review_id=? ORDER BY id', (review['id'],))],
                    choices=[dict(r) for r in db.execute(
                        'SELECT id,title FROM articles WHERE approved=1 ORDER BY id') if r['id'] not in failed])


def decide(review_id, reviewer, decision, data):
    """Save the decision with its reason and carry it out, all or nothing."""
    require(decision in DECISIONS, 'Unknown decision', 404)
    reason = written_reason(data)
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        review = _get(db, review_id)
        require(review['status'] == 'pending', 'This review is not waiting for a decision', 409)
        ticket = db.execute('SELECT * FROM tickets WHERE id=?', (review['ticket_id'],)).fetchone()
        article = question = None
        if decision == 'approve':
            article = _article(db, review['article_id'])
            require(article and article['version'] == review['article_version'],
                    'There is no unchanged approved article to approve', 409)
        elif decision == 'override' and data.get('article_id') is not None:
            article = _article(db, identifier(data['article_id']))
            require(article, 'Choose an approved article')
            require(article['id'] != review['article_id'] or article['version'] != review['article_version'],
                    'Use approve for the suggested article')
        elif decision == 'request_information':
            question = written_reason(data, 'question')
        db.execute('''INSERT INTO review_decisions(review_id,reviewer,decision,reason,article_id,question,created_at)
                      VALUES (?,?,?,?,?,?,?)''', (review['id'], reviewer, decision, reason,
                                                article and article['id'], question, now()))
        db.execute('UPDATE reviews SET status=? WHERE id=?', (DECISIONS[decision], review['id']))
        owner = ticket['demo_owner']
        if question:
            notify(db, ticket['id'], owner, question)
        elif article:
            approved = decision == 'approve'
            show_article(db, ticket['id'], article, review['method'] if approved else 'human',
                         review['similarity'] if approved and review['method'] == 'model' else None)
            notify(db, ticket['id'], owner, 'A technician checked your request: ' + article['title'])
        else:
            hand_over(db, ticket, owner, 'A technician checked the request and passed it to the helpdesk.',
                      author=reviewer)
    return detail(review_id)


def answer(ticket_id, owner, data):
    """The requester answers a question. The review then waits for a person again."""
    require(isinstance(data.get('answer'), str) and data['answer'].strip(), 'Required text: answer')
    text = redact(data['answer'].strip())
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        review = db.execute('''SELECT r.* FROM reviews r JOIN tickets t ON t.id=r.ticket_id
            WHERE t.id=? AND t.demo_owner=?''', (ticket_id, owner)).fetchone()
        require(review, 'Ticket not found', 404)
        require(review['status'] == 'waiting_for_requester', 'No question is waiting for an answer', 409)
        db.execute('''UPDATE review_decisions SET answer=? WHERE id=(
            SELECT max(id) FROM review_decisions WHERE review_id=?)''', (text, review['id']))
        db.execute("UPDATE reviews SET status='pending' WHERE id=?", (review['id'],))
    return dict(ticket_id=ticket_id, review='pending')


def requester_view(ticket_id, owner):
    """State of an own AI ticket. A held article is not mentioned."""
    with connect() as db:
        ticket = db.execute('SELECT * FROM tickets WHERE id=? AND demo_owner=?', (ticket_id, owner)).fetchone()
        require(ticket, 'Ticket not found', 404)
        review = db.execute('SELECT id,status FROM reviews WHERE ticket_id=?', (ticket_id,)).fetchone()
        waiting = review and review['status'] == 'waiting_for_requester'
        question = db.execute('SELECT question FROM review_decisions WHERE review_id=? ORDER BY id DESC LIMIT 1',
                              (review['id'],)).fetchone()['question'] if waiting else None
        shown = ticket['article_id'] if ticket['status'] == 'solution_suggested' else None
        return dict(ticket_id=ticket_id, status=ticket['status'], review=review and review['status'],
                    question=question, article=_article(db, shown))


def open_count():
    with connect() as db:
        return db.execute('SELECT count(*) FROM reviews WHERE status IN (?,?)', OPEN).fetchone()[0]


def recover_demo():
    """Classroom simulation: a real recovery must also require passing measures (SR-11)."""
    set_degraded(False)
    with connect() as conn:
        conn.execute('UPDATE alerts SET acknowledged=1')

"""Five connected feedback cycles for one incident of one synthetic person.

Run from the repository root:

    python -m scripts.feedback_cycles                # offline, always the same result
    python -m scripts.feedback_cycles --real-model   # with the pretrained model

It uses the real routes and rules with a temporary database, and never opens helpwise.db.
The offline run replaces the model with a word count. It shows the program logic, not AI quality.
"""
import argparse
import sys
import tempfile
from pathlib import Path

from app import create_app
from auth import save_account
from config import Settings
from db import connect
from smart.retrieval import Retriever

PASSWORD = 'synthetic-cycle-password'
SAM, DESK, TECH, BOSS = (f'{name}@example.test' for name in ('sam', 'agent', 'tech', 'manager'))
ISSUE = ('VPN disconnects repeatedly. The connection is stable, I can restart the approved '
         'VPN client, and the university VPN profile is current.')
AGAIN = 'The same VPN trouble is back and it still drops me out of the network.'


def check(condition, message):
    if not condition:
        raise RuntimeError('Unexpected result: ' + message)


def clients(app):
    """Synthetic accounts, signed in through the real route."""
    result = {}
    with app.app_context():
        for email, role in ((SAM, 'requester'), (DESK, 'agent'), (TECH, 'technician'), (BOSS, 'manager')):
            save_account(email, 'Synthetic Person', role, PASSWORD)
    for email in (SAM, DESK, TECH, BOSS):
        client = app.test_client()
        reply = client.post('/api/auth/login', json={'email': email, 'password': PASSWORD})
        check(reply.status_code == 200, 'sign-in')
        client.environ_base['HTTP_X_CSRF_TOKEN'] = reply.json['csrf_token']
        result[email] = client
    return result


def run(app):
    """Return one record for each cycle. Everything in it is read from the database."""
    people = clients(app)
    cycles = []

    def send(person, path, /, **data):
        reply = people[person].post(path, json=data)
        check(reply.status_code in (200, 201), f'{path}: {reply.json}')
        return reply.json

    def decide(**data):
        """Submit a ticket and read which decision was saved for it."""
        reply = send(SAM, '/api/tickets', **data)
        tid = reply['ticket_id']
        with connect(app.config['DATABASE']) as db:
            ticket = db.execute('SELECT * FROM tickets WHERE id=?', (tid,)).fetchone()
            review = db.execute('SELECT * FROM reviews WHERE ticket_id=?', (tid,)).fetchone()
        with app.app_context():
            from tickets import incident_state
            state = incident_state(tid)
        cycles.append(dict(
            ticket=tid, excluded=state['failed_articles'], failures=state['failures'],
            decision='held for review' if review else 'shown directly', status_after_decision=ticket['status'],
            suggested=review['article_id'] if review else ticket['article_id'],
            reasons=review['reasons'].split(',') if review else []))
        return tid, review and review['id']

    def finish(tid, person=None):
        with connect(app.config['DATABASE']) as db:
            ticket = db.execute('SELECT * FROM tickets WHERE id=?', (tid,)).fetchone()
            event = db.execute('SELECT event_type,article_id FROM signals WHERE ticket_id=? ORDER BY id DESC',
                               (tid,)).fetchone()
        cycles[-1].update(person=person, shown=ticket['article_id'], feedback=event['event_type'],
                          final_status=ticket['status'])

    # 1. The article works.
    tid, _ = decide(description=ISSUE)
    send(SAM, f'/api/tickets/{tid}/feedback', outcome='helpful')
    finish(tid)

    # 2. The problem returns. The same article is allowed, but fails this time.
    tid, _ = decide(description=ISSUE)
    send(SAM, f'/api/tickets/{tid}/feedback', outcome='failed')
    finish(tid)
    first_failed = tid

    # 3. The failed article is left out, and a technician releases another one. It fails as well.
    tid, review = decide(description=AGAIN, previous_ticket=first_failed)
    check(review, 'a suggestion after a failure must wait for a person')
    other = cycles[-1]['suggested']
    if other:
        send(DESK, f'/api/reviews/{review}/approve', reason='Next best article for this incident.')
    else:
        send(DESK, f'/api/reviews/{review}/override', reason='Next best article for this incident.', article_id=8)
    send(SAM, f'/api/tickets/{tid}/feedback', outcome='failed')
    finish(tid, 'helpdesk released an article')

    # 4. Both articles are left out. A technician takes over and solves the incident.
    tid, review = decide(description=AGAIN, previous_ticket=tid)
    check(review, 'a suggestion after two failures must wait for a person')
    send(DESK, f'/api/reviews/{review}/override', reason='Two articles failed, a technician is needed.')
    rule = dict(category='VPN', urgency='high', impact='one person')
    send(BOSS, '/api/desk/rules', **rule, priority='high', response_hours=4)
    technician = send(BOSS, '/api/desk/technicians', email=TECH, name='Synthetic Technician',
                      skills=['VPN'], available=True)['id']
    desk = f'/api/desk/tickets/{tid}'
    send(DESK, desk + '/classify', **rule)
    send(DESK, desk + '/assign', technician_id=technician)
    send(TECH, desk + '/resolve', cause='Damaged VPN profile', solution_steps='Installed a new profile')
    send(SAM, desk + '/feedback', outcome='solved')
    finish(tid, 'technician solved the ticket')

    # 5. The incident is solved, so no article is excluded. Earlier failures still require a person.
    tid, review = decide(description=ISSUE, previous_ticket=tid)
    check(review, 'earlier failures must still lead to a review')
    send(SAM, f'/api/tickets/{tid}/feedback', outcome='needs_human')
    finish(tid, 'requester asked for a person')
    return cycles


def verify(cycles):
    """Stop with an error if a later decision ignored earlier feedback."""
    first, second, third, fourth, fifth = cycles
    check(first['decision'] == second['decision'] == 'shown directly', 'cycles 1 and 2 show an article')
    check(first['shown'] == second['shown'] == 1, 'success keeps the article available')
    check(first['final_status'] == 'resolved', 'cycle 1 is resolved')
    check(third['excluded'] == [1] and third['suggested'] != 1 and third['shown'] != 1, 'article 1 is excluded')
    check(fourth['excluded'] == [1, third['shown']], 'both articles are excluded')
    check(fourth['suggested'] not in fourth['excluded'], 'no failed article is suggested')
    check(fourth['final_status'] == 'closed', 'the technician closes cycle 4')
    check(fifth['excluded'] == [] and fifth['suggested'] == 1, 'the solved incident lifts the exclusion')
    check('contested' in fifth['reasons'], 'earlier failures still count')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--real-model', action='store_true', help='use the pretrained model')
    real = parser.parse_args().real_model
    with tempfile.TemporaryDirectory() as folder:
        # No random spot checks, so every run takes the same way.
        settings = Settings(database=Path(folder) / 'cycles.db', spot_check_rate=0)
        retriever = Retriever(settings.model_name, timeout_seconds=300)
        if not real:
            from scripts.stand_in_model import WordCountModel
            model = WordCountModel()
            retriever.load_model = lambda: model
        cycles = run(create_app(settings, retriever))
    print('Model:', settings.model_name if real else 'word count stand-in (no AI)')
    for number, c in enumerate(cycles, 1):
        print(f"\nCycle {number}, ticket {c['ticket']}")
        print(f"  Input:    {c['failures']} earlier failures, excluded articles: {c['excluded'] or 'none'}")
        print(f"  Decision: article {c['suggested'] or 'none'}, {c['decision']}"
              + (f" ({', '.join(c['reasons'])})" if c['reasons'] else ''))
        if c['person']:
            print(f"  Person:   {c['person']}")
        print(f"  Feedback: {c['feedback']}")
        print(f"  Ticket:   {c['status_after_decision']}, then {c['final_status']}")
    verify(cycles)
    print('\nAll cycles used the feedback of the earlier ones.')


if __name__ == '__main__':
    sys.exit(main())

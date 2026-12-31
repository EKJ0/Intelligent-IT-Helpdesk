"""Connected SISE demonstration. All writes use application services."""
import argparse
import json
import os
import tempfile
from pathlib import Path

from app import create_app
from auth import save_account
from config import MONITOR_LIMITS, Settings
from db import connect
from evaluation.run import MODEL, REVISION, pinned_snapshot
from scripts.alarm_scenario import RecordedModel, VPN
from scripts.feedback_cycles import BOSS, DESK, PASSWORD, SAM, check, clients
from smart.adapter import RetrievalResult
from smart.retrieval import Retriever

# Two descriptions from evaluation/test.tsv and three controlled outage probes.
FOLLOW_UP = "I'm connected to the VPN and can't reach the campus portal."
PROBES = (
    "The seminar room projector is flashing purple.",
    "The lecture hall screen stays blank during presentations.",
    "The classroom display is flickering every minute.",
)


class FaultSwitch:
    """Inject only an unavailable adapter. Never supply a score, label or alarm."""

    def __init__(self, adapter):
        self.adapter = adapter
        self.calls = 0
        self.outage = False

    def rebuild_index(self):
        if self.outage:
            return 0
        return self.adapter.rebuild_index()

    def retrieve(self, description, exclude=()):
        self.calls += 1
        if self.outage:
            return RetrievalResult(None, None, None, 'Injected outage', 'sise-outage', 0, 'unavailable')
        return self.adapter.retrieve(description, exclude=exclude)


def live_adapter(folder):
    folder, _ = pinned_snapshot(folder)
    import torch
    torch.set_num_threads(1)
    adapter = Retriever(str(folder), timeout_seconds=30)
    adapter.load_model().to('cpu')
    adapter.model_version = f'{MODEL}@{REVISION}'
    return adapter


def post(client, path, status=200, **data):
    reply = client.post(path, json=data)
    check(reply.status_code == status, f'{path} returned {reply.status_code}: {reply.json}')
    return reply.json


def run(folder, *, replay=False, model_dir=None, say=print):
    """Use a new directory for every run. Never reuse the development database."""
    if os.environ.get('HELPWISE_AUDIT_KEY_FILE'):
        raise RuntimeError('Unset HELPWISE_AUDIT_KEY_FILE for an isolated presentation key.')
    folder.mkdir(parents=True, exist_ok=False)
    mode = 'REPLAY of recorded MiniLM matches (no inference)' if replay else f'LIVE {MODEL}@{REVISION}'
    say(mode)
    model = FaultSwitch(RecordedModel() if replay else live_adapter(model_dir))
    settings = Settings(database=folder / 'demo.db', spot_check_rate=0,
                        monitor_limits=dict(MONITOR_LIMITS, escalation_rate=0.80, p95_ms=5000))
    app = create_app(settings, model)
    users = clients(app)
    requester, agent, manager = users[SAM], users[DESK], users[BOSS]

    def ticket(text, **data):
        return post(requester, '/api/tickets', 201, description=text, **data)

    def answer(t, outcome):
        return post(requester, f"/api/tickets/{t['ticket_id']}/feedback", outcome=outcome)

    def vpn(method):
        calls = model.calls
        t = ticket(VPN)
        with connect(settings.database) as db:
            row = db.execute('SELECT method,article_id,similarity FROM recommendations WHERE ticket_id=?',
                             (t['ticket_id'],)).fetchone()
        check(row and row['method'] == method and row['article_id'] == 1, f'expected VPN via {method}')
        check(model.calls - calls == int(method == 'model'), 'unexpected adapter call count')
        check((row['similarity'] is None) == (method == 'rules'), 'score provenance')
        say(f"  Ticket {t['ticket_id']} | {t['article']['title']} | {method} | similarity {row['similarity']}")
        return t

    say(f'1. Normal request: {VPN}')
    first = vpn('model')
    check(answer(first, 'helpful')['status'] == 'resolved', 'helpful article resolves the demo')
    say('  Scripted feedback: helpful -> resolved.')

    say('2. Same issue returns. This time the suggested fix fails.')
    second = vpn('model')
    check(answer(second, 'failed')['next_action'] == 'handed_to_staff', 'handover')
    say('  Scripted feedback: failed -> open desk ticket. Article 1 excluded for this incident.')

    say(f'3. Linked follow-up: {FOLLOW_UP}')
    third = ticket(FOLLOW_UP, previous_ticket=second['ticket_id'])
    check(third['article'] is None and third['status'] == 'escalated', 'withhold suggestion')
    review = next(r for r in agent.get('/api/reviews').json if r['ticket_id'] == third['ticket_id'])
    path = f"/api/reviews/{review['id']}"
    detail = agent.get(path).json
    check(detail['failed_articles'] == [1] and detail['article_id'] == 8
          and detail['reasons'] == ['contested'], 'review evidence')
    reason = 'VPN is connected now. Article 8 addresses internal portal reachability.'
    post(requester, path + '/approve', 403, reason=reason)
    decided = post(agent, path + '/approve', reason=reason)
    check(decided['status'] == 'approved' and decided['decisions'][0]['reason'] == reason, 'reasoned review')
    check(requester.get(f"/api/tickets/{third['ticket_id']}").json['article']['id'] == 8, 'review release')
    check(answer(third, 'helpful')['status'] == 'resolved', 'reviewed article outcome')
    say(f"  Excluded {detail['failed_articles']}, held article 8 ({detail['similarity']:.3f}, "
        f"{', '.join(detail['reasons'])}). Requester approval 403.")
    say('  Authorized agent approved with reason. Scripted feedback: helpful -> resolved.')
    head = post(manager, '/api/audit/verify')
    check(head['verified'] and head['linked_reviews'] == 1, 'linked review checkpoint')
    checkpoint = folder / 'review.checkpoint'
    checkpoint.write_text(head['checkpoint'], encoding='ascii')

    say('4. INJECTED outage: three unsupported display issues. Real ticket measurements.')
    model.outage = True
    for i, text in enumerate(PROBES, 1):
        check(ticket(text)['status'] == 'escalated', 'outage probe should be held')
        if i == 1:
            continue
        snapshot = post(manager, '/api/monitoring/cycles')
        cycle = snapshot['cycle']
        count = cycle['counts']['escalations']
        total = cycle['counts']['total']
        rate = cycle['metrics']['escalation_rate']
        limit = cycle['limits']['escalation_rate']
        say(f"  {count}/{total} = {rate:.2%}, limit {limit:.0%}, alarms {cycle['alarms']}")
        check((count, total) == (i + 2, i + 3) and rate == count / total, 'computed escalation rate')
        check(snapshot['degraded'] == (i == 3) and cycle['alarms'] == (
            ['escalation_rate'] if i == 3 else []), 'strict alarm boundary')

    alert, = manager.get('/api/dashboard').json['alerts']
    check(alert['recipient'] == BOSS and alert['status'] == 'new'
          and alert['cycle_id'] == cycle['id'], 'admin alert bound to cycle')
    say(f"  Inbox: {alert['recipient_role']} {alert['recipient']} | {alert['status']}.")
    # Use another owner so Sam's failure history cannot independently force review.
    robin = 'robin@example.test'
    with app.app_context():
        save_account(robin, 'Synthetic Robin', 'requester', PASSWORD)
    requester = login(app, robin)
    say('5. Paused service. Robin submits the same VPN text. Zero retrieval calls.')
    fallback = vpn('rules')
    check(answer(fallback, 'helpful')['status'] == 'resolved', 'rules feedback')

    say('6. Recovery gates. No manual switch or database edits.')
    recovery = '/api/monitoring/recover'
    reason = 'Reviewed the display incidents and checked service availability.'
    post(agent, recovery, 403, reason=reason)
    blocked = post(manager, recovery, 409, reason=reason)
    say('  Agent 403. Administrator 409: ' + blocked['error'])
    post(manager, f"/api/alerts/{alert['id']}/acknowledge", reason=reason)
    refused = post(manager, recovery, 409, reason=reason)
    check(refused['degraded'] and not refused['recovered'], 'failed health check must keep pause')
    say('  Acknowledged, outage still injected. Recovery refused: ' + refused['failures'][0])
    model.outage = False
    passed = post(manager, recovery, reason='Retrieval restored. Recheck all held-out cases before release.')
    check(passed['recovered'] and not passed['degraded'] and passed['cycle']['counts']['total'] == 46,
          'controlled recovery')
    check(manager.get('/api/dashboard').json['alerts'][0]['status'] == 'resolved', 'alert resolution')
    say('  Injection removed. All 46 cases checked. Alert resolved. Semantic mode restored.')
    vpn('model')

    say('7. Reopen SQLite with a new Flask instance and verify against the earlier checkpoint.')
    restarted = create_app(settings)
    verified = post(login(restarted, BOSS), '/api/audit/verify',
                    checkpoint=checkpoint.read_text(encoding='ascii'))
    check(verified['verified'] and verified['records'] > head['records']
          and verified['linked_reviews'] == 1, 'persistent decision history')
    with connect(settings.database) as db:
        events = [json.loads(row['payload'])['event'] for row in
                  db.execute('SELECT payload FROM decision_audit ORDER BY sequence')]
    check(events.count('mode_change') == 2 and 'contest' in events and 'review' in events,
          'audit covers contest, review, pause and recovery')
    say(f"  Verified {verified['records']} events, {verified['linked_reviews']} linked review.")
    say('  ' + ' -> '.join(events))
    report = dict(mode=mode, limits=settings.monitor_limits, events=events, audit=verified,
                  cycles=manager.get('/api/dashboard').json['evaluations'])
    (folder / 'report.json').write_text(json.dumps(report, indent=2, allow_nan=False), encoding='utf-8')
    say(f'PASS | evidence: {folder.resolve()}')
    return report


def login(app, email):
    browser = app.test_client()
    session = post(browser, '/api/auth/login', email=email, password=PASSWORD)
    browser.environ_base['HTTP_X_CSRF_TOKEN'] = session['csrf_token']
    return browser


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--replay', action='store_true', help='rehearse with recorded matches, no live inference')
    mode.add_argument('--model-dir', type=Path, help='offline pinned MiniLM snapshot')
    parser.add_argument('--output', type=Path, help='new evidence directory, must not exist')
    args = parser.parse_args()
    folder = args.output or Path(tempfile.mkdtemp(prefix='sise-')) / 'evidence'
    run(folder, replay=args.replay, model_dir=args.model_dir)


if __name__ == '__main__':
    main()

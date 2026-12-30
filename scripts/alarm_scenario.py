"""From a computed alarm to the fallback and back, with synthetic requests.

Run from the repository root:

    python -m scripts.alarm_scenario

No measure is made up. The requests are the labelled benchmark cases, and the model answers are
the recorded answers of the pretrained model to exactly these texts (evaluation/results.json).
Everything else is the real application with a temporary database. The model is not loaded, so
only the measured time (p95) says nothing about the real model.
"""
import json
import logging
import sys
import tempfile
from pathlib import Path

from app import create_app
from auth import save_account
from config import MONITOR_LIMITS, ROOT, Settings
from db import connect
from evaluation.run import read_cases
from signals import redact
from smart.adapter import RetrievalResult

PASSWORD = 'synthetic-alarm-password'
SAM, BOSS, OWNER = 'sam@example.test', 'manager@example.test', 'owner@example.test'
VPN = "The VPN disconnects whenever I've been online a few minutes."
# The live engine is more cautious than the benchmark, for which the default limits were chosen.
# It shows few articles and no wrong one, so this scenario accepts less recall and more handoffs.
LIMITS = dict(MONITOR_LIMITS, recall=0.30, escalation_rate=0.80)


class RecordedModel:
    """Answers with the recorded match of the pretrained model."""

    def __init__(self):
        data = json.loads((ROOT / 'evaluation/results.json').read_text(encoding='utf-8'))
        self.version = data['calibration']['model_version']
        self.answers = {redact(r['description']).strip(): r
                        for r in data['predictions'] + data['calibration_predictions']}
        self.calls, self.offline = 0, False

    def rebuild_index(self):
        if self.offline:
            raise OSError('Model offline')
        return len(self.answers)

    def retrieve(self, description, exclude=()):
        self.calls += 1
        row = self.answers.get(description)
        if self.offline or not row or row['top'] in exclude:
            return RetrievalResult(None, None, None, 'No recorded answer.', self.version, 0., 'unavailable')
        return RetrievalResult(row['top'], row['similarity'], None, 'Recorded answer.', self.version, 0., None, 1)


def cases(name):
    articles = json.loads((ROOT / 'knowledge_base.json').read_text(encoding='utf-8'))
    return [(text, expected or 'human') for text, _, expected in
            read_cases(ROOT / f'evaluation/{name}.tsv', [a for a in articles if a['approved']], set())]


def check(condition, message):
    if not condition:
        raise RuntimeError('Unexpected result: ' + message)


def run(app, say=print):
    """`app` must use a RecordedModel, LIMITS and no spot checks."""
    model = app.extensions['retriever']
    people = {}
    for email, role in ((SAM, 'requester'), (BOSS, 'manager'), (OWNER, 'manager')):
        with app.app_context():
            save_account(email, 'Synthetic Person', role, PASSWORD)
        people[email] = app.test_client()
        reply = people[email].post('/api/auth/login', json={'email': email, 'password': PASSWORD})
        people[email].environ_base['HTTP_X_CSRF_TOKEN'] = reply.json['csrf_token']

    def post(person, path, status=200, **data):
        reply = people[person].post(path, json=data)
        check(reply.status_code == status, f'{path}: {reply.status_code} {reply.json}')
        return reply.json

    def submit(requests):
        """Send requests as tickets and store the independent labels of the benchmark."""
        for text, label in requests:
            tid = post(SAM, '/api/tickets', 201, description=text)['ticket_id']
            with connect(app.config['DATABASE']) as db:
                db.execute('UPDATE prediction_log SET label=? WHERE ticket_id=?', (str(label), tid))

    def measure():
        cycle = post(BOSS, '/api/monitoring/cycles')['cycle']
        for name, value in cycle['metrics'].items():
            if name != 'p95_ms':  # Different on every computer
                say(f"    {name:16}{'not enough data' if value is None else format(value, '.3f'):>16}"
                    f"   limit {cycle['limits'][name]:g}{'   ALARM' if name in cycle['alarms'] else ''}")
        return cycle

    say('1. Normal requests: 46 labelled test cases')
    normal = cases('test')
    submit(normal)
    before = measure()
    check(not before['alarms'], 'normal requests cause no alarm')

    say('2. The requests change: 46 vague, unsupported or sensitive cases')
    hard = [c for c in normal + cases('calibration') if c[1] == 'human']
    submit((hard * 2)[:46])
    after = measure()
    check('psi' in after['alarms'], 'the change crosses the PSI limit')

    dashboard = people[BOSS].get('/api/dashboard').json
    for alert in dashboard['alerts']:
        say(f"3. Alert {alert['id']} for the {alert['recipient_role']} ({alert['recipient']}): {alert['status']}")
    check(dashboard['degraded'] and dashboard['alerts'], 'the alarm pauses the AI and is stored')

    calls = model.calls
    ticket = post(SAM, '/api/tickets', 201, description=VPN)
    check(ticket['article']['id'] == 1 and ticket['similarity'] is None, 'the rules answer')
    check(model.calls == calls, 'the model is not called')
    say(f"4. New request: article {ticket['article']['id']}, {ticket['notice']}")

    reason = 'Checked the requests of this cycle.'
    path = '/api/monitoring/recover'
    say('5. Recovery without acknowledged alerts: ' + post(BOSS, path, 409, reason=reason)['error'])
    first, *others = [a['id'] for a in dashboard['alerts']]
    post(BOSS, f'/api/alerts/{first}/escalate', reason='The other role should look at this.')
    post(OWNER, f'/api/alerts/{first}/acknowledge', reason=reason)
    for number in others:
        post(BOSS, f'/api/alerts/{number}/acknowledge', reason=reason)
    say('6. One alert is escalated, and all are acknowledged')

    model.offline = True
    refused = post(BOSS, path, 409, reason=reason)
    check(refused['degraded'], 'a failed check keeps the AI off')
    say('7. Recovery while the model is offline: refused, ' + refused['failures'][0])
    model.offline = False
    passed = post(BOSS, path, reason=reason)
    check(passed['recovered'], 'the check passes')
    say('8. Recovery with the working model: all checks passed')

    ticket = post(SAM, '/api/tickets', 201, description=VPN)
    check(ticket['similarity'] is not None and model.calls > calls, 'the model answers again')
    say(f"9. New request: article {ticket['article']['id']}, similarity {ticket['similarity']:.2f}")
    return dict(before=before, after=after, refused=refused, passed=passed)


def main():
    logging.getLogger('smart.policy').setLevel(logging.ERROR)  # The offline step fails on purpose
    with tempfile.TemporaryDirectory() as folder:
        settings = Settings(database=Path(folder) / 'alarm.db', spot_check_rate=0, monitor_limits=dict(LIMITS))
        run(create_app(settings, RecordedModel()))


if __name__ == '__main__':
    sys.exit(main())

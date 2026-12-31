"""Controlled return to AI recommendations (SR-11).

An administrator asks for it with a reason. The current decision engine then has to pass
the labelled held-out cases. There is no other way to switch the AI on again.
"""
import json

from config import ROOT
from db import connect, now
from evaluation.run import read_cases
from lifecycle import require, written_reason
from smart import alerts, audit, monitoring, policy
from smart.retrieval import approved_articles

CASES = ROOT / 'evaluation/test.tsv'
# ECE is missing without a calibration for the model and catalog. If it exists, it has to pass.
REQUIRED = ('fpr', 'recall', 'escalation_rate', 'psi', 'p95_ms')


def check_rows(retriever, threshold):
    """Decide all cases with the model, without tickets and without showing anything."""
    try:
        retriever.rebuild_index()  # Loads the model, so loading does not count as answer time
    except Exception:
        policy.log.warning('Recovery check could not load the model', exc_info=True)
    try:
        cases = read_cases(CASES, approved_articles(), set())
    except ValueError:
        require(False, 'The recovery cases do not match the approved articles', 409)
    rows = []
    for text, _, expected in cases:
        decision = policy.assess(retriever, text, threshold)
        measured = decision['measurement']
        rows.append(dict(label=expected or 'human', issued_id=decision['article_id'],
                         top_id=measured.get('top_id'), probability=measured.get('probability'),
                         similarity=measured.get('similarity'), latency_ms=measured.get('latency_ms'),
                         model_version=measured.get('model_version')))
    return rows


def failures(cycle, unanswered):
    """Reasons against a recovery, in plain words. An empty list means that all checks passed."""
    result = [f'The model did not answer {unanswered} cases'] if unanswered else []
    for name in cycle['alarms']:
        kind = 'below the minimum' if name == 'recall' else 'above the maximum'
        result.append(f"{name} is {cycle['metrics'][name]:.3f}, {kind} of {cycle['limits'][name]:g}")
    result.extend(f'{name} could not be measured' for name in REQUIRED if cycle['metrics'][name] is None)
    return result


def recover(retriever, threshold, actor, data):
    """Run the check and switch the AI on only if everything passed. Return the stored result."""
    reason = written_reason(data)

    def ready(db):
        require(db.execute("SELECT value FROM settings WHERE key='degraded'").fetchone()[0] == '1',
                'AI recommendations are already on', 409)
        require(not alerts.waiting(db), 'Acknowledge all alerts first', 409)
        return db.execute('SELECT max(id) FROM alerts').fetchone()[0]

    with connect() as db:
        last_alert = ready(db)
    rows = check_rows(retriever, threshold)
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        require(ready(db) == last_alert, 'A new alert arrived during the check', 409)
        cycle = monitoring.save_cycle(db, 'recovery', rows, dict(
            threshold=threshold, models=sorted({r['model_version'] for r in rows if r['model_version']})))
        failed = failures(cycle, sum(r['top_id'] is None for r in rows))
        db.execute('''INSERT INTO recoveries(cycle_id,requested_by,reason,approved,failures,created_at)
                      VALUES (?,?,?,?,?,?)''',
                   (cycle['id'], actor, reason, int(not failed), json.dumps(failed), now()))
        if not failed:
            db.execute("UPDATE settings SET value='0' WHERE key='degraded'")
            alerts.resolve_all(db, actor, reason)
        audit.mode(db, cycle, 'fallback', 'fallback' if failed else 'ai', actor)
    return dict(recovered=not failed, failures=failed, cycle=cycle)


def attempts(db):
    return [dict(r, approved=bool(r['approved']), failures=json.loads(r['failures']))
            for r in db.execute('SELECT * FROM recoveries ORDER BY id DESC LIMIT 10')]

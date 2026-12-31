"""Manager-triggered snapshots of held-out predictions or recent application decisions."""
import hashlib
import json
import logging
from collections import Counter

from flask import current_app

from config import ROOT
from db import connect, now
from smart import alerts, audit
from smart.measures import calculate, histogram, metric_alarms
from tickets import TicketError

log = logging.getLogger(__name__)

WINDOW = 46


def replay(data):
    for prediction, elapsed in zip(data['predictions'], data['held_out_latency_ms'], strict=True):
        target = prediction['target']
        if target in ('ambiguous', 'review', 'outside'):
            label = 'human'
        elif target.isdigit() and int(target) > 0:
            label = int(target)
        else:
            raise ValueError('Unknown benchmark target')
        yield dict(label=label, issued_id=prediction['semantic'], top_id=prediction['top'],
                   probability=prediction['probability'], similarity=prediction['similarity'],
                   latency_ms=elapsed)


def recent(conn):
    """Newest decisions. After a recovery, decisions from before it do not count again."""
    rows = conn.execute("""SELECT p.*, f.outcome, f.next_action FROM prediction_log p
        LEFT JOIN feedback f ON p.ticket_id=f.ticket_id
        WHERE p.created_at > coalesce((SELECT max(created_at) FROM recoveries WHERE approved=1),'')
        ORDER BY p.ticket_id DESC LIMIT ?""", (WINDOW,))
    for record in rows:
        row = dict(record)
        if row['label'] and row['label'].isdigit():
            row['label'] = int(row['label'])
        yield row


def evidence():
    """Recorded benchmark. A damaged file is refused, so no cycle is calculated from a part of it."""
    try:
        raw = (ROOT / 'evaluation/results.json').read_bytes()
        data = json.loads(raw)
        calculate(list(replay(data)), histogram(r['similarity'] for r in data['calibration_predictions']))
        data['calibration']['model_version'], data['calibration']['threshold']
    except (OSError, ValueError, LookupError, TypeError, AttributeError):
        log.warning('The benchmark file cannot be used', exc_info=True)
        raise TicketError('The benchmark file is missing or damaged. Nothing was measured.', 503) from None
    return data, hashlib.sha256(raw).hexdigest()


def save_cycle(conn, source, rows, context):
    """Calculate and store one cycle in the caller's transaction."""
    data, digest = evidence()
    reference = histogram(r['similarity'] for r in data['calibration_predictions'])
    limits = current_app.config['MONITOR_LIMITS']
    report = calculate(rows, reference)
    alarms = metric_alarms(report['metrics'], limits)
    report.update(limits=limits, alarms=alarms, context=context, benchmark_sha256=digest)
    timestamp = now()
    cycle = conn.execute("""INSERT INTO monitoring_cycles(created_at,source,report,alarm)
        VALUES (?,?,?,?)""", (timestamp, source, json.dumps(report, allow_nan=False),
                               int(bool(alarms)))).lastrowid
    return dict(id=cycle, created_at=timestamp, source=source, alarm=int(bool(alarms)), **report)


def run_cycle(source):
    """Measure one cycle. An alarm pauses the AI and writes the alerts in the same transaction."""
    data, _ = evidence()
    with connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        if source == 'benchmark':
            rows = list(replay(data))
            context = dict(model=data['calibration']['model_version'],
                           threshold=data['calibration']['threshold'])
        elif source == 'tickets':
            rows = list(recent(conn))
            outcomes = Counter(r['outcome'] or 'missing' for r in rows if r['issued_id'] is not None)
            context = dict(ticket_ids=[r['ticket_id'] for r in rows], outcomes=dict(outcomes),
                           models=dict(Counter(r['model_version'] or 'unavailable' for r in rows)))
        else:
            raise ValueError('Unknown monitoring source')
        cycle = save_cycle(conn, source, rows, context)
        if cycle['alarms']:
            alerts.raise_alerts(conn, cycle['id'], source, cycle['alarms'], cycle['metrics'], cycle['limits'])
            changed = conn.execute("UPDATE settings SET value='1' WHERE key='degraded' AND value='0'")
            audit.mode(conn, cycle, 'ai' if changed.rowcount else 'fallback', 'fallback')
        return cycle


def dashboard_data():
    with connect() as conn:
        cycles = []
        for row in conn.execute('SELECT * FROM monitoring_cycles ORDER BY id'):
            cycle = dict(row)
            cycle.update(json.loads(cycle.pop('report')))
            cycles.append(cycle)
        return dict(evaluations=cycles, alerts=alerts.inbox(conn))

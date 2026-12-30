"""Manager-triggered snapshots of held-out predictions or recent application decisions."""
import hashlib
import json
from collections import Counter

from flask import current_app

from config import ROOT
from db import connect, now
from smart.measures import calculate, histogram, metric_alarms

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
    rows = conn.execute("""SELECT p.*, f.outcome, f.next_action FROM prediction_log p
        LEFT JOIN feedback f ON p.ticket_id=f.ticket_id
        ORDER BY p.ticket_id DESC LIMIT ?""", (WINDOW,))
    for record in rows:
        row = dict(record)
        if row['label'] and row['label'].isdigit():
            row['label'] = int(row['label'])
        yield row


def run_cycle(source):
    raw = (ROOT / 'evaluation/results.json').read_bytes()
    data = json.loads(raw)
    reference = histogram(r['similarity'] for r in data['calibration_predictions'])
    limits = current_app.config['MONITOR_LIMITS']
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
        report = calculate(rows, reference)
        alarms = metric_alarms(report['metrics'], limits)
        report.update(limits=limits, alarms=alarms, context=context,
                      benchmark_sha256=hashlib.sha256(raw).hexdigest())
        timestamp = now()
        cycle = conn.execute("""INSERT INTO monitoring_cycles(created_at,source,report,alarm)
            VALUES (?,?,?,?)""", (timestamp, source, json.dumps(report, allow_nan=False),
                                   int(bool(alarms)))).lastrowid
        if alarms:
            detail = f'Cycle {cycle} ({source}): ' + ', '.join(alarms)
            conn.execute('INSERT INTO alerts(detail,created_at) VALUES (?,?)', (detail, timestamp))
            conn.execute("UPDATE settings SET value='1' WHERE key='degraded'")
        return dict(id=cycle, created_at=timestamp, source=source, alarm=int(bool(alarms)), **report)


def dashboard_data():
    with connect() as conn:
        cycles = []
        for row in conn.execute('SELECT * FROM monitoring_cycles ORDER BY id'):
            cycle = dict(row)
            cycle.update(json.loads(cycle.pop('report')))
            cycles.append(cycle)
        return dict(evaluations=cycles, alerts=[dict(r) for r in
                    conn.execute('SELECT * FROM alerts ORDER BY id DESC')])

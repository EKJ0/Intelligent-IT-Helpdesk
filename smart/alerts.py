"""Alert inbox for administrators (SR-10). An alert stays open until a passed recovery."""
from flask import current_app

from db import connect, now
from smart import audit
from lifecycle import identifier, require, written_reason

ADMINISTRATOR, OWNER = 'IT administrator', 'model owner'
# Who can act on a measure: operation of the service, or quality of the model.
RESPONSIBLE = dict(fpr=OWNER, recall=OWNER, ece=OWNER, psi=OWNER,
                   escalation_rate=ADMINISTRATOR, p95_ms=ADMINISTRATOR)


def _log(db, alert_id, actor, action, reason):
    audit.alert(db, alert_id, actor, action)
    db.execute('INSERT INTO alert_events(alert_id,actor,action,reason,created_at) VALUES (?,?,?,?,?)',
               (alert_id, actor, action, reason, now()))


def raise_alerts(db, cycle, source, alarms, metrics, limits):
    """Write one alert for each responsible role, in the transaction that stores the cycle."""
    for role in (OWNER, ADMINISTRATOR):
        measures = [name for name in alarms if RESPONSIBLE[name] == role]
        if not measures:
            continue
        values = ', '.join(f"{name} {metrics[name]:.3f} ({'minimum' if name == 'recall' else 'maximum'} "
                           f'{limits[name]:g})' for name in measures)
        db.execute('''INSERT INTO alerts(detail,created_at,cycle_id,measures,recipient_role,recipient)
                      VALUES (?,?,?,?,?,?)''',
                   (f'Cycle {cycle} ({source}): {values}. AI recommendations are paused.', now(), cycle,
                    ','.join(measures), role, current_app.config['ALERT_CONTACTS'][role]))


def inbox(db):
    """Open alerts first, newest first."""
    result = []
    for row in db.execute('''SELECT id,detail,created_at,cycle_id,measures,recipient_role,recipient,status
                             FROM alerts ORDER BY status='resolved',id DESC''').fetchall():
        events = db.execute('SELECT actor,action,reason,created_at FROM alert_events WHERE alert_id=? ORDER BY id',
                            (row['id'],))
        result.append(dict(row, measures=(row['measures'] or '').split(','), events=[dict(e) for e in events]))
    return result


def act(alert_id, actor, action, data):
    """Acknowledge an alert, or escalate it to the other responsible role."""
    require(action in ('acknowledge', 'escalate'), 'Unknown action', 404)
    reason = written_reason(data)
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        alert = db.execute('SELECT * FROM alerts WHERE id=?', (identifier(alert_id),)).fetchone()
        require(alert, 'Alert not found', 404)
        require(alert['status'] in ('new', 'acknowledged', 'escalated'), 'This alert is already resolved', 409)
        if action == 'acknowledge':
            require(alert['status'] != 'acknowledged', 'This alert is already acknowledged', 409)
            last = db.execute('SELECT * FROM alert_events WHERE alert_id=? ORDER BY id DESC LIMIT 1',
                              (alert['id'],)).fetchone()
            require(alert['status'] != 'escalated' or last['actor'].casefold() != actor.casefold(),
                    'Another administrator must acknowledge an escalated alert', 403)
            db.execute("UPDATE alerts SET status='acknowledged' WHERE id=?", (alert['id'],))
        else:
            require(alert['status'] != 'escalated', 'This alert is already escalated', 409)
            role = ADMINISTRATOR if alert['recipient_role'] == OWNER else OWNER
            db.execute("UPDATE alerts SET status='escalated',recipient_role=?,recipient=? WHERE id=?",
                       (role, current_app.config['ALERT_CONTACTS'][role], alert['id']))
        _log(db, alert['id'], actor, action, reason)
        return next(a for a in inbox(db) if a['id'] == alert['id'])


def waiting(db):
    """Number of alerts that nobody has acknowledged yet."""
    return db.execute("SELECT count(*) FROM alerts WHERE status IN ('new','escalated')").fetchone()[0]


def resolve_all(db, actor, reason):
    for row in db.execute("SELECT id FROM alerts WHERE status<>'resolved'").fetchall():
        db.execute("UPDATE alerts SET status='resolved' WHERE id=?", (row['id'],))
        _log(db, row['id'], actor, 'resolve', reason)

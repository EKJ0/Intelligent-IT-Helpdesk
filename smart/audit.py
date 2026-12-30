"""SR-12. Append structured events inside the transaction that commits each action."""
import hmac
import json
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from flask import current_app

from db import connect

GENESIS = '0' * 64
RETENTION_DAYS = 365


class AuditError(RuntimeError):
    pass


def init_key(app):
    """Persist a separate local demo key. Never replace a missing key for an existing chain."""
    database = Path(app.config['DATABASE'])
    configured = os.environ.get('HELPWISE_AUDIT_KEY_FILE')
    path = Path(configured) if configured else database.with_name(database.name + '.audit-key')
    with connect(database) as db:
        db.execute('BEGIN IMMEDIATE')
        if not path.exists():
            if configured or _high_water(db):
                raise AuditError('Audit key missing. Restore the original key.')
            with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as f:
                f.write(secrets.token_bytes(32))
        key = path.read_bytes()
        if len(key) != 32:
            raise AuditError('Expected a 32-byte binary audit key.')
        app.extensions['audit_key'] = key


def _mac(domain, value):
    data = (domain + '\0' + value).encode('utf-8')
    return hmac.digest(current_app.extensions['audit_key'], data, 'sha256').hex()


def _digest(sequence, previous, payload):
    return _mac('audit-v1', f'{sequence}:{previous}:{payload}')


def _high_water(db):
    row = db.execute("SELECT seq FROM sqlite_sequence WHERE name='decision_audit'").fetchone()
    return row[0] if row else 0


def _check(row, sequence, previous):
    if (row['sequence'] != sequence or row['previous_hash'] != previous
            or not isinstance(row['payload'], str)
            or row['record_hash'] != _digest(sequence, previous, row['payload'])):
        raise AuditError(f'Invalid audit record at sequence {sequence}')


def verify(db, checkpoint=None):
    """Verify a consistent snapshot and optionally require a previously witnessed prefix."""
    if not db.in_transaction:
        db.execute('BEGIN')
    count, previous = 0, GENESIS
    witnessed = checkpoint is None or checkpoint == f'0:{GENESIS}'
    for row in db.execute('SELECT * FROM decision_audit ORDER BY sequence'):
        count += 1
        _check(row, count, previous)
        previous = row['record_hash']
        witnessed |= checkpoint == f'{count}:{previous}'
    if count != _high_water(db):
        raise AuditError('Audit sequence truncated or inconsistent')
    if not witnessed:
        raise AuditError('Trusted checkpoint missing or changed')
    return f'{count}:{previous}'


def _append(db, event, *, actor=None, **fields):
    if not db.in_transaction:
        raise AuditError('An audit event needs the decision transaction')
    tail = db.execute('SELECT * FROM decision_audit ORDER BY sequence DESC LIMIT 1').fetchone()
    count = _high_water(db)
    if tail:
        _check(tail, count, tail['previous_hash'])
    elif count:
        raise AuditError('Missing audit history')
    previous = tail['record_hash'] if tail else GENESIS
    timestamp = datetime.now(timezone.utc)
    record = dict(schema=1, event=event, timestamp=timestamp.isoformat(),
                  retention_days=RETENTION_DAYS,
                  review_at=(timestamp + timedelta(days=RETENTION_DAYS)).isoformat(),
                  actor_ref=_mac('actor', actor.casefold()) if actor else None, **fields)
    payload = json.dumps(record, sort_keys=True, separators=(',', ':'), allow_nan=False)
    db.execute('INSERT INTO decision_audit(sequence,previous_hash,payload,record_hash) VALUES (?,?,?,?)',
               (count + 1, previous, payload, _digest(count + 1, previous, payload)))


def _references(ticket):
    return dict(subject_ref=_mac('subject', ticket['demo_owner'].casefold()),
                ticket_ref=_mac('ticket', str(ticket['id'])))


def decision(db, ticket, text, proposal, issued, route):
    measurement = proposal.get('measurement', {})
    candidate = proposal.get('review') or proposal
    confidence = measurement.get('probability')
    if not measurement.get('top_id') or type(confidence) not in (float, int) or not 0 <= confidence <= 1:
        confidence = None
    confidence_status = 'uncalibrated' if measurement.get('top_id') else 'unavailable'
    if confidence is not None:
        confidence_status = 'calibrated'
    if route == 'superseded':
        fallback = 'superseded'
    elif issued is None:
        fallback = 'human'
    else:
        fallback = 'rules' if candidate.get('method') == 'rules' else 'none'
    paused = db.execute("SELECT value FROM settings WHERE key='degraded'").fetchone()[0] == '1'
    _append(db, 'decision', **_references(ticket), input_hash=_mac('input', text),
            model_version=measurement.get('model_version'),
            model_status=measurement.get('status', 'skipped'),
            model_article_id=measurement.get('top_id'), similarity=measurement.get('similarity'),
            confidence=confidence, confidence_status=confidence_status,
            recommended_outcome=candidate.get('article_id') or 'human',
            article_version=candidate.get('article_version'), method=candidate.get('method'),
            issued_article_id=issued and issued['id'], route=route, paused=paused,
            fallback_status=fallback, reviewer_outcome='pending' if fallback == 'human' else None,
            reasons=candidate.get('reasons', []))


def review(db, ticket, actor, action, article, original):
    _append(db, 'review', **_references(ticket), actor=actor, reviewer_outcome=action,
            proposed_article_id=original['article_id'], proposed_version=original['article_version'],
            selected_article_id=article and article['id'], selected_version=article and article['version'])


def mode(db, cycle, before, after, actor=None):
    _append(db, 'mode_change' if before != after else 'mode_check',
            actor=actor, cycle_id=cycle['id'], source=cycle['source'],
            alarms=cycle['alarms'], previous_mode=before, mode=after,
            reviewer_outcome=('refused' if before == after else 'approved') if actor else None)


def alert(db, alert_id, actor, action):
    _append(db, 'alert', actor=actor, alert_id=alert_id, reviewer_outcome=action)

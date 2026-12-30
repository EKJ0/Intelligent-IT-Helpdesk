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


def _reason_hash(decision_id, reason):
    return _mac('reason', f'{decision_id}:{reason}')


def review(db, ticket, actor, action, article, original, decision_id, reason):
    """The written reason stays in review_decisions. Its keyed hash proves that it is unchanged."""
    routing = original['reasons'].split(',')
    _append(db, 'review', **_references(ticket), actor=actor, reviewer_outcome=action,
            review_id=original['id'], decision_id=decision_id, reason_hash=_reason_hash(decision_id, reason),
            routing_reasons=routing, contested='contested' in routing, overridden=action == 'override',
            proposed_article_id=original['article_id'], proposed_version=original['article_version'],
            selected_article_id=article and article['id'], selected_version=article and article['version'])



def contest(db, ticket, outcome, article_id, method, original):
    """The requester rejects the shown article or asks for a person instead."""
    _append(db, 'contest', **_references(ticket), requester_outcome=outcome, contested=True,
            contested_article_id=article_id, contested_method=method,
            review_id=original and original['id'], review_status=original and original['status'])


def export(db, email, tickets):
    _append(db, 'data_export', subject_ref=_mac('subject', email.casefold()), tickets=tickets)



def catalog(db, actor, article, old):
    """An administrator changed what can be recommended."""
    _append(db, 'catalog_change', actor=actor, article_id=article['id'], article_version=article['version'],
            approved=article['approved'], previous_version=old and old['version'],
            previously_approved=bool(old and old['approved']))


def verify_reviews(db):
    """Compare every reviewer decision with its audit record. Return the number of linked decisions.

    Decisions from before this link existed have no record. Every later one needs a record.
    """
    linked = set()
    for row in db.execute('''SELECT sequence,payload FROM decision_audit
            WHERE json_extract(payload,'$.decision_id') IS NOT NULL ORDER BY sequence'''):
        entry = json.loads(row['payload'])
        saved = db.execute('''SELECT d.*,r.reasons FROM review_decisions d JOIN reviews r ON r.id=d.review_id
                              WHERE d.id=?''', (entry['decision_id'],)).fetchone()
        if not saved or (
                saved['review_id'], saved['decision'], saved['article_id'], saved['reasons'].split(','),
                _mac('actor', saved['reviewer'].casefold()), _reason_hash(saved['id'], saved['reason'])) != (
                entry['review_id'], entry['reviewer_outcome'], entry['selected_article_id'],
                entry['routing_reasons'], entry['actor_ref'], entry['reason_hash']):
            raise AuditError(f"Review decision {entry['decision_id']} does not match "
                             f"audit record {row['sequence']}")
        linked.add(saved['id'])
    for row in db.execute('SELECT id FROM review_decisions WHERE id>=?', (min(linked, default=2**63 - 1),)):
        if row['id'] not in linked:
            raise AuditError(f"Review decision {row['id']} has no audit record")
    return len(linked)



def check(db, checkpoint=None):
    """Full verification: the chain itself and the reviewer decisions that belong to it."""
    head = verify(db, checkpoint)
    return dict(checkpoint=head, records=int(head.split(':')[0]), linked_reviews=verify_reviews(db))


def decision_sequences(db, review_id):
    """Audit record of each decision on a review."""
    return {r['decision']: r['sequence'] for r in db.execute('''SELECT sequence,
        json_extract(payload,'$.decision_id') AS decision FROM decision_audit
        WHERE json_extract(payload,'$.event')='review' AND json_extract(payload,'$.review_id')=?''', (review_id,))}


def mode(db, cycle, before, after, actor=None):
    _append(db, 'mode_change' if before != after else 'mode_check',
            actor=actor, cycle_id=cycle['id'], source=cycle['source'],
            alarms=cycle['alarms'], previous_mode=before, mode=after,
            reviewer_outcome=('refused' if before == after else 'approved') if actor else None)


def alert(db, alert_id, actor, action):
    _append(db, 'alert', actor=actor, alert_id=alert_id, reviewer_outcome=action)

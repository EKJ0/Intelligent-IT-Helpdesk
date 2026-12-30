"""Unit 10, Pattern 6. All destructive checks use disposable test databases."""
import json
import sqlite3
from datetime import datetime, timedelta

import pytest

from app import create_app
from db import connect
from smart import audit
from smart.adapter import RetrievalResult

TEXT = 'My private seminar VPN disconnects every five minutes.'


def submit(student):
    response = student.post('/api/tickets', json={'description': TEXT})
    assert response.status_code == 201
    return response.json


def records(settings):
    with connect(settings.database) as db:
        return [json.loads(r[0]) for r in db.execute('SELECT payload FROM decision_audit ORDER BY sequence')]


def verify(app, *args):
    return app.test_cli_runner().invoke(args=['verify-audit', *args])


def test_decision_override_and_privacy(app, student, sign_in, retriever, settings, monkeypatch):
    agent = sign_in('desk@example.test', 'agent')
    def retrieve(text, exclude=()):
        return RetrievalResult(1, .42, .33, 'private explanation', 'demo@123', 1., None, 1)
    monkeypatch.setattr(retriever, 'retrieve', retrieve)
    ticket = submit(student)
    assert ticket['status'] == 'escalated'
    first = verify(app)
    assert first.exit_code == 0 and first.output.startswith('1:')
    review = agent.get('/api/reviews').json[0]
    url = f"/api/reviews/{review['id']}/override"
    assert agent.post(url, json={'reason': 'short'}).status_code == 400
    assert agent.post(url, json={'reason': 'Confidential reviewer notes', 'article_id': 2}).status_code == 200
    decision, override = records(settings)
    assert decision['event'] == 'decision' and decision['reviewer_outcome'] == 'pending'
    assert decision['model_version'] == 'demo@123'
    assert decision['confidence'] == .33 and decision['similarity'] == .42
    assert decision['recommended_outcome'] == 1 and decision['issued_article_id'] is None
    assert decision['fallback_status'] == 'human'
    assert override['event'] == 'review' and override['reviewer_outcome'] == 'override'
    assert override['proposed_article_id'] == 1 and override['selected_article_id'] == 2
    assert override['actor_ref'] != decision['subject_ref']
    for key in ('subject_ref', 'ticket_ref'):
        assert len(decision[key]) == 64 and decision[key] == override[key]
    assert len(decision['input_hash']) == 64
    assert (datetime.fromisoformat(decision['review_at']) -
            datetime.fromisoformat(decision['timestamp'])) == timedelta(days=365)
    raw = json.dumps([decision, override])
    for sensitive in (TEXT, 'example.test', 'private explanation', 'Confidential reviewer notes'):
        assert sensitive not in raw
    restarted = create_app(settings, retriever)
    assert verify(restarted, '--checkpoint', first.output.strip()).exit_code == 0
    assert verify(restarted, '--checkpoint', '1:' + '0' * 64).exit_code != 0


def test_issued_and_paused_fallback(student, manager, settings, known_issue):
    assert student.post('/api/tickets', json={'description': known_issue}).json['article']
    manager.post('/api/demo/evaluate')
    manager.post('/api/demo/evaluate')
    submit(student)
    auto, paused, repeated, fallback = records(settings)
    assert auto['fallback_status'] == 'none' and auto['confidence'] is None
    assert auto['confidence_status'] == 'uncalibrated'
    assert paused['event'] == 'mode_change' and paused['previous_mode'] == 'ai'
    assert paused['mode'] == 'fallback' and paused['alarms'] == ['fpr']
    assert repeated['event'] == 'mode_check' and repeated['mode'] == 'fallback'
    assert fallback['model_status'] == 'paused' and fallback['issued_article_id'] == 1
    assert fallback['fallback_status'] == 'rules' and fallback['paused']
    assert auto['subject_ref'] == fallback['subject_ref']
    assert auto['ticket_ref'] != fallback['ticket_ref']
    assert auto['input_hash'] != fallback['input_hash']


def test_database_prevents_edits_and_replacement(app, settings, student):
    submit(student)
    for sql in ("UPDATE decision_audit SET payload='{}'", 'DELETE FROM decision_audit',
                'INSERT OR REPLACE INTO decision_audit SELECT * FROM decision_audit'):
        with pytest.raises(sqlite3.IntegrityError, match='append-only'), connect(settings.database) as db:
            db.execute(sql)
    assert verify(app).exit_code == 0


@pytest.mark.parametrize('sql', [
    "UPDATE decision_audit SET payload=json_set(payload,'$.confidence',0.99) WHERE sequence=1",
    "UPDATE decision_audit SET previous_hash=printf('%064d',1) WHERE sequence=2",
    "UPDATE decision_audit SET record_hash=printf('%064d',1) WHERE sequence=1",
    "DELETE FROM decision_audit WHERE sequence=1",
    "DELETE FROM decision_audit WHERE sequence=2",
])
def test_verification_detects_changes_even_without_triggers(app, student, settings, sql):
    submit(student)
    submit(student)
    assert verify(app).exit_code == 0
    with connect(settings.database) as db:
        db.execute('DROP TRIGGER audit_no_update')
        db.execute('DROP TRIGGER audit_no_delete')
        db.execute(sql)
    result = verify(app)
    assert result.exit_code != 0 and 'audit' in result.output.lower()


def test_external_checkpoint_detects_database_rollback(app, student, settings):
    submit(student)
    submit(student)
    checkpoint = verify(app).output.strip()
    with connect(settings.database) as db:
        db.execute('DROP TRIGGER audit_no_delete')
        db.execute('DELETE FROM decision_audit WHERE sequence=2')
        db.execute("UPDATE sqlite_sequence SET seq=1 WHERE name='decision_audit'")
    assert verify(app).exit_code == 0
    assert verify(app, '--checkpoint', checkpoint).exit_code != 0


def test_wrong_or_missing_key_cannot_silently_continue_log(student, settings, retriever,
                                                          tmp_path, monkeypatch):
    submit(student)
    other = tmp_path / 'other.audit-key'
    monkeypatch.setenv('HELPWISE_AUDIT_KEY_FILE', str(other))
    with pytest.raises(audit.AuditError, match='missing'):
        create_app(settings, retriever)
    other.write_bytes(b'x' * 32)
    wrong_key_app = create_app(settings, retriever)
    assert verify(wrong_key_app).exit_code != 0
    with wrong_key_app.app_context(), connect() as db:
        db.execute('BEGIN IMMEDIATE')
        with pytest.raises(audit.AuditError, match='sequence 1'):
            audit.alert(db, 1, 'manager@example.test', 'acknowledge')
    assert len(records(settings)) == 1


def test_audit_failure_rolls_back_article(settings, student, known_issue, monkeypatch):
    def fail(*args, **kwargs):
        raise audit.AuditError('Write failed')
    monkeypatch.setattr(audit, '_append', fail)
    assert student.post('/api/tickets', json={'description': known_issue}).status_code == 500
    with connect(settings.database) as db:
        assert db.execute('SELECT status FROM tickets').fetchone()[0] == 'escalated'
        assert db.execute('SELECT count(*) FROM recommendations').fetchone()[0] == 0
        assert db.execute('SELECT count(*) FROM prediction_log').fetchone()[0] == 0

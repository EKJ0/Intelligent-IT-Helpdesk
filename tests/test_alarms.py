"""SR-10, SR-11: computed alarm, alert, fallback and controlled recovery."""
import dataclasses
import re
import sqlite3
import subprocess
import sys

import pytest

import tickets
from app import create_app
from config import MONITOR_LIMITS, ROOT, Settings
from db import connect, init_db
from scripts import alarm_scenario
from scripts.alarm_scenario import LIMITS, OWNER, VPN, RecordedModel

REASON = {'reason': 'Checked the measures of this cycle.'}
SAM = 'sam@example.test'
RECOVER = '/api/monitoring/recover'


@pytest.fixture
def model():
    return RecordedModel()


@pytest.fixture
def app(settings, model):
    return create_app(dataclasses.replace(settings, monitor_limits=dict(LIMITS)), model)


@pytest.fixture
def owner(sign_in):
    return sign_in(OWNER, 'manager')


@pytest.fixture
def alarm(manager):
    """The recorded benchmark crosses the limit for false positives."""
    result = manager.post('/api/demo/evaluate').json
    assert result['cycle']['alarms'] == ['fpr'] and result['degraded']
    return manager.get('/api/dashboard').json['alerts'][0]


def act(browser, alert, action, data=REASON):
    return browser.post(f"/api/alerts/{alert['id']}/{action}", json=data)


def value(settings, sql):
    with connect(settings.database) as db:
        return db.execute(sql).fetchone()[0]


# The whole way

def test_alarm_to_fallback_to_recovery(app, settings):
    result = alarm_scenario.run(app, say=lambda _: None)
    # The values are calculated from the stored decisions.
    before, after = result['before'], result['after']
    assert before['metrics']['fpr'] == 0 and before['metrics']['recall'] == pytest.approx(10 / 30)
    assert before['metrics']['escalation_rate'] == pytest.approx(36 / 46)
    assert after['samples']['fpr'] == 46 and after['metrics']['psi'] > LIMITS['psi']
    assert set(after['alarms']) == {'psi', 'escalation_rate'}
    # Fallback ticket: rules, no model time. Afterwards the model again.
    with connect(settings.database) as db:
        used = [tuple(r) for r in db.execute('''SELECT r.method, p.latency_ms IS NULL FROM recommendations r
            JOIN prediction_log p ON p.ticket_id=r.ticket_id ORDER BY r.id DESC LIMIT 2''')]
        assert used == [('model', 0), ('rules', 1)]
        assert [r[0] for r in db.execute('SELECT approved FROM recoveries ORDER BY id')] == [0, 1]
        assert {r[0] for r in db.execute('SELECT status FROM alerts')} == {'resolved'}
        actions = [r[0] for r in db.execute('SELECT action FROM alert_events WHERE alert_id=2 ORDER BY id')]
    assert actions == ['escalate', 'acknowledge', 'resolve']
    with connect(settings.database) as db:
        modes = [tuple(r) for r in db.execute("""SELECT json_extract(payload,'$.mode'),
            json_extract(payload,'$.reviewer_outcome') FROM decision_audit
            WHERE json_extract(payload,'$.event') IN ('mode_change','mode_check')
            ORDER BY sequence""")]
    assert modes == [('fallback', None), ('fallback', 'refused'), ('ai', 'approved')]
    assert app.test_cli_runner().invoke(args=['verify-audit']).exit_code == 0


def test_scenario_script_is_reproducible():
    runs = [subprocess.run([sys.executable, '-m', 'scripts.alarm_scenario'], cwd=ROOT, capture_output=True,
                           text=True, timeout=120) for _ in range(2)]
    assert runs[0].returncode == 0, runs[0].stderr
    assert runs[0].stdout == runs[1].stdout and 'ALARM' in runs[0].stdout


# Fallback

def test_paused_ai_uses_the_rules_and_never_calls_the_model(alarm, student, model):
    shown = student.post('/api/tickets', json={'description': VPN}).json
    assert shown['article']['id'] == 1 and shown['similarity'] is None
    assert shown['notice'] == 'AI recommendations are paused. Suggested by the helpdesk rules.'
    held = student.post('/api/tickets', json={'description': 'The purple lamp hums all day long.'}).json
    assert held['article'] is None and held['review'] == 'pending'
    risky = student.post('/api/tickets', json={'description': 'My mailbox was hacked, the VPN disconnects.'}).json
    assert risky['article'] is None and risky['review'] == 'pending'
    assert model.calls == 0


def test_alarm_during_a_model_call_blocks_its_answer(app, alarm, settings):
    with app.app_context():
        tid, _ = tickets.create_ticket(VPN, SAM)
        late = dict(status='solution_suggested', article_id=1, article_version=1, method='model', similarity=.99)
        assert tickets.apply_decision(tid, late) is None
    assert value(settings, 'SELECT status FROM tickets') == 'escalated'


def test_alarm_is_stored_completely_or_not_at_all(app, manager, settings, monkeypatch):
    from smart import alerts

    def broken(*_):
        raise RuntimeError
    monkeypatch.setattr(alerts, 'raise_alerts', broken)
    assert manager.post('/api/demo/evaluate').status_code == 500
    assert value(settings, 'SELECT count(*) FROM monitoring_cycles') == 0
    assert manager.get('/health').json['ai_recommendations_enabled'] is True


# Alert inbox

def test_alerts_go_to_the_responsible_role(app, manager):
    app.config['MONITOR_LIMITS'].update(escalation_rate=0.1)
    manager.post('/api/demo/evaluate')
    alerts = manager.get('/api/dashboard').json['alerts']
    assert {(a['recipient_role'], a['recipient'], tuple(a['measures'])) for a in alerts} == {
        ('model owner', 'owner@example.test', ('fpr',)),
        ('IT administrator', 'manager@example.test', ('escalation_rate',))}
    assert all(a['status'] == 'new' and a['cycle_id'] == 1 for a in alerts)
    assert 'fpr 0.562 (maximum 0.0625)' in alerts[1]['detail'] + alerts[0]['detail']


def test_acknowledge_and_escalate(alarm, manager, owner):
    for bad in ({}, {'reason': 'ok'}, {'reason': 5}):
        assert act(manager, alarm, 'acknowledge', bad).status_code == 400
    assert act(manager, {'id': 99}, 'acknowledge').status_code == 404
    assert act(manager, alarm, 'delete').status_code == 404
    assert act(manager, alarm, 'acknowledge').json['status'] == 'acknowledged'
    assert act(manager, alarm, 'acknowledge').status_code == 409
    escalated = act(manager, alarm, 'escalate').json
    assert escalated['status'] == 'escalated' and escalated['recipient_role'] == 'IT administrator'
    assert act(manager, alarm, 'escalate').status_code == 409
    assert act(manager, alarm, 'acknowledge').status_code == 403  # Somebody else has to look
    done = act(owner, alarm, 'acknowledge').json
    assert [(e['action'], e['actor']) for e in done['events']] == [
        ('acknowledge', 'manager@example.test'), ('escalate', 'manager@example.test'), ('acknowledge', OWNER)]
    # Reading or acknowledging never switches the AI on.
    assert manager.get('/health').json['ai_recommendations_enabled'] is False


# Recovery

def test_recovery_needs_reason_acknowledgement_and_a_pause(manager, settings):
    assert manager.post(RECOVER, json=REASON).status_code == 409  # The AI is on
    manager.post('/api/demo/evaluate')
    assert manager.post(RECOVER, json={'reason': 'ok'}).status_code == 400
    assert 'Acknowledge' in manager.post(RECOVER, json=REASON).json['error']
    assert manager.post('/api/demo/recover', json=REASON).status_code == 404  # The old way is gone
    assert value(settings, 'SELECT count(*) FROM recoveries') == 0
    assert manager.get('/health').json['ai_recommendations_enabled'] is False


def test_recovery_is_refused_while_a_measure_fails(app, alarm, manager):
    act(manager, alarm, 'acknowledge')
    app.config['MONITOR_LIMITS'].update(MONITOR_LIMITS)
    reply = manager.post(RECOVER, json=REASON)
    assert reply.status_code == 409 and reply.json['degraded'] is True
    assert reply.json['cycle']['alarms'] == ['recall', 'escalation_rate']
    assert 'recall is 0.333, below the minimum of 0.8' in reply.json['failures']
    data = manager.get('/api/dashboard').json
    assert data['degraded'] and data['recoveries'][0]['approved'] is False
    assert data['alerts'][0]['status'] == 'acknowledged' and len(data['alerts']) == 1


def test_missing_measures_do_not_count_as_passed(alarm, manager, model):
    act(manager, alarm, 'acknowledge')
    model.offline = True
    reply = manager.post(RECOVER, json=REASON)
    assert reply.status_code == 409
    assert 'The model did not answer 46 cases' in reply.json['failures']
    assert 'psi could not be measured' in reply.json['failures']


def test_new_alarm_during_the_check_stops_the_recovery(alarm, manager, owner, model, settings):
    act(manager, alarm, 'acknowledge')
    original = model.rebuild_index

    def alarm_meanwhile():
        owner.post('/api/demo/evaluate')
        return original()
    model.rebuild_index = alarm_meanwhile
    assert manager.post(RECOVER, json=REASON).status_code == 409
    assert value(settings, "SELECT value FROM settings WHERE key='degraded'") == '1'


def test_passed_recovery_starts_a_new_ticket_window(alarm, manager, student):
    student.post('/api/tickets', json={'description': VPN})
    act(manager, alarm, 'acknowledge')
    reply = manager.post(RECOVER, json=REASON)
    assert reply.status_code == 200 and reply.json['degraded'] is False
    assert manager.post('/api/monitoring/cycles').json['cycle']['counts']['total'] == 0
    student.post('/api/tickets', json={'description': VPN})
    assert manager.post('/api/monitoring/cycles').json['cycle']['counts']['total'] == 1


def test_database_refuses_recovery_without_a_passed_check(alarm, manager, settings):
    def switch_on():
        with connect(settings.database) as db:
            db.execute("UPDATE settings SET value='0' WHERE key='degraded'")
    with pytest.raises(sqlite3.IntegrityError):
        switch_on()
    act(manager, alarm, 'acknowledge')
    assert manager.post(RECOVER, json=REASON).status_code == 200
    # An old passed check does not count after a new alarm.
    manager.post('/api/demo/evaluate')
    with pytest.raises(sqlite3.IntegrityError):
        switch_on()


# Page, settings and older databases

def test_page_has_a_chart_for_every_measure(manager, alarm):
    page = manager.get('/monitoring').text
    assert 'id="charts"' in page and 'Alert inbox' in page
    script = manager.get('/static/monitoring.js').text
    block = re.search(r'const MEASURES = \{(.+?)\n\};', script, re.S).group(1)
    assert set(re.findall(r'^    (\w+): \[', block, re.M)) == set(MONITOR_LIMITS)
    cycle = manager.get('/api/dashboard').json['evaluations'][0]
    assert set(cycle['metrics']) == set(cycle['limits']) == set(MONITOR_LIMITS)


def test_contacts_are_configurable(monkeypatch):
    monkeypatch.setenv('HELPWISE_ADMIN_EMAIL', 'it@example.test')
    monkeypatch.setenv('HELPWISE_MODEL_OWNER_EMAIL', 'ml@example.test')
    result = Settings.from_env()
    assert (result.admin_email, result.model_owner_email) == ('it@example.test', 'ml@example.test')


def test_older_alert_table_is_upgraded(settings, retriever):
    init_db(settings.database)
    with connect(settings.database) as db:
        db.execute('DROP TABLE alert_events')
        db.execute('DROP TABLE alerts')
        db.execute('''CREATE TABLE alerts (id INTEGER PRIMARY KEY AUTOINCREMENT, detail TEXT NOT NULL,
            acknowledged INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL)''')
        db.execute("INSERT INTO alerts(detail,acknowledged,created_at) VALUES ('old',1,'2026'),('open',0,'2026')")
    for _ in range(2):
        init_db(settings.database)
    with connect(settings.database) as db:
        assert [tuple(r) for r in db.execute('SELECT detail,status FROM alerts')] == [
            ('old', 'resolved'), ('open', 'new')]

"""SR-14 balance check of incoming tickets. All samples are synthetic."""
import dataclasses

import pytest

import baseline
from app import create_app
from config import Settings
from db import connect
from smart.imbalance import REFERENCE, check

EQUAL = dict(A=1, B=1, C=1, D=1)


def flags(counts, weights=EQUAL, min_sample=40, max_excess=0.25):
    result = check(counts, weights, min_sample, max_excess)
    return result['status'], [(f['group'], f['type']) for f in result['flags']]


def test_balanced_sample_has_no_flag():
    assert flags(dict(A=12, B=8, C=11, D=9)) == ('balanced', [])


def test_dominant_and_missing_groups_are_flagged():
    assert flags(dict(A=30, B=5, C=5)) == ('imbalanced', [('A', 'over_represented'), ('D', 'missing')])


def test_small_sample_is_never_flagged():
    assert flags(dict(A=39)) == ('not_enough_data', [])
    assert flags(dict(A=40))[0] == 'imbalanced'
    assert flags({}) == ('not_enough_data', [])


def test_limit_itself_is_still_allowed():
    assert flags(dict(A=20, B=10, C=5, D=5)) == ('balanced', [])  # 50 % is exactly 25 points above 25 %
    assert flags(dict(A=21, B=9, C=5, D=5)) == ('imbalanced', [('A', 'over_represented')])


def test_missing_needs_enough_expected_tickets():
    weights = dict(A=9, B=1)
    assert flags(dict(A=49), weights) == ('balanced', [])  # 4.9 expected
    assert flags(dict(A=50), weights) == ('imbalanced', [('B', 'missing')])


def test_reference_and_unknown_groups():
    assert flags(dict(A=36, B=4), dict(A=9, B=1)) == ('balanced', [])
    assert ('X', 'over_represented') in flags(dict(A=10, B=10, X=20))[1]


def test_reference_file_fits_the_queues():
    assert set(REFERENCE['category']) == set(baseline.QUEUES)
    assert set(REFERENCE['channel']) == {'desk', 'ai_demo'}
    assert 'Not measured' in REFERENCE['basis']


@pytest.fixture
def settings(tmp_path):
    return Settings(database=tmp_path / 'test.db', imbalance_min_sample=5, spot_check_rate=0)


def test_dashboard_reports_flags_from_real_submissions(student, manager):
    def balance():
        return manager.get('/api/dashboard').json['input_balance']
    assert (balance()['category']['status'], balance()['imbalanced']) == ('not_enough_data', False)
    for _ in range(4):
        student.post('/api/desk/tickets', json=dict(
            name='Sam', email='sam@example.test', description='My VPN shows a strange message.'))
    assert balance()['category']['status'] == 'not_enough_data'
    student.post('/api/tickets', json={'description': 'My VPN shows a strange message.'})
    result = balance()
    assert result['imbalanced'] is True and result['min_sample'] == 5
    assert result['category']['flags'] == [{'group': 'VPN', 'type': 'over_represented'}]
    assert result['channel']['flags'] == [{'group': 'desk', 'type': 'over_represented'}]
    # Benchmark replay must not change the measured input data.
    manager.post('/api/demo/evaluate')
    assert balance()['category'] == result['category']
    assert b'Balance of incoming tickets' in manager.get('/monitoring').data


def test_old_unknown_and_feedback_events_are_not_counted(student, manager, settings, known_issue):
    for _ in range(4):
        student.post('/api/tickets', json={'description': known_issue})
    student.post('/api/tickets/1/feedback', json={'outcome': 'failed'})
    with connect(settings.database) as db:
        db.execute("UPDATE signals SET occurred_at='2020-01-01T00:00:00+00:00' WHERE ticket_id=2")
        db.execute('UPDATE tickets SET support_queue=NULL WHERE id=3')
    result = manager.get('/api/dashboard').json['input_balance']
    assert (result['category']['sample_size'], result['category']['unknown']) == (2, 1)
    # The handover of ticket 1 does not change the channel it came from.
    assert result['channel']['groups'][1]['count'] == 3


def test_thresholds_are_configurable(settings, retriever, monkeypatch):
    app = create_app(dataclasses.replace(settings, imbalance_max_excess=0.9), retriever)
    assert app.config['IMBALANCE'] == dict(min_sample=5, window_days=30, max_excess=0.9)
    monkeypatch.setenv('HELPWISE_IMBALANCE_MIN_SAMPLE', '80')
    monkeypatch.setenv('HELPWISE_IMBALANCE_WINDOW_DAYS', '7')
    monkeypatch.setenv('HELPWISE_IMBALANCE_MAX_EXCESS', '0.1')
    result = Settings.from_env()
    assert (result.imbalance_min_sample, result.imbalance_window_days, result.imbalance_max_excess) == (80, 7, 0.1)
    for value in ('0', '1', '-0.2', 'nan'):
        monkeypatch.setenv('HELPWISE_IMBALANCE_MAX_EXCESS', value)
        with pytest.raises(ValueError, match='HELPWISE_IMBALANCE'):
            Settings.from_env()

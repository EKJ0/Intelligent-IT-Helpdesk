import json
import math

import pytest

from config import MONITOR_LIMITS, ROOT, Settings
from db import connect
from smart import monitoring
from smart.measures import MINIMUM, calculate, histogram, metric_alarms, stability

REFERENCE = [6] * 5


def row(label=None, issued=None, p=None, score=None, ms=None):
    return dict(label=label, issued_id=issued, top_id=issued, probability=p,
                similarity=score, latency_ms=ms)


def test_rates_and_missing_labels():
    rows = ([row('human', 1)] + [row('human')] * 4 +
            [row(2, 2)] * 3 + [row(2, 1), row(2), row(None, 1), row()])
    result = calculate(rows, REFERENCE)
    assert result['counts']['unknown'] == 2
    assert result['metrics'] == dict(fpr=.2, recall=.6, ece=None, escalation_rate=.5,
                                     psi=None, p95_ms=None)
    assert result['samples']['ece'] == 0


def test_ece_weighting_endpoints_and_missing_probabilities():
    rows = [row(1, 1, 1.), row(2, 1, .8), row(2, 1, .2), row(1, 1, .1),
            row('human', 1, 0.), row(2, 1, None), row(1, 1, math.nan),
            row(1, 1, 1.1), row(None, 1, .5), row(1, None, .9),
            dict(row(1, 1, .9), top_id=2)]
    result = calculate(rows, REFERENCE)
    assert result['ece_bins'] == [2, 1, 0, 0, 3]
    assert result['metrics']['ece'] == pytest.approx((.9 + .2 + .8 + .9) / 6)


def test_psi_fixed_bins_smoothing_and_empty_cells():
    assert histogram([-1, .199, .2, .4, .6, .8, 1, 2, None, math.nan]) == [2, 1, 1, 1, 2]
    assert stability(REFERENCE, REFERENCE) == 0
    shifted = [0, 12, 6, 6, 6]
    assert stability(REFERENCE, shifted) == pytest.approx(6 / 32.5 * math.log(25))
    assert calculate([row(score=.5)] * 30, [0] * 5)['metrics']['psi'] is None


def test_nearest_rank_latency():
    rows = [row(ms=i) for i in reversed(range(1, 22))] + [row(ms=-1), row(ms=math.inf)]
    assert calculate(rows, REFERENCE)['metrics']['p95_ms'] == 20


@pytest.mark.parametrize('name,minimum', MINIMUM.items())
def test_minimum_denominator(name, minimum):
    rows = [row('human' if name == 'fpr' else 1, 1, .5, .5, 1)] * minimum
    for sample in ([], rows[:-1]):
        result = calculate(sample, REFERENCE)
        assert result['metrics'][name] is None
        assert name in result['unavailable']
        assert name not in metric_alarms(result['metrics'])
    assert calculate(rows, REFERENCE)['metrics'][name] is not None


@pytest.mark.parametrize('key,limit', MONITOR_LIMITS.items())
def test_alarm_strict_boundary_and_configuration(key, limit, monkeypatch):
    assert not metric_alarms(MONITOR_LIMITS)
    for side in (-1, 1):
        value = math.nextafter(limit, side * math.inf)
        triggered = side < 0 if key == 'recall' else side > 0
        assert metric_alarms(dict(MONITOR_LIMITS, **{key: value})) == ([key] if triggered else [])
    name = 'HELPWISE_MONITOR_' + key.upper()
    monkeypatch.setenv(name, '0.33')
    assert Settings.from_env().monitor_limits[key] == .33
    for invalid in ('nan', '-1', 'inf'):
        monkeypatch.setenv(name, invalid)
        with pytest.raises(ValueError, match=name):
            Settings.from_env()


def test_replay_recomputes_and_persists(app, manager):
    cycle = manager.post('/api/demo/evaluate').json['cycle']
    assert cycle['psi_reference'] == [3, 6, 14, 20, 3]
    assert cycle['psi_current'] == [1, 9, 9, 25, 2]
    times = json.loads((ROOT / 'evaluation/results.json').read_text(encoding='utf8'))['held_out_latency_ms']
    assert cycle['metrics'] == pytest.approx(dict(fpr=9/16, recall=27/30, ece=.056340138521,
        escalation_rate=10/46, psi=.1314451321, p95_ms=sorted(times)[43]))
    assert cycle['alarms'] == ['fpr']
    app.config['MONITOR_LIMITS']['fpr'] = 9/16
    second = manager.post('/api/demo/evaluate').json
    assert second['cycle']['alarms'] == []
    assert second['degraded']
    dashboard = manager.get('/api/dashboard').json
    assert dashboard['evaluations'] == [cycle, second['cycle']]
    assert len(dashboard['alerts']) == 1


def test_live_decisions_feedback_and_independent_labels(app, student, manager, known_issue):
    url = '/api/monitoring/cycles'
    assert student.post(url).status_code == 403
    empty = manager.post(url).json
    assert not empty['degraded'] and not any(empty['cycle']['metrics'].values())
    runner = app.test_cli_runner()
    ids = []
    for index in range(5):
        reply = student.post('/api/tickets', json={'description': known_issue}).json
        ids.append(reply['ticket_id'])
        assert reply['status'] == 'solution_suggested'
    before = manager.post(url).json['cycle']
    assert before['counts']['unknown'] == 5
    assert before['metrics']['escalation_rate'] == 0
    assert before['metrics']['recall'] is None
    assert before['samples']['p95_ms'] == 5
    assert before['samples']['psi'] == 5
    assert runner.invoke(args=['label-ticket', str(ids[0]), '18']).exit_code != 0
    for tid in ids:
        assert runner.invoke(args=['label-ticket', str(tid), '1']).exit_code == 0
    for tid, outcome in zip(ids, ['helpful', 'failed', 'needs_human']):
        assert student.post(f'/api/tickets/{tid}/feedback', json={'outcome': outcome}).status_code == 200
    after = manager.post(url).json['cycle']
    assert after['context']['outcomes'] == dict(helpful=1, failed=1, needs_human=1, missing=2)
    assert after['metrics']['recall'] == 1
    assert after['metrics']['escalation_rate'] == .4
    assert after['metrics']['ece'] is None
    assert not after['alarms']
    with app.app_context(), connect() as db:
        assert db.execute('SELECT min(latency_ms) FROM prediction_log').fetchone()[0] > 0
    assert manager.get('/api/dashboard').json['evaluations'][1] == before


@pytest.mark.parametrize('column, value, measure', [
    ('similarity', 7., 'psi'), ('similarity', math.inf, 'psi'), ('similarity', 'broken', 'psi'),
    ('latency_ms', -5., 'p95_ms'), ('latency_ms', math.inf, 'p95_ms'), ('latency_ms', 'broken', 'p95_ms')])
def test_abnormal_stored_values_are_left_out(app, manager, column, value, measure):
    """A broken value is reported as missing. It is no alarm and no good result."""
    with app.app_context(), connect() as db:
        for tid in range(1, 41):
            db.execute("""INSERT INTO tickets(id,description,status,created_at)
                VALUES (?,'x','open','2026-01-01')""", (tid,))
            db.execute("""INSERT INTO prediction_log(ticket_id,top_id,issued_id,similarity,latency_ms,created_at)
                VALUES (?,1,1,.7,10,'2026-01-01')""", (tid,))
            db.execute(f'UPDATE prediction_log SET {column}=? WHERE ticket_id=?', (value, tid))
    cycle = manager.post('/api/monitoring/cycles').json['cycle']
    assert cycle['metrics'][measure] is None and cycle['samples'][measure] == 0
    assert cycle['unavailable'][measure] == 'insufficient_samples' and measure not in cycle['alarms']


@pytest.mark.parametrize('change', [
    lambda data: '{"predictions": [', lambda data: '[]', lambda data: '{}',
    lambda data: json.dumps(dict(data, held_out_latency_ms=[1.])),
    lambda data: json.dumps(dict(data, predictions=[dict(data['predictions'][0], target='unknown')] +
                                 data['predictions'][1:]))],
    ids=['cut off', 'list', 'empty', 'missing times', 'unknown target'])
def test_damaged_benchmark_file_is_reported_and_saves_nothing(app, manager, tmp_path, monkeypatch, change):
    app.testing = False  # Answer like the real server instead of raising
    data = json.loads((ROOT / 'evaluation/results.json').read_text(encoding='utf8'))
    (tmp_path / 'evaluation').mkdir()
    (tmp_path / 'evaluation/results.json').write_text(change(data), encoding='utf8')
    monkeypatch.setattr(monitoring, 'ROOT', tmp_path)
    answer = manager.post('/api/demo/evaluate')
    assert answer.status_code == 503 and 'benchmark' in answer.json['error']
    assert manager.get('/api/dashboard').json['evaluations'] == []
    assert manager.get('/health').json['ai_recommendations_enabled']

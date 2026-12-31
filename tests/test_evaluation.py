import copy
import json
from dataclasses import replace

import pytest

import baseline
from evaluation.run import CATALOG, HERE, TOLERANCE, differences, evaluate, metrics, read_cases, run
from smart.adapter import RetrievalResult
from smart.calibration import fit


def match(score):
    return RetrievalResult(1, score, None, 'test', 'v1', 0, None, 1)


def test_calibration_states():
    low, high = match(.2), match(.8)
    assert high.calibration_status == 'uncalibrated'
    assert fit([]) is None
    assert fit([(low, 1), (high, 1)]) is None
    assert fit([(low, 1), (low, None)]) is None
    assert fit([(match(float('nan')), None), (high, 1)]) is None
    curve = fit([(low, None), (high, 1)])
    assert 0 < curve.apply(low).calibrated_confidence < curve.threshold
    assert curve.threshold == curve.apply(high).calibrated_confidence < 1
    assert curve.apply(high).calibration_status == 'calibrated'
    assert curve.apply(replace(high, model_version='v2')).calibration_status == 'uncalibrated'
    assert curve.apply(replace(high, error_status='timeout')).calibration_status == 'unavailable'


def test_metrics_include_misses_and_abstentions():
    result = metrics([(1, 1, .9), (2, 3, .8), (1, None, .1), (None, 1, .3), (None, None, None)])
    assert result['accuracy'] == 2 / 5
    assert result['recall'] == 1 / 3
    assert result['ece'] == pytest.approx((abs(1 - .9 - .8) + .3) / 3)
    assert result['false_offers'] == 1
    assert metrics([(None, None, None)])['ece'] is None
    assert metrics([(1, 1, 1)])['ece'] == 0


def test_only_calibration_can_change_threshold():
    class Adapter:
        def retrieve(self, text):
            return match({'low': .2, 'high': .9, 'unseen': .5}[text])

    train = [('low', 'outside', None), ('high', '1', 1)]
    a = evaluate(Adapter(), [], train, [('unseen', '1', 1)])
    b = evaluate(Adapter(), [], train, [('unseen', 'outside', None)])
    assert a['calibration'] == b['calibration']
    assert a['held_out']['semantic']['accuracy'] != b['held_out']['semantic']['accuracy']
    with pytest.raises(RuntimeError, match='uncalibrated'):
        evaluate(Adapter(), [], train[:1], [])


def test_reported_threshold_maximizes_calibration_accuracy():
    report = json.loads((HERE / 'results.json').read_text(encoding='utf8'))
    rows = report['calibration_predictions']

    def correct(row, cutoff):
        if row['probability'] >= cutoff:
            return str(row['top']) == row['target']
        return not row['target'].isdigit()

    candidates = {row['probability'] for row in rows} | {1.0}
    best = max((sum(correct(row, t) for row in rows), t) for t in candidates)
    assert report['calibration']['threshold'] == best[1]


def test_snapshot_and_report():
    articles = [a for a in json.loads(CATALOG.read_text(encoding='utf8')) if a['approved']]
    report = json.loads((HERE / 'results.json').read_text(encoding='utf8'))
    seen = set()
    for name, key in [('calibration', 'calibration_predictions'), ('test', 'predictions')]:
        cases = read_cases(HERE / f'{name}.tsv', articles, seen)
        assert {y for _, _, y in cases if y} == {a['id'] for a in articles if baseline.is_low_risk(a)}
        assert {'ambiguous', 'outside', 'review'} <= {target for _, target, _ in cases}
        for (text, target, _), row in zip(cases, report[key], strict=True):
            assert (text, target) == (row['description'], row['target'])
            assert baseline.decide(text, articles)['article_id'] == row['baseline']
            assert row['top'] in {a['id'] for a in articles}
    threshold = report['calibration']['threshold']
    for row in report['predictions']:
        assert row['semantic'] == (row['top'] if row['probability'] >= threshold else None)
    for method in ('semantic', 'baseline'):
        rows = [(y, row[method], row['probability'] if method == 'semantic'
                 else report['calibration']['rule_precision'])
                for (_, _, y), row in zip(cases, report['predictions'])]
        assert metrics(rows) == pytest.approx(report['held_out'][method])


def recorded():
    return json.loads((HERE / 'results.json').read_text(encoding='utf8'))


@pytest.mark.parametrize('key, value, count', [
    ('semantic', None, 1), ('top', 99, 1), ('baseline', 99, 1), ('target', 'review', 1),
    ('similarity', 'small', 0), ('similarity', 'large', 1), ('probability', 'large', 1)])
def test_check_reports_each_changed_decision(key, value, count):
    report = recorded()
    assert differences(report, recorded()) == []
    row = next(r for r in report['predictions'] if r['semantic'])
    row[key] = value if value not in ('small', 'large') else row[key] + TOLERANCE * (.1 if value == 'small' else 2)
    assert len(differences(report, recorded())) == count
    shorter = copy.deepcopy(recorded())
    shorter['predictions'].pop()
    assert '45 cases instead of 46' in differences(shorter, recorded())[0]


@pytest.mark.model
def test_recorded_results_are_reproduced():
    assert differences(run(), recorded()) == []

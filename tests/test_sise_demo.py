"""Presentation acceptance test. No model download in the default suite."""
import json

import pytest

from db import connect
from scripts.sise_demo import run


def test_connected_presentation(tmp_path, monkeypatch):
    monkeypatch.delenv('HELPWISE_AUDIT_KEY_FILE', raising=False)
    folder = tmp_path / 'evidence'
    report = run(folder, replay=True)
    assert report == json.loads((folder / 'report.json').read_text(encoding='utf-8'))
    assert report['mode'].startswith('REPLAY')
    first, alarm, refused, passed = report['cycles']
    assert first['metrics']['escalation_rate'] == 4/5 and not first['alarms']
    assert alarm['metrics']['escalation_rate'] == 5/6 and alarm['alarms'] == ['escalation_rate']
    assert refused['source'] == passed['source'] == 'recovery'
    assert passed['counts']['total'] == 46 and not passed['alarms']
    assert report['audit']['verified'] and report['audit']['linked_reviews'] == 1
    with connect(folder / 'demo.db') as db:
        assert [r[0] for r in db.execute('SELECT approved FROM recoveries ORDER BY id')] == [0, 1]
        assert [r[0] for r in db.execute('SELECT method FROM recommendations ORDER BY id')] == [
            'model', 'model', 'rules', 'rules', 'model']
        assert db.execute('SELECT status FROM alerts').fetchone()[0] == 'resolved'
    with pytest.raises(FileExistsError):
        run(folder, replay=True)

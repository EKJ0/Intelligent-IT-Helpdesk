from threading import Event
from time import monotonic

import pytest

from db import connect
from smart.adapter import SemanticAdapter


def test_contract(app, retriever, known_issue):
    with app.app_context():
        result = retriever.retrieve(known_issue)
    assert result.article_id == result.article_version == 1
    assert result.raw_similarity == pytest.approx(1)
    assert result.calibrated_confidence is None
    assert result.model_version == 'stand-in'
    assert result.latency_ms >= 0 and result.explanation
    assert result.error_status is None


@pytest.mark.parametrize('value', [None, '', '   ', 7])
def test_missing_input(value):
    adapter = SemanticAdapter('stub', lambda: pytest.fail('Unexpected catalog read'))
    result = adapter.retrieve(value)
    assert result.error_status == 'missing_input'
    assert result.article_id is result.raw_similarity is result.calibrated_confidence is None


@pytest.mark.parametrize('bad', [None, [], [[0, 0]], [[float('nan'), 1]],
                                 [[float('inf'), 1]], [[1]], [[1, 0], [1, 0]]])
def test_invalid_query_output(app, retriever, bad):
    with app.app_context():
        retriever.rebuild_index()
        retriever.load_model().encode = lambda *args, **kwargs: bad
        result = retriever.retrieve('test')
    assert result.error_status == 'invalid_output'
    assert result.article_id is result.raw_similarity is None


def test_timeout_limits_concurrency_and_recovers(app, retriever, known_issue):
    release = Event()
    calls = []
    model = retriever.load_model()

    def slow_load():
        calls.append(1)
        release.wait(5)
        return model

    with app.app_context():
        retriever.load_model = slow_load
        retriever.timeout_seconds = .1
        start = monotonic()
        try:
            for _ in range(2):
                assert retriever.retrieve(known_issue).error_status == 'timeout'
            assert monotonic() - start < 2
            assert len(calls) == 1
            with pytest.raises(TimeoutError):
                retriever.rebuild_index()
        finally:
            release.set()
        retriever.timeout_seconds = 5
        assert retriever.retrieve(known_issue).article_id == 1


def test_offline_uses_approved_rule_without_model_score(app, student, retriever):
    def offline():
        raise OSError('private details')

    retriever.load_model = offline
    issue = 'My university VPN disconnects every five minutes.'
    with app.app_context():
        failure = retriever.retrieve(issue)
        assert failure.error_status == 'unavailable'
        assert 'private details' not in failure.explanation
    response = student.post('/api/tickets', json={'description': issue}).json
    assert response['article']['id'] == 1 and response['similarity'] is None
    with app.app_context(), connect() as conn:
        assert tuple(conn.execute('SELECT method, similarity FROM recommendations').fetchone()) == ('rules', None)
        conn.execute('UPDATE articles SET approved=0 WHERE id=1')
    assert student.post('/api/tickets', json={'description': issue}).json['article'] is None

def test_negative_cosine_and_model_revision(monkeypatch):
    import sys
    from types import SimpleNamespace

    class Model:
        def __getitem__(self, index):
            return SimpleNamespace(auto_model=SimpleNamespace(config=SimpleNamespace(_commit_hash='abc')))

        def encode(self, texts, normalize_embeddings):
            return [[-2, 0]] if texts == ['query'] else [[3, 0]]

    monkeypatch.setitem(sys.modules, 'sentence_transformers',
                        SimpleNamespace(SentenceTransformer=lambda name: Model()))
    rows = [dict(id=3, version=2, category='IT', title='Printer', content='Paper')]
    result = SemanticAdapter('test-model', lambda: rows).retrieve('query')
    assert result.model_version == 'test-model@abc'
    assert result.raw_similarity == -1
    assert result.calibrated_confidence is None

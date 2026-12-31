"""The contract between the application and any article model.

The same checks run for the stand-ins of the fast tests and, with `pytest -m model`, for the
pretrained model. A stand-in therefore cannot behave in a way that the real model does not.
"""
import math

import pytest

from config import Settings
from db import connect
from scripts.alarm_scenario import VPN, RecordedModel
from smart.adapter import RetrievalResult
from smart.retrieval import Retriever

ERRORS = {'missing_input', 'unavailable', 'timeout', 'no_match', 'invalid_output'}


@pytest.fixture(scope='module')
def pretrained():
    return Retriever(Settings().model_name, timeout_seconds=300)


@pytest.fixture(params=['word count', 'recorded', pytest.param('pretrained', marks=pytest.mark.model)])
def adapter(request, app, retriever):
    with app.app_context():
        yield {'word count': lambda: retriever, 'recorded': RecordedModel,
               'pretrained': lambda: request.getfixturevalue('pretrained')}[request.param]()


def check(result):
    assert isinstance(result, RetrievalResult)
    assert result.explanation and isinstance(result.model_version, str)
    assert math.isfinite(result.latency_ms) and result.latency_ms >= 0
    if result.error_status:
        assert result.error_status in ERRORS
        assert result.article_id is result.article_version is result.raw_similarity is None
        assert result.calibrated_confidence is None
    else:
        assert type(result.raw_similarity) is float and -1 <= result.raw_similarity <= 1
        with connect() as db:
            assert db.execute('SELECT approved FROM articles WHERE id=? AND version=?',
                              (result.article_id, result.article_version)).fetchone()[0] == 1
        # A similarity is never presented as a probability.
        assert result.calibrated_confidence is None and result.calibration_status == 'uncalibrated'
    return result


def test_match(adapter):
    assert adapter.rebuild_index() > 0
    first, second = check(adapter.retrieve(VPN)), check(adapter.retrieve(VPN))
    assert first.article_id == second.article_id == 1
    assert first.raw_similarity == pytest.approx(second.raw_similarity)


def test_excluded_article_is_never_returned(adapter):
    assert check(adapter.retrieve(VPN, exclude=[1])).article_id != 1
    assert check(adapter.retrieve(VPN, exclude=range(1, 100))).error_status


@pytest.mark.parametrize('text', ['', '   ', None, 5])
def test_unusable_text_is_an_error_and_not_an_exception(adapter, text):
    assert check(adapter.retrieve(text)).error_status

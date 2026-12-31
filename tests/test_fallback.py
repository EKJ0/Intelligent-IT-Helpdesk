"""The model fails or is unsure: the ticket is saved, and the rules or a person take over."""
import sys
from threading import Event

import pytest

from db import connect
from scripts.stand_in_model import WordCountModel
from smart.retrieval import Retriever

VPN = 'My university VPN disconnects every five minutes.'  # Rule for article 1
UNKNOWN = 'The purple lamp above the staircase hums all day.'  # No rule


@pytest.fixture
def ask(student):
    def send(description):
        response = student.post('/api/tickets', json={'description': description})
        assert response.status_code == 201
        return response.json
    return send


def check_fallback(ask, sign_in, settings):
    """The rules help where they can. Otherwise a person decides."""
    by_rule, by_person = ask(VPN), ask(UNKNOWN)
    assert (by_rule['article']['id'], by_rule['similarity']) == (1, None)
    assert by_person['article'] is None and by_person['review'] == 'pending'
    review, = sign_in('agent@example.test', 'agent').get('/api/reviews').json
    assert (review['ticket_id'], review['reasons']) == (by_person['ticket_id'], ['no_recommendation'])
    with connect(settings.database) as db:
        assert db.execute('SELECT count(*) FROM tickets').fetchone()[0] == 2
        # A missing answer stays missing. It must not count as a similarity of zero.
        assert {tuple(r) for r in db.execute('SELECT top_id,similarity FROM prediction_log')} == {(None, None)}


def test_model_does_not_answer_in_time(ask, sign_in, retriever, settings):
    release = Event()

    def hanging():
        release.wait(30)
        return WordCountModel()
    retriever.load_model, retriever.timeout_seconds = hanging, .05
    try:
        check_fallback(ask, sign_in, settings)
    finally:
        release.set()


def test_model_package_is_missing(app, ask, sign_in, settings, monkeypatch):
    monkeypatch.setitem(sys.modules, 'sentence_transformers', None)  # The import fails
    app.extensions['retriever'] = Retriever('any-model')
    check_fallback(ask, sign_in, settings)


@pytest.mark.parametrize('broken', [lambda *a, **k: [[float('nan')] * 3], lambda *a, **k: 1 / 0,
                                    lambda *a, **k: 'no numbers'], ids=['NaN', 'exception', 'text'])
def test_model_gives_unusable_output(ask, sign_in, retriever, settings, broken):
    retriever.load_model().encode = broken
    check_fallback(ask, sign_in, settings)


def test_model_recovers_without_a_restart(ask, retriever):
    working, retriever.load_model = retriever.load_model, lambda: 1 / 0
    assert ask(VPN)['similarity'] is None
    retriever.load_model = working
    with_model = 'VPN disconnects repeatedly Check whether your internet connection is stable'
    assert ask(with_model)['similarity'] is not None


def test_low_confidence_waits_for_a_person(app, ask, sign_in, known_issue):
    """The same text and the same answer of the model. Only the limit is different."""
    assert ask(known_issue)['article']['id'] == 1
    app.config['SIMILARITY_THRESHOLD'] = 1.01  # The similarity is 1
    unsure = ask(known_issue)
    assert unsure['article'] is None and unsure['status'] == 'escalated'
    review, = sign_in('agent@example.test', 'agent').get('/api/reviews').json
    assert review['reasons'] == ['low_confidence']

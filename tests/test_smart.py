"""Retrieval with approved articles and the real model. Alarms and recovery: test_alarms.py."""
import pytest

from config import Settings
from db import connect
from smart.retrieval import Retriever


def test_only_approved_articles_are_retrieved(app, retriever, known_issue):
    with app.app_context():
        assert retriever.retrieve(known_issue).article_id == 1
        with connect() as conn:
            conn.execute('UPDATE articles SET approved=0 WHERE id=1')
        retriever.rebuild_index()
        assert retriever.retrieve(known_issue).article_id != 1
        with connect() as conn:
            conn.execute('UPDATE articles SET approved=0')
        retriever.rebuild_index()
        assert retriever.retrieve(known_issue).error_status == 'no_match'


@pytest.mark.model
def test_real_model_finds_the_vpn_article(app):
    with app.app_context():
        result = Retriever(Settings.from_env().model_name, timeout_seconds=300).retrieve(
            'My university VPN disconnects every five minutes.')
    assert result.article_id == 1
    assert result.raw_similarity >= 0.70

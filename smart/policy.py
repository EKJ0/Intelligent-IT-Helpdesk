"""Governance rules: may the AI be used, and is a suggestion good enough to show?"""
import logging

from db import connect
from smart.fallback import manual_handoff

log = logging.getLogger(__name__)


def degraded():
    """True while AI recommendations are switched off."""
    with connect() as conn:
        return conn.execute(
            "SELECT value FROM settings WHERE key='degraded'").fetchone()[0] == '1'


def set_degraded(flag):
    with connect() as conn:
        conn.execute("UPDATE settings SET value=? WHERE key='degraded'",
                     ('1' if flag else '0',))


def decide(retriever, description, threshold):
    """Suggest an approved article, or hand the ticket over to staff."""
    if degraded():
        return manual_handoff('AI degraded; human routing active')
    try:
        article_id, similarity = retriever.retrieve(description)
    except Exception as exc:
        # Model unavailable: keep the conventional helpdesk working.
        log.warning('Article retrieval failed', exc_info=True)
        return manual_handoff(f'AI unavailable ({type(exc).__name__}); ticket escalated safely.')
    if article_id is None or similarity < threshold:
        return manual_handoff(similarity=similarity)
    return {'status': 'solution_suggested', 'article_id': article_id,
            'similarity': similarity, 'notice': None}

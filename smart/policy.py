"""Governance rules: may the AI be used, and is a suggestion good enough to show?"""
import logging
import math

from db import connect
from smart.adapter import RetrievalResult
from smart.fallback import deterministic_fallback, manual_handoff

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
        result = retriever.retrieve(description)
        if not isinstance(result, RetrievalResult):
            raise ValueError('Unexpected adapter response')
        if result.error_status:
            return deterministic_fallback(description, result.explanation)
        score = result.raw_similarity
        if (type(result.article_id) is not int or result.article_id <= 0
                or type(result.article_version) is not int or result.article_version <= 0
                or type(score) not in (float, int) or not math.isfinite(score)
                or not -1 <= score <= 1):
            raise ValueError('Invalid retrieval match')
    except Exception:
        log.warning('Article retrieval failed', exc_info=True)
        return deterministic_fallback(description, 'AI unavailable.')
    if not score >= threshold:
        return deterministic_fallback(description, similarity=score)
    return {'status': 'solution_suggested', 'article_id': result.article_id,
            'article_version': result.article_version, 'method': 'model',
            'similarity': score, 'notice': None}

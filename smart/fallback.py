"""Deterministic routing when semantic search cannot recommend an article."""
import baseline
from smart.retrieval import approved_articles


def manual_handoff(notice=None, similarity=None):
    """Send the ticket to staff without an article."""
    return {'status': 'escalated', 'article_id': None, 'similarity': similarity,
            'notice': notice}


def deterministic_fallback(description, notice=None, similarity=None):
    if not isinstance(description, str) or not description.strip():
        return manual_handoff(notice)
    rows = approved_articles()
    decision = baseline.decide(description, rows)
    if decision['action'] != 'article':
        return manual_handoff(notice, similarity)
    row = next(r for r in rows if r['id'] == decision['article_id'])
    return {'status': 'solution_suggested', 'article_id': row['id'],
            'article_version': row['version'], 'method': 'rules',
            'similarity': None, 'notice': 'Suggested by the helpdesk rules.'}

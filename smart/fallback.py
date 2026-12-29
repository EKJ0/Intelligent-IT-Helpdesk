"""Handoff to a person when no article can be suggested. Needs neither model nor rules."""


def manual_handoff(notice=None, similarity=None):
    """Send the ticket to human review without an article."""
    return {'status': 'escalated', 'article_id': None, 'similarity': similarity, 'notice': notice,
            'review': dict(reasons=['no_recommendation'], explanation=notice or 'No suggestion.',
                           article_id=None, article_version=None, method=None,
                           similarity=similarity, confidence=None, model_version=None)}

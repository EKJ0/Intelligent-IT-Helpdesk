"""Manual handoff that works without the model. Keyword hints (SR-03) are not built yet."""


def manual_handoff(notice=None, similarity=None):
    """Send the ticket to staff without an article."""
    return {'status': 'escalated', 'article_id': None, 'similarity': similarity,
            'notice': notice}

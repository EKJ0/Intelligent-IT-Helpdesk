"""Manual handoff that works without the model. The keyword rules (SR-03) are in baseline.py
and are not connected to the AI demo, so both can be compared separately."""


def manual_handoff(notice=None, similarity=None):
    """Send the ticket to staff without an article."""
    return {'status': 'escalated', 'article_id': None, 'similarity': similarity,
            'notice': notice}

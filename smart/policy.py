"""Decision engine: may an article be shown, or must a person look at it first (SR-04)?"""
import logging
import math
import random
from time import perf_counter

import baseline
from db import connect
from smart.adapter import RetrievalResult
from smart.fallback import manual_handoff
from smart.retrieval import approved_articles

log = logging.getLogger(__name__)

HELD = 'A person from IT support checks this request before an article is shown.'
PAUSED = 'AI recommendations are paused.'


def degraded():
    """True while AI recommendations are switched off."""
    with connect() as conn:
        return conn.execute(
            "SELECT value FROM settings WHERE key='degraded'").fetchone()[0] == '1'


def ask_model(retriever, description, exclude=()):
    """Return (result, None), or (None, explanation) if there is no usable answer."""
    try:
        result = retriever.retrieve(description, exclude=exclude)
        if not isinstance(result, RetrievalResult):
            raise ValueError('Unexpected adapter response')
        if result.error_status:
            return None, result.explanation
        score = result.raw_similarity
        if (type(result.article_id) is not int or result.article_id <= 0
                or type(result.article_version) is not int or result.article_version <= 0
                or type(score) not in (float, int) or not math.isfinite(score)
                or not -1 <= score <= 1):
            raise ValueError('Invalid retrieval match')
        return result, None
    except Exception:
        log.warning('Article retrieval failed', exc_info=True)
        return None, 'AI unavailable.'


def decide(retriever, description, threshold, incident=None, spot_check_rate=0):
    """Show a safe and certain article, or hold it back for human review.

    While the AI is switched off, the rules decide without calling the model (SR-10).
    `incident` is the earlier feedback on the same incident, see signals.incident.
    Failed articles are left out, and any earlier failure or wish for a person needs a review.
    """
    return assess(None if degraded() else retriever, description, threshold, incident, spot_check_rate)


def assess(retriever, description, threshold, incident=None, spot_check_rate=0, articles=None):
    """Make the decision. Without a retriever only the rules are used.

    `articles` replaces the approved articles of the database, for the offline evaluation.
    """
    incident = incident or dict(failed_articles=[], human_requested=False, failures=0)
    failed = incident['failed_articles']
    if retriever is None:
        result, problem, measurement = None, PAUSED, dict(status='paused')
    else:
        start = perf_counter()
        result, problem = ask_model(retriever, description, failed)
        measurement = dict(latency_ms=(perf_counter() - start) * 1000,
                           status='matched' if result else 'unavailable',
                           model_version=getattr(retriever, 'model_version', None))
    if result:
        measurement.update(top_id=result.article_id, similarity=result.raw_similarity,
                           model_version=result.model_version,
                           probability=result.calibrated_confidence)
    rows = [r for r in (approved_articles() if articles is None else articles) if r['id'] not in failed]
    rules = baseline.decide(description, rows)
    by_rule = next((r for r in rows if r['id'] == rules['article_id']), None)
    by_model = result and next((r for r in rows if (r['id'], r['version']) ==
                                (result.article_id, result.article_version)), None)
    certain = bool(by_model) and result.raw_similarity >= threshold
    # An unsure model may not hold back an article that the rules name on their own.
    confirmed = bool(by_model and by_rule) and by_model['id'] == by_rule['id']

    # The rules replace the model when it failed or is uncertain.
    if certain:
        article, method = by_model, 'model'
    elif by_rule:
        article, method = by_rule, 'rules'
    else:
        article, method = by_model, 'model' if by_model else None

    reasons = []
    if rules['rule'].startswith('S') and rules['rule'] != 'S7':
        reasons.append('unsafe')
    elif article and not baseline.is_low_risk(article):
        reasons.append('unsafe')
    if result and not certain and not confirmed:
        reasons.append('low_confidence')
    if rules['rule'] == 'S7' or incident['failures'] or (certain and by_rule and by_rule['id'] != by_model['id']):
        reasons.append('contested')
    if incident['human_requested']:
        reasons.append('human_requested')
    if not article:
        reasons.append('no_recommendation')
    if not reasons and random.random() < spot_check_rate:
        reasons.append('spot_check')

    model_text = (f'Model: article {result.article_id}, similarity {result.raw_similarity:.2f}, '
                  f'limit {threshold:.2f}.' if result else f'Model: {problem}')
    explanation = (f"{model_text} Rules: {rules['rule']}, {rules['reason']}"
                   f"{' (article %d)' % by_rule['id'] if by_rule else ''}. "
                   f"Earlier failed solutions for this incident: {incident['failures']}. "
                   f"Excluded articles: {', '.join(map(str, failed)) or 'none'}.")
    similarity = result.raw_similarity if result else None
    if not reasons:
        return {'status': 'solution_suggested', 'article_id': article['id'],
                'measurement': measurement,
                'article_version': article['version'], 'method': method,
                'similarity': similarity if method == 'model' else None,
                'notice': None if method == 'model' else
                (PAUSED + ' ' if retriever is None else '') + 'Suggested by the helpdesk rules.'}
    notice = f'{problem} {HELD}' if problem else HELD
    return dict(manual_handoff(notice, similarity), measurement=measurement, review=dict(
        reasons=reasons, explanation=explanation, method=method, similarity=similarity,
        article_id=article['id'] if article else None,
        article_version=article['version'] if article else None,
        confidence=result.calibrated_confidence if result else None,
        model_version=result.model_version if result else None))

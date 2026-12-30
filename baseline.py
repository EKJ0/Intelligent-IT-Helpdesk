"""Rule-based baseline without AI. The same text and articles always give the same decision.

It needs only the standard library and returns a decision. It never changes tickets,
accounts or devices. The rules are in baseline_rules.json and explained in docs/06_baseline.md.
"""
import json
import re
import unicodedata
from pathlib import Path

RULES = json.loads(Path(__file__).with_name('baseline_rules.json').read_text(encoding='utf-8'))
GENERAL_QUEUE = 'General IT support'
SECURITY_QUEUE = 'IT security and accounts'
QUEUES = [*RULES['topics'], SECURITY_QUEUE, GENERAL_QUEUE]


def normalise(text):
    """Lower case, no apostrophes, single spaces. "Wi-Fi can't" becomes " wi fi cant "."""
    text = re.sub(r"['’‘`´]", '', unicodedata.normalize('NFKC', text).casefold())
    return ' ' + ' '.join(re.findall(r'[^\W_]+', text)) + ' '


def contains(text, phrases):
    """True if one phrase occurs as whole words. "@name" stands for a shared word list."""
    return any(contains(text, RULES['words'][p[1:]]) if p.startswith('@') else f' {p} ' in text
               for p in phrases)


def matches(text, rule):
    return (all(contains(text, group) for group in rule['all'])
            and not contains(text, rule.get('none', [])))


def is_low_risk(article):
    """True if the team judged exactly this version of the article as low risk."""
    return any((r['article_id'], r['article_version'], r['title']) ==
               (article['id'], article['version'], article['title']) for r in RULES['article_rules'])


def decide(text, articles):
    """Choose one approved article or a human support queue.

    `articles` holds the approved articles, each with id, version and title.
    """
    # Masking a credential can remove the original S1 phrase "my password is".
    disclosed = '[REDACTED]' in text
    text = normalise(text)
    topics = [name for name, phrases in RULES['topics'].items() if contains(text, phrases)]
    queue = topics[0] if len(topics) == 1 else GENERAL_QUEUE

    def human(rule, reason, target=queue):
        return {'action': 'human', 'article_id': None, 'queue': target, 'rule': rule, 'reason': reason}

    # Safety first: these cases never get an article.
    for rule in RULES['stop_rules']:
        if (disclosed and rule['id'] == 'S1') or matches(text, rule):
            return human(rule['id'], rule['reason'], rule.get('queue', queue))
    if not topics:
        return human('H1', 'No known topic')
    if len(topics) > 1:
        return human('H2', 'More than one topic')
    found = [rule for rule in RULES['article_rules'] if matches(text, rule)]
    if len(found) != 1:
        return human('H3', 'No article rule matches' if not found else 'More than one article rule matches')
    rule = found[0]
    expected = (rule['article_id'], rule['article_version'], rule['title'])
    if expected not in [(a['id'], a['version'], a['title']) for a in articles]:
        return human('H4', 'The article is withdrawn, changed or already failed for this incident')
    return {'action': 'article', 'article_id': rule['article_id'], 'queue': queue,
            'rule': rule['id'], 'reason': 'All conditions of one article rule are met'}

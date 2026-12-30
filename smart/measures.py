"""Pure cycle calculations. A label is an article ID, 'human', or None (unknown)."""
from bisect import bisect_right
from math import ceil, isfinite, log

from config import MONITOR_LIMITS

CUTS = (.2, .4, .6, .8)
MINIMUM = dict(fpr=5, recall=5, ece=5, escalation_rate=5, psi=30, p95_ms=20)


def valid(x, low, high):
    return type(x) in (int, float) and isfinite(x) and low <= x <= high


def histogram(scores):
    counts = [0] * (len(CUTS) + 1)
    for score in scores:
        if valid(score, -1, 1):
            counts[bisect_right(CUTS, score)] += 1
    return counts


def stability(reference, current):
    """Jeffreys half-count smoothing on both raw similarity histograms."""
    def shares(counts):
        total = sum(counts) + 0.5 * len(counts)
        return [(n + 0.5) / total for n in counts]

    return sum((q - p) * log(q / p)
               for p, q in zip(shares(reference), shares(current), strict=True))


def calculate(rows, reference):
    negative = [r for r in rows if r['label'] == 'human']
    positive = [r for r in rows if type(r['label']) is int and r['label'] > 0]
    offers = [r for r in rows if r['issued_id'] is not None]
    counts = dict(total=len(rows), positive=len(positive), negative=len(negative),
                  unknown=len(rows) - len(positive) - len(negative),
                  false_offers=sum(r['issued_id'] is not None for r in negative),
                  hits=sum(r['issued_id'] == r['label'] for r in positive),
                  issued=len(offers), escalations=len(rows) - len(offers)
                  + sum(r.get('next_action') == 'handed_to_staff' for r in offers))
    # Only the probability attached to the actual model recommendation is eligible.
    gaps = [0.] * (len(CUTS) + 1)
    sizes = [0] * len(gaps)
    for row in positive + negative:
        p = row.get('probability')
        if (row['issued_id'] is not None and row['issued_id'] == row.get('top_id')
                and valid(p, 0, 1)):
            i = bisect_right(CUTS, p)
            sizes[i] += 1
            gaps[i] += p - (row['issued_id'] == row['label'])

    current = histogram(r.get('similarity') for r in rows)
    times = sorted(r['latency_ms'] for r in rows if valid(r.get('latency_ms'), 0, float('inf')))
    samples = dict(fpr=len(negative), recall=len(positive), ece=sum(sizes),
                   escalation_rate=len(rows), psi=sum(current), p95_ms=len(times))
    missing = {k: 'insufficient_samples' for k, n in samples.items() if n < MINIMUM[k]}
    if sum(reference) < MINIMUM['psi']:
        missing['psi'] = 'insufficient_reference'
    metrics = dict(
        fpr=None if 'fpr' in missing else counts['false_offers'] / len(negative),
        recall=None if 'recall' in missing else counts['hits'] / len(positive),
        ece=None if 'ece' in missing else sum(map(abs, gaps)) / sum(sizes),
        escalation_rate=None if 'escalation_rate' in missing else counts['escalations'] / len(rows),
        psi=None if 'psi' in missing else stability(reference, current),
        p95_ms=None if 'p95_ms' in missing else times[ceil(.95 * len(times)) - 1])
    return dict(metrics=metrics, counts=counts, samples=samples, unavailable=missing,
                minimum=MINIMUM, ece_bins=sizes, psi_reference=reference, psi_current=current,
                cuts=CUTS)


def metric_alarms(metrics, limits=MONITOR_LIMITS):
    return [key for key, limit in limits.items() if metrics[key] is not None
            and (metrics[key] < limit if key == 'recall' else metrics[key] > limit)]

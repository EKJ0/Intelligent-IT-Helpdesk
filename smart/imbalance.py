"""Checks whether incoming tickets are spread unevenly (SR-14). Uses recorded events only."""
import json
from datetime import datetime, timedelta, timezone

from config import ROOT
from db import connect

REFERENCE = json.loads((ROOT / 'input_reference.json').read_text(encoding='utf-8'))
MIN_EXPECTED = 5  # A group can only count as missing if at least 5 tickets were expected


def check(counts, weights, min_sample, max_excess):
    """Compare group counts with the reference weights. Returns shares and flags."""
    total = sum(counts.values())
    groups, flags = [], []
    for name in [*weights, *sorted(set(counts) - set(weights))]:
        count = counts.get(name, 0)
        expected = weights.get(name, 0) / sum(weights.values())
        share = count / total if total else 0
        groups.append(dict(name=name, count=count, share=round(share, 4), expected=round(expected, 4)))
        if total >= min_sample:
            if share - expected > max_excess:
                flags.append(dict(group=name, type='over_represented'))
            elif not count and expected * total >= MIN_EXPECTED:
                flags.append(dict(group=name, type='missing'))
    status = 'not_enough_data' if total < min_sample else 'imbalanced' if flags else 'balanced'
    return dict(status=status, sample_size=total, flags=flags, groups=groups)


def report(min_sample, window_days, max_excess):
    """Check categories and channels of the tickets submitted in the time window."""
    since = (datetime.now(timezone.utc) - timedelta(days=window_days)).isoformat()
    result = dict(basis='Computed from recorded submission events', reference=REFERENCE['basis'],
                  window_days=window_days, min_sample=min_sample, max_excess=max_excess)
    with connect() as db:
        for name, column in (('category', 't.support_queue'), ('channel', 's.source')):
            counts = dict(db.execute(f'''SELECT {column},count(*) FROM signals s
                JOIN tickets t ON t.id=s.ticket_id
                WHERE s.event_type='ticket_submitted' AND s.occurred_at>=? GROUP BY 1''', (since,)).fetchall())
            unknown = counts.pop(None, 0)
            result[name] = dict(check(counts, REFERENCE[name], min_sample, max_excess), unknown=unknown)
    result['imbalanced'] = any(result[k]['status'] == 'imbalanced' for k in ('category', 'channel'))
    return result

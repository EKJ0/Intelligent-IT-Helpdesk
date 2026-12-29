"""Alarm rules and dashboard data. The demo values are invented, not measured."""
from db import connect, now
from smart.policy import set_degraded

METRIC_LIMITS = {'accuracy': 0.75, 'wrong_high_confidence': 0.10,
                 'escalation': 0.40, 'feedback_coverage': 0.60}

# Cycle, accuracy, wrong with high confidence, escalation, feedback coverage
DEMO_CYCLES = [(1, .92, .04, .21, .88), (2, .89, .05, .23, .85), (3, .83, .06, .24, .84),
               (4, .68, .14, .43, .78), (5, .61, .19, .52, .72), (6, .85, .07, .29, .86)]


def metric_alarms(metrics):
    checks = {
        'accuracy_below_75_percent':
            metrics['accuracy'] < METRIC_LIMITS['accuracy'],
        'wrong_high_confidence_above_10_percent':
            metrics['wrong_high_confidence'] > METRIC_LIMITS['wrong_high_confidence'],
        'escalation_above_40_percent':
            metrics['escalation'] > METRIC_LIMITS['escalation'],
        'feedback_coverage_below_60_percent':
            metrics['feedback_coverage'] < METRIC_LIMITS['feedback_coverage'],
    }
    return [name for name, triggered in checks.items() if triggered]


def run_demo():
    """Load the invented time series and switch recommendations off."""
    with connect() as conn:
        conn.execute('DELETE FROM evaluations')
        conn.execute('DELETE FROM alerts')
        for cycle, accuracy, wrong, escalation, coverage in DEMO_CYCLES:
            alarms = metric_alarms(dict(accuracy=accuracy, wrong_high_confidence=wrong,
                                        escalation=escalation, feedback_coverage=coverage))
            conn.execute(
                'INSERT INTO evaluations(period,accuracy,wrong_high_confidence,escalation,'
                'feedback_coverage,alarm,created_at) VALUES (?,?,?,?,?,?,?)',
                (f'Cycle {cycle}', accuracy, wrong, escalation, coverage,
                 int(bool(alarms)), now()))
            if alarms:
                conn.execute('INSERT INTO alerts(detail,created_at) VALUES (?,?)',
                             (f'Cycle {cycle}: ' + ', '.join(alarms), now()))
    # Stay degraded until an administrator recovers the system.
    set_degraded(True)
    return len(DEMO_CYCLES)


def dashboard_data():
    with connect() as conn:
        return {
            'evaluations': [dict(r) for r in
                            conn.execute('SELECT * FROM evaluations ORDER BY id')],
            'alerts': [dict(r) for r in
                       conn.execute('SELECT * FROM alerts ORDER BY id DESC')],
        }

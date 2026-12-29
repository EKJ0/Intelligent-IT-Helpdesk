"""Decisions that need a person. Today this is only the demo recovery."""
from db import connect
from smart.policy import set_degraded


def recover_demo():
    """Classroom simulation: a real recovery must also require passing measures (SR-11)."""
    set_degraded(False)
    with connect() as conn:
        conn.execute('UPDATE alerts SET acknowledged=1')

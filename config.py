"""Settings of HelpWise AI, read from environment variables or a local .env file."""
import os
import secrets
from math import isfinite
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).parent

# The live application and the evaluation use the same version of the model.
MODEL_NAME = 'sentence-transformers/all-MiniLM-L6-v2'
MODEL_REVISION = '1110a243fdf4706b3f48f1d95db1a4f5529b4d41'

# Set for the complete decision process, see docs/10_monitoring.md
MONITOR_LIMITS = dict(fpr=0.0625, recall=0.65, ece=0.10, escalation_rate=0.65,
                      psi=0.25, p95_ms=500.0)


def monitoring_limits():
    limits = {}
    for key, default in MONITOR_LIMITS.items():
        name = 'HELPWISE_MONITOR_' + key.upper()
        value = _number(name, default, float)
        if not isfinite(value) or value < 0 or (key not in ('p95_ms', 'psi') and value > 1):
            raise ValueError(f'Invalid alarm limit for {name}')
        limits[key] = value
    return limits


def _number(name, default, kind):
    text = os.environ.get(name, '').strip()
    if not text:
        return default
    try:
        return kind(text)
    except ValueError:
        raise ValueError(f'{name} must be a number, but is {text!r}') from None


@dataclass(frozen=True)
class Settings:
    database: Path = ROOT / 'helpwise.db'
    model_name: str = MODEL_NAME
    similarity_threshold: float = 0.70  # Illustrative: validate before use in production
    spot_check_rate: float = 0.10  # Share of certain suggestions that a person checks first
    # Balance check of incoming tickets (SR-14). Team choices, see docs/08_feedback_and_balance.md.
    imbalance_min_sample: int = 50
    imbalance_window_days: int = 30
    imbalance_max_excess: float = 0.25
    # Addressees of monitoring alerts. Both need an administrator account to act.
    admin_email: str = 'manager@example.test'
    model_owner_email: str = 'owner@example.test'
    export_limit: int = 5  # Data exports for each account in one hour (SEC-05)
    host: str = '127.0.0.1'
    port: int = 5000
    # Signs the session cookie. A random key ends all sessions when the server restarts.
    secret_key: str = field(default_factory=secrets.token_hex, repr=False)
    https_only: bool = False
    monitor_limits: dict = field(default_factory=lambda: MONITOR_LIMITS.copy())

    @classmethod
    def from_env(cls):
        """Empty or missing variables keep the default value."""
        env = os.environ
        secret_key = env.get('HELPWISE_SECRET_KEY') or secrets.token_hex()
        if len(secret_key) < 32:
            raise ValueError('HELPWISE_SECRET_KEY must have at least 32 characters')
        https_only = env.get('HELPWISE_HTTPS_ONLY') or '0'
        if https_only not in ('0', '1'):
            raise ValueError('HELPWISE_HTTPS_ONLY must be 0 or 1')
        threshold = _number('HELPWISE_SIMILARITY_THRESHOLD', cls.similarity_threshold, float)
        spot_check_rate = _number('HELPWISE_SPOT_CHECK_RATE', cls.spot_check_rate, float)
        if not 0 < threshold <= 1 or not 0 <= spot_check_rate <= 1:
            raise ValueError('HELPWISE_SIMILARITY_THRESHOLD must be above 0 and at most 1, '
                             'HELPWISE_SPOT_CHECK_RATE from 0 to 1')
        min_sample = _number('HELPWISE_IMBALANCE_MIN_SAMPLE', cls.imbalance_min_sample, int)
        window_days = _number('HELPWISE_IMBALANCE_WINDOW_DAYS', cls.imbalance_window_days, int)
        max_excess = _number('HELPWISE_IMBALANCE_MAX_EXCESS', cls.imbalance_max_excess, float)
        if min_sample < 1 or not 1 <= window_days <= 3650 or not 0 < max_excess < 1:
            raise ValueError('HELPWISE_IMBALANCE_*: sample at least 1, days 1 to 3650, '
                             'excess between 0 and 1')
        export_limit = _number('HELPWISE_EXPORT_LIMIT', cls.export_limit, int)
        if not 1 <= export_limit <= 100:
            raise ValueError('HELPWISE_EXPORT_LIMIT must be from 1 to 100')
        return cls(
            export_limit=export_limit,
            monitor_limits=monitoring_limits(),
            imbalance_min_sample=min_sample,
            imbalance_window_days=window_days,
            imbalance_max_excess=max_excess,
            secret_key=secret_key,
            https_only=https_only == '1',
            database=Path(env.get('HELPWISE_DB') or cls.database),
            model_name=env.get('HELPWISE_MODEL') or cls.model_name,
            similarity_threshold=threshold,
            spot_check_rate=spot_check_rate,
            admin_email=env.get('HELPWISE_ADMIN_EMAIL') or cls.admin_email,
            model_owner_email=env.get('HELPWISE_MODEL_OWNER_EMAIL') or cls.model_owner_email,
            host=env.get('HELPWISE_HOST') or cls.host,
            port=_number('HELPWISE_PORT', cls.port, int),
        )

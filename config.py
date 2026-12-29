"""Settings of HelpWise AI, read from environment variables or a local .env file."""
import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).parent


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
    model_name: str = 'sentence-transformers/all-MiniLM-L6-v2'
    similarity_threshold: float = 0.70  # Illustrative: validate before use in production
    admin_token: str = ''
    host: str = '127.0.0.1'
    port: int = 5000

    @classmethod
    def from_env(cls):
        """Empty or missing variables keep the default value."""
        env = os.environ
        return cls(
            database=Path(env.get('HELPWISE_DB') or cls.database),
            model_name=env.get('HELPWISE_MODEL') or cls.model_name,
            similarity_threshold=_number('HELPWISE_SIMILARITY_THRESHOLD',
                                         cls.similarity_threshold, float),
            admin_token=env.get('HELPWISE_ADMIN_TOKEN', ''),
            host=env.get('HELPWISE_HOST') or cls.host,
            port=_number('HELPWISE_PORT', cls.port, int),
        )

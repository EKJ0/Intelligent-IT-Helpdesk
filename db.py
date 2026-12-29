"""SQLite access shared by the conventional service and the smart layer."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from flask import current_app

from config import ROOT


@contextmanager
def connect(path=None):
    """Open a connection, commit on success, roll back on error, and always close it."""
    conn = sqlite3.connect(path or current_app.config['DATABASE'])
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_db(path):
    """Create missing tables and load the articles once. Safe to run again."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as conn:
        conn.executescript((ROOT / 'schema.sql').read_text(encoding='utf-8'))
        if not conn.execute('SELECT COUNT(*) FROM articles').fetchone()[0]:
            seed = json.loads((ROOT / 'knowledge_base.json').read_text(encoding='utf-8'))
            conn.executemany(
                'INSERT INTO articles(id,category,title,content,approved) VALUES (?,?,?,?,1)',
                [(a['id'], a['category'], a['title'], a['content']) for a in seed])


def now():
    return datetime.now(timezone.utc).isoformat()

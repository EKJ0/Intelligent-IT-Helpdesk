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
    conn.execute('PRAGMA foreign_keys=ON')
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
        schema = (ROOT / 'schema.sql').read_text(encoding='utf-8')
        columns = {r['name'] for r in conn.execute('PRAGMA table_info(tickets)')}
        migrate = 'category' in columns and 'category_id' not in columns
        rename = 'ALTER TABLE tickets RENAME TO prototype_tickets;' if migrate else ''
        conn.executescript('BEGIN IMMEDIATE;' + rename + schema)
        if migrate:
            # Preserve historical values, including the old demo category, without
            # treating them as classifications of new conventional requests.
            conn.execute('INSERT OR IGNORE INTO categories(name) SELECT DISTINCT category FROM prototype_tickets')
            conn.execute('''INSERT INTO tickets
                (id,description,category_id,status,article_id,similarity,feedback,created_at)
                SELECT t.id,t.description,c.id,t.status,t.article_id,t.similarity,t.feedback,t.created_at
                FROM prototype_tickets t JOIN categories c ON c.name=t.category''')
            conn.execute('DROP TABLE prototype_tickets')
        elif columns and 'demo_owner' not in columns:
            # Older demo tickets keep no owner, so nobody can change them any more.
            conn.execute('ALTER TABLE tickets ADD COLUMN demo_owner TEXT COLLATE NOCASE')
        if not conn.execute('SELECT COUNT(*) FROM articles').fetchone()[0]:
            seed = json.loads((ROOT / 'knowledge_base.json').read_text(encoding='utf-8'))
            conn.executemany(
                'INSERT INTO articles(id,category,title,content,approved) VALUES (?,?,?,?,1)',
                [(a['id'], a['category'], a['title'], a['content']) for a in seed])

        if not conn.execute('SELECT 1 FROM categories LIMIT 1').fetchone() or migrate:
            conn.execute('INSERT OR IGNORE INTO categories(name) SELECT DISTINCT category FROM articles')


def now():
    return datetime.now(timezone.utc).isoformat()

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


def import_articles(conn, source, *, new_only=False):
    """Apply a catalog file, all or nothing."""
    return save_articles(conn, json.loads(source.read_text(encoding='utf-8')), new_only=new_only)


def save_articles(conn, rows, *, new_only=False):
    """Check all rows first. A changed article needs a higher version."""
    if not isinstance(rows, list) or not rows:
        raise ValueError('Expected a non-empty article list')
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or not all(
            type(row.get(k)) is int and 0 < row[k] < 2**63 for k in ('id', 'version')
        ):
            raise ValueError('Each article needs a positive integer ID and version')
        if row['id'] in seen:
            raise ValueError(f"Duplicate article ID {row['id']}")
        seen.add(row['id'])
        if type(row.get('approved')) is not bool or row.get('demo') is not True:
            raise ValueError(f"Article {row['id']} needs boolean approval and demo=true")
        if not all(isinstance(row.get(k), str) and row[k].strip()
                   for k in ('category', 'title', 'content')):
            raise ValueError(f"Article {row['id']} needs a category, title and content")

    changed = 0
    for row in rows:
        old = conn.execute('SELECT * FROM articles WHERE id=?', (row['id'],)).fetchone()
        if old and new_only:
            continue
        if old and old['version'] >= row['version']:
            if all(old[k] == row[k] for k in old.keys()):
                continue
            raise ValueError(f"Article {row['id']} requires a higher version")
        conn.execute("""
            INSERT INTO articles(id,category,title,content,approved,version,demo)
            VALUES (:id,:category,:title,:content,:approved,:version,:demo)
            ON CONFLICT(id) DO UPDATE SET category=excluded.category,title=excluded.title,
                content=excluded.content,approved=excluded.approved,version=excluded.version
        """, row)
        if row['approved']:
            conn.execute('INSERT OR IGNORE INTO categories(name) VALUES (?)', (row['category'],))
        changed += 1
    return changed


def init_db(path):
    """Create missing tables and load the articles once. Safe to run again."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as conn:
        schema = (ROOT / 'schema.sql').read_text(encoding='utf-8')
        columns = {r['name'] for r in conn.execute('PRAGMA table_info(tickets)')}
        migrate = 'category' in columns and 'category_id' not in columns
        rename = 'ALTER TABLE tickets RENAME TO prototype_tickets;' if migrate else ''
        article_columns = {r['name'] for r in conn.execute('PRAGMA table_info(articles)')}
        legacy_articles = bool(article_columns) and 'version' not in article_columns
        if legacy_articles:
            rename += 'ALTER TABLE articles RENAME TO original_articles;'
        signals = conn.execute("SELECT sql FROM sqlite_master WHERE name='signals'").fetchone()
        old_signals = signals and 'human_requested' not in signals['sql']
        if old_signals:
            # SQLite cannot change a CHECK rule, so the table is created again.
            rename += ('ALTER TABLE signals RENAME TO original_signals;'
                       'DROP INDEX IF EXISTS submission_signal;DROP INDEX IF EXISTS incident_signals;')
        found = conn.execute("SELECT sql FROM sqlite_master WHERE name='recommendations'").fetchone()
        old_recommendations = found and "'human'" not in found['sql']
        if old_recommendations:
            # Keep the links from the feedback table while the table is created again.
            conn.execute('PRAGMA foreign_keys=OFF')
            conn.execute('PRAGMA legacy_alter_table=ON')
            rename += 'ALTER TABLE recommendations RENAME TO original_recommendations;'
        conn.executescript('BEGIN IMMEDIATE;' + rename + schema)
        if old_recommendations:
            conn.execute('INSERT INTO recommendations SELECT * FROM original_recommendations')
            conn.execute('DROP TABLE original_recommendations')
            if conn.execute('PRAGMA foreign_key_check').fetchone():
                raise RuntimeError('Migration of recommendations failed. Nothing was changed.')
        if old_signals:
            conn.execute('INSERT INTO signals SELECT * FROM original_signals')
            conn.execute('DROP TABLE original_signals')
        if legacy_articles:
            # Recreate the old table so omitted approval defaults to a draft.
            conn.execute('''INSERT INTO articles(id,category,title,content,approved)
                            SELECT id,category,title,content,approved FROM original_articles''')
            conn.execute('DROP TABLE original_articles')
        if not article_columns or legacy_articles:
            import_articles(conn, ROOT / 'knowledge_base.json', new_only=True)
        if migrate:
            # Preserve historical values, including the old demo category, without
            # treating them as classifications of new conventional requests.
            conn.execute('INSERT OR IGNORE INTO categories(name) SELECT DISTINCT category FROM prototype_tickets')
            conn.execute('''INSERT INTO tickets
                (id,description,category_id,status,article_id,similarity,feedback,created_at)
                SELECT t.id,t.description,c.id,t.status,t.article_id,t.similarity,t.feedback,t.created_at
                FROM prototype_tickets t JOIN categories c ON c.name=t.category''')
            conn.execute('DROP TABLE prototype_tickets')
        elif columns:
            # Older demo tickets keep no owner, so nobody can change them any more.
            for name, kind in (('demo_owner', 'TEXT COLLATE NOCASE'), ('support_queue', 'TEXT'),
                               ('baseline_rule', 'TEXT')):
                if name not in columns:
                    conn.execute(f'ALTER TABLE tickets ADD COLUMN {name} {kind}')
        alert_columns = {r['name'] for r in conn.execute('PRAGMA table_info(alerts)')}
        if 'status' not in alert_columns:
            for definition in ('cycle_id INTEGER REFERENCES monitoring_cycles(id)', 'measures TEXT',
                               "recipient_role TEXT NOT NULL DEFAULT 'IT administrator'",
                               "recipient TEXT NOT NULL DEFAULT ''", "status TEXT NOT NULL DEFAULT 'new'"):
                conn.execute('ALTER TABLE alerts ADD COLUMN ' + definition)
            conn.execute("UPDATE alerts SET status='resolved' WHERE acknowledged=1")
        # Waiting AI tickets from older versions also need a person.
        conn.execute('''INSERT INTO reviews(ticket_id,reasons,explanation,created_at)
            SELECT id,'no_decision','Ticket from an older version without a saved decision.',created_at
            FROM tickets WHERE status='escalated' AND demo_owner IS NOT NULL AND requester_email IS NULL
            AND id NOT IN (SELECT ticket_id FROM reviews)''')
        if legacy_articles or migrate or not conn.execute('SELECT 1 FROM categories LIMIT 1').fetchone():
            conn.execute('INSERT OR IGNORE INTO categories(name) SELECT DISTINCT category FROM articles WHERE approved=1')


def now():
    return datetime.now(timezone.utc).isoformat()

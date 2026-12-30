"""Knowledge base management for administrators (SR-05).

An edit is a new version. The model index is refreshed at the next request. A fixed rule belongs
to one version of an article, so an edited article always goes through the human review.
"""
import baseline
from db import connect, save_articles
from lifecycle import fields, identifier, require
from smart import audit

MAX_LENGTH = dict(category=80, title=200, content=5000)


def listing():
    with connect() as db:
        return [dict(r, approved=bool(r['approved']), demo=bool(r['demo']), low_risk=baseline.is_low_risk(r))
                for r in db.execute('SELECT * FROM articles ORDER BY category,title,id')]


def save(actor, data):
    """Create an article, or save an edit that is based on the current version."""
    fields(data, *MAX_LENGTH)
    values = {key: data[key].strip() for key in MAX_LENGTH}
    for key, limit in MAX_LENGTH.items():
        require(len(values[key]) <= limit, f'{key} can have at most {limit} characters')
    require(isinstance(data.get('approved'), bool), 'Boolean approved required')
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        old = None
        if data.get('id') is not None:
            old = db.execute('SELECT * FROM articles WHERE id=?', (identifier(data['id']),)).fetchone()
            require(old, 'Article not found', 404)
            require(data.get('version') == old['version'],
                    'Somebody else changed this article. Load the page again.', 409)
        row = dict(values, approved=data['approved'], demo=True,
                   id=old['id'] if old else db.execute('SELECT coalesce(max(id),0)+1 FROM articles').fetchone()[0],
                   version=old['version'] + 1 if old else 1)
        require(not old or any(old[k] != row[k] for k in (*MAX_LENGTH, 'approved')), 'Nothing was changed', 409)
        save_articles(db, [row])
        audit.catalog(db, actor, row, old)
    return dict(row, low_risk=baseline.is_low_risk(row))

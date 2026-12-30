"""SR-05 approved demo articles, versioned imports and index refresh."""
import json

import pytest

from config import ROOT
from db import connect, init_db


def article_text(article):
    return ' '.join(article[k] for k in ('category', 'title', 'content'))


def test_sr05_catalog_and_draft(app, retriever):
    articles = json.loads((ROOT / 'knowledge_base.json').read_text(encoding='utf-8'))
    assert len({row['id'] for row in articles}) == len(articles)
    approved = [row for row in articles if row['approved']]
    assert 0 < len(approved) < len(articles)
    assert {'Network', 'VPN', 'Moodle', 'Email', 'Microsoft Teams', 'Printer',
            'Account access', 'Software'} <= {row['category'] for row in approved}
    with app.app_context():
        for row in articles:
            assert row['demo'] is True and row['version'] >= 1
            match = retriever.retrieve(article_text(row)).article_id
            if row['approved']:
                assert match == row['id']
            else:
                assert match != row['id']


def test_sr05_withdrawal_without_restarting(app, student, known_issue):
    def submit():
        return student.post('/api/tickets', json={'description': known_issue}).json

    article = submit()['article']
    assert article['approved'] is True and article['demo'] is True and article['version'] == 1
    assert b'illustrative demo content' in student.get('/').data
    with app.app_context(), connect() as db:
        db.execute('UPDATE articles SET approved=0')
    result = submit()
    assert result['article'] is None and result['status'] == 'escalated'


def test_sr05_final_approval_check(app, student, retriever, known_issue, monkeypatch):
    def stale_match(description, exclude=()):
        with connect() as db:
            db.execute('UPDATE articles SET approved=0 WHERE id=1')
        from smart.adapter import RetrievalResult
        return RetrievalResult(1, 1., None, 'match', 'stub', 1., None, 1)

    monkeypatch.setattr(retriever, 'retrieve', stale_match)
    result = student.post('/api/tickets', json={'description': known_issue}).json
    assert result['article'] is None and result['status'] == 'escalated'
    with app.app_context(), connect() as db:
        ticket = db.execute('SELECT * FROM tickets WHERE id=?', (result['ticket_id'],)).fetchone()
        assert ticket['status'] == 'escalated' and ticket['article_id'] is None


def test_sr05_rebuild_access_and_failures(app, client, manager, retriever, monkeypatch):
    url = '/api/articles/rebuild'
    assert client.post(url).status_code == 401
    assert manager.post(url, headers={'X-CSRF-Token': 'wrong'}).status_code == 403
    assert manager.post(url).json == {'indexed': 17}
    assert b'Rebuild article index' in manager.get('/').data

    def unavailable():
        raise RuntimeError('offline')

    monkeypatch.setattr(retriever, 'load_model', unavailable)
    assert manager.post(url).status_code == 503
    with app.app_context(), connect() as db:
        db.execute('UPDATE articles SET approved=0')
    assert manager.post(url).json == {'indexed': 0}


def test_sr05_versioned_import_and_refresh(app, retriever, tmp_path):
    source = tmp_path / 'updates.json'
    runner = app.test_cli_runner()

    def publish(*rows):
        source.write_text(json.dumps(rows), encoding='utf-8')
        return runner.invoke(args=['import-articles', '--source', str(source)])

    draft = dict(id=18, version=2, category='Moodle', title='Resuming a quiz',
                 content='Example quiz interruption guidance.', approved=True, demo=True)
    text = article_text(draft)
    with app.app_context():
        assert retriever.retrieve(text).article_id != 18
        assert publish(draft).exit_code == 0
        assert retriever.retrieve(text).article_id == 18
        assert '0 articles changed' in publish(draft).output
        revised = dict(draft, title='Edited quiz title', version=3)
        conflict = dict(draft, id=1, version=1)
        assert publish(revised, conflict).exit_code != 0
        with connect() as db:
            assert db.execute('SELECT version FROM articles WHERE id=18').fetchone()[0] == 2
        assert publish(dict(revised, approved=False)).exit_code == 0
        assert retriever.retrieve(text).article_id != 18
        assert publish(draft).exit_code != 0


@pytest.mark.parametrize('bad', [{'approved': 'false'}, {'version': 0}, {'demo': False}, {'title': ' '}])
def test_sr05_invalid_import(app, tmp_path, bad):
    source = tmp_path / 'bad.json'
    seed = json.loads((ROOT / 'knowledge_base.json').read_text(encoding='utf-8'))
    source.write_text(json.dumps([dict(seed[0], **bad)]), encoding='utf-8')
    result = app.test_cli_runner().invoke(args=['import-articles', '--source', str(source)])
    assert result.exit_code != 0


def test_sr05_migration_preserves_local_withdrawals(settings):
    with connect(settings.database) as db:
        db.execute('''CREATE TABLE articles(id INTEGER PRIMARY KEY, category TEXT, title TEXT,
                    content TEXT, approved INTEGER DEFAULT 1)''')
        db.execute("INSERT INTO articles VALUES(1,'VPN','Local edit','Local content',0)")
    init_db(settings.database)
    init_db(settings.database)
    with connect(settings.database) as db:
        row = db.execute('SELECT title,approved,version FROM articles WHERE id=1').fetchone()
        assert tuple(row) == ('Local edit', 0, 1)
        assert db.execute('SELECT count(*) FROM articles').fetchone()[0] == 18
        db.execute("INSERT INTO articles(id,category,title,content) VALUES(99,'VPN','New','Example')")
        assert db.execute('SELECT approved FROM articles WHERE id=99').fetchone()[0] == 0

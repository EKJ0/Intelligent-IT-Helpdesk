"""Settings, database initialisation, test isolation and the admin token."""
import base64
from dataclasses import replace

import pytest

from app import create_app
from config import Settings
from db import connect, init_db


def test_tests_use_a_temporary_database(app, tmp_path):
    assert app.config['DATABASE'] == tmp_path / 'test.db'
    assert app.config['DATABASE'] != Settings.database


def test_settings_come_from_the_environment(monkeypatch, tmp_path):
    monkeypatch.setenv('HELPWISE_DB', str(tmp_path / 'other.db'))
    monkeypatch.setenv('HELPWISE_SIMILARITY_THRESHOLD', '0.5')
    monkeypatch.setenv('HELPWISE_PORT', '')
    settings = Settings.from_env()
    assert settings.database == tmp_path / 'other.db'
    assert settings.similarity_threshold == 0.5
    assert settings.port == 5000
    monkeypatch.setenv('HELPWISE_PORT', 'abc')
    with pytest.raises(ValueError, match='HELPWISE_PORT'):
        Settings.from_env()


def test_init_db_keeps_existing_data(tmp_path):
    path = tmp_path / 'new' / 'helpwise.db'
    init_db(path)
    with connect(path) as conn:
        assert conn.execute('SELECT COUNT(*) FROM articles').fetchone()[0] == 6
        conn.execute("UPDATE articles SET title='Changed' WHERE id=1")
        conn.execute("UPDATE settings SET value='1' WHERE key='degraded'")
    init_db(path)
    with connect(path) as conn:
        assert conn.execute('SELECT title FROM articles WHERE id=1').fetchone()[0] == 'Changed'
        assert conn.execute('SELECT value FROM settings').fetchone()[0] == '1'
        assert conn.execute('SELECT COUNT(*) FROM articles').fetchone()[0] == 6


def test_failed_write_is_rolled_back(app):
    with app.app_context():
        with pytest.raises(RuntimeError):
            with connect() as conn:
                conn.execute('DELETE FROM articles')
                raise RuntimeError
        with connect() as conn:
            assert conn.execute('SELECT COUNT(*) FROM articles').fetchone()[0] == 6


def test_init_db_command(app):
    result = app.test_cli_runner().invoke(args=['init-db'])
    assert result.exit_code == 0
    assert 'Database ready' in result.output


@pytest.mark.parametrize('route', ['evaluate', 'recover'])
def test_admin_token_protects_demo_routes(settings, retriever, route):
    client = create_app(replace(settings, admin_token='secret'), retriever).test_client()

    def post(password=None):
        headers = {}
        if password:
            code = base64.b64encode(f'admin:{password}'.encode()).decode()
            headers['Authorization'] = f'Basic {code}'
        return client.post(f'/api/demo/{route}', headers=headers).status_code

    assert post() == 401
    assert post('wrong') == 401
    assert client.get('/health').json['ai_recommendations_enabled'] is True
    assert post('secret') == 200
    assert client.get('/api/dashboard').status_code == 200

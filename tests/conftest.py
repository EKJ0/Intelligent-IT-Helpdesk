"""Every test gets its own temporary database and a small stand-in for the model."""
import pytest
from werkzeug.security import generate_password_hash

import auth
from app import create_app
from auth import save_account
from config import Settings
from scripts.stand_in_model import WordCountModel
from smart.retrieval import Retriever


PASSWORD = 'synthetic-test-password'


@pytest.fixture(autouse=True)
def quick_password_hash(request, monkeypatch):
    """Test accounts use scrypt with a small cost. The tests of the sign-in keep the real cost."""
    if request.module.__name__ != 'test_auth':
        monkeypatch.setattr(auth, 'generate_password_hash',
                            lambda password: generate_password_hash(password, method='scrypt:1024:8:1'))


@pytest.fixture
def settings(tmp_path):
    return Settings(database=tmp_path / 'test.db', spot_check_rate=0)  # No random results


@pytest.fixture
def retriever():
    result = Retriever('stand-in')
    result.load_model = lambda model=WordCountModel(): model
    return result


@pytest.fixture
def app(settings, retriever):
    return create_app(settings, retriever)


@pytest.fixture
def client(app):
    """A visitor who is not signed in."""
    return app.test_client()


@pytest.fixture
def sign_in(app):
    """Create an account and return a client that signed in through the real route."""
    def start(email, role):
        with app.app_context():
            save_account(email, 'Test Person', role, PASSWORD)
        browser = app.test_client()
        response = browser.post('/api/auth/login', json={'email': email, 'password': PASSWORD})
        assert response.status_code == 200
        browser.environ_base['HTTP_X_CSRF_TOKEN'] = response.json['csrf_token']
        return browser
    return start


@pytest.fixture
def student(sign_in):
    return sign_in('sam@example.test', 'requester')


@pytest.fixture
def manager(sign_in):
    return sign_in('manager@example.test', 'manager')


@pytest.fixture
def known_issue(app):
    """A description that repeats the text of article 1, so it is always matched."""
    from db import connect
    with app.app_context(), connect() as conn:
        row = conn.execute('SELECT category,title,content FROM articles WHERE id=1').fetchone()
    return ' '.join(row)

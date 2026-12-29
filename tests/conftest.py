"""Every test gets its own temporary database and a small stand-in for the model."""
import re
import zlib

import numpy as np
import pytest

from app import create_app
from auth import save_account
from config import Settings
from smart.retrieval import Retriever


PASSWORD = 'synthetic-test-password'


class WordCountModel:
    """Stand-in for the pretrained model: texts with the same words are similar."""

    def encode(self, texts, normalize_embeddings=True):
        vectors = np.zeros((len(texts), 4096))
        for row, text in enumerate(texts):
            for word in re.findall('[a-z]+', text.lower()):
                vectors[row, zlib.crc32(word.encode()) % 4096] += 1
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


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

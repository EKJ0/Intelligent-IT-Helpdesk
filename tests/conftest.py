"""Every test gets its own temporary database and a small stand-in for the model."""
import re
import zlib

import numpy as np
import pytest

from app import create_app
from config import Settings
from smart.retrieval import Retriever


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
    return Settings(database=tmp_path / 'test.db')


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
    return app.test_client()


@pytest.fixture
def known_issue(app):
    """A description that repeats the text of article 1, so it is always matched."""
    from db import connect
    with app.app_context(), connect() as conn:
        row = conn.execute('SELECT category,title,content FROM articles WHERE id=1').fetchone()
    return ' '.join(row)

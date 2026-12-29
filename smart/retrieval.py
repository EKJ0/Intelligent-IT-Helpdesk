"""Adapter around the pretrained embedding model. Returns scores, takes no decisions."""
import numpy as np

from db import connect


class Retriever:
    """Finds the approved article that is closest in meaning to a ticket."""

    def __init__(self, model_name):
        self.model_name = model_name
        self._model = None
        self._vectors = None
        self._article_ids = []

    def load_model(self):
        """Load the model on first use, so the helpdesk also starts without it."""
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name)
        return self._model

    def rebuild_index(self):
        with connect() as conn:
            rows = conn.execute('SELECT * FROM articles WHERE approved=1 ORDER BY id').fetchall()
        if not rows:
            self._vectors, self._article_ids = None, []
            return
        texts = [f"{r['category']} {r['title']} {r['content']}" for r in rows]
        self._vectors = np.asarray(self.load_model().encode(texts, normalize_embeddings=True))
        self._article_ids = [r['id'] for r in rows]

    def retrieve(self, description):
        """Return (article ID, cosine similarity), or (None, 0.0) without articles."""
        if self._vectors is None:
            self.rebuild_index()
        if self._vectors is None:
            return None, 0.0
        query = self.load_model().encode([description], normalize_embeddings=True)[0]
        scores = self._vectors @ query
        best = int(np.argmax(scores))
        return self._article_ids[best], float(scores[best])

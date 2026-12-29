"""Adapter around the pretrained embedding model. Returns scores, takes no decisions."""
from threading import Lock

from db import connect


class Retriever:
    """Finds the approved article that is closest in meaning to a ticket."""

    def __init__(self, model_name):
        self.model_name = model_name
        self._model = None
        self._vectors = None
        self._articles = None
        self._lock = Lock()

    def load_model(self):
        """Load the model on first use, so the helpdesk also starts without it."""
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name)
        return self._model

    @staticmethod
    def _approved():
        # A full snapshot is small for this catalog and catches edits in other processes.
        with connect() as conn:
            return conn.execute("""SELECT id,version,category,title,content
                                   FROM articles WHERE approved=1 ORDER BY id""").fetchall()

    def _build(self, rows):
        import numpy as np  # Loaded on first use, so the helpdesk also starts without it
        vectors = None
        if rows:
            texts = [f"{r['category']} {r['title']} {r['content']}" for r in rows]
            vectors = np.asarray(self.load_model().encode(texts, normalize_embeddings=True))
            if vectors.ndim != 2 or len(vectors) != len(rows) or not np.isfinite(vectors).all():
                raise ValueError('Invalid article embeddings')
        # Publish only after the entire batch succeeds, under the same lock as reads.
        self._articles, self._vectors = rows, vectors
        return len(rows)

    def rebuild_index(self):
        """Force a fresh encoding of approved SQLite rows in this worker."""
        with self._lock:
            return self._build(self._approved())

    def retrieve(self, description):
        """Return (article ID, cosine similarity), or no match for an empty index."""
        import numpy as np
        with self._lock:
            rows = self._approved()
            if rows != self._articles:
                self._build(rows)
            if not rows:
                return None, 0.0
            query = self.load_model().encode([description], normalize_embeddings=True)[0]
            scores = self._vectors @ query
            best = int(np.argmax(scores))
            # An editor may have withdrawn or replaced an article during encoding.
            if not np.isfinite(scores[best]) or rows != self._approved():
                return None, 0.0
            return rows[best]['id'], float(scores[best])

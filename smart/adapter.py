"""Pretrained semantic search. The catalog callback supplies approved rows in ID order."""
from concurrent.futures import Future
from dataclasses import dataclass
from math import isfinite
from threading import Lock, Thread
from time import monotonic


@dataclass(frozen=True)
class RetrievalResult:
    article_id: int | None
    raw_similarity: float | None
    calibrated_confidence: float | None
    explanation: str
    model_version: str
    latency_ms: float
    error_status: str | None
    article_version: int | None = None

    @property
    def calibration_status(self):
        if self.error_status or self.article_id is None:
            return 'unavailable'
        return 'uncalibrated' if self.calibrated_confidence is None else 'calibrated'


class InvalidEmbedding(ValueError):
    pass


class SemanticAdapter:
    def __init__(self, model_name, approved, timeout_seconds=5):
        if not isfinite(timeout_seconds) or not 0 < timeout_seconds <= 300:
            raise ValueError('Expected a timeout in (0, 300] seconds')
        self.model_name = model_name
        self.model_version = model_name
        self.timeout_seconds = timeout_seconds
        self._approved = approved
        self._model = self._articles = self._vectors = None
        self._slot = Lock()
        self.revision = None  # Fixed Hub revision, if there is one

    def load_model(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            model = SentenceTransformer(self.model_name, **({'revision': self.revision} if self.revision else {}))
            # A fixed revision is known. Otherwise some library versions expose the resolved one.
            config = getattr(getattr(model[0], 'auto_model', None), 'config', None)
            revision = self.revision or getattr(config, '_commit_hash', None)
            if revision:
                self.model_version = f'{self.model_name}@{revision}'
            self._model = model
        return self._model

    def _bounded(self, task, deadline):
        # A timed-out native call cannot be cancelled. Keep its slot until it exits.
        future = Future()

        def run():
            try:
                value = task()
            except BaseException as exc:
                self._slot.release()
                future.set_exception(exc)
            else:
                self._slot.release()
                future.set_result(value)

        if not self._slot.acquire(timeout=max(0, deadline - monotonic())):
            raise TimeoutError
        try:
            if monotonic() >= deadline:
                raise TimeoutError
            Thread(target=run, daemon=True).start()
        except BaseException:
            self._slot.release()
            raise
        return future.result(timeout=max(0, deadline - monotonic()))

    def _encode(self, texts):
        import numpy as np
        output = self.load_model().encode(texts, normalize_embeddings=True)
        try:
            vectors = np.asarray(output)
            if (vectors.ndim != 2 or len(vectors) != len(texts) or not vectors.shape[1]
                    or vectors.dtype.kind not in 'fiu' or not np.isfinite(vectors).all()):
                raise InvalidEmbedding
            vectors = vectors.astype(float)
            norms = np.linalg.norm(vectors, axis=1, keepdims=True)
            if not np.isfinite(norms).all() or (norms == 0).any():
                raise InvalidEmbedding
            return vectors / norms
        except (ValueError, TypeError, OverflowError) as exc:
            raise InvalidEmbedding from exc

    def _build(self, rows):
        texts = [f"{r['category']} {r['title']} {r['content']}" for r in rows]
        self._vectors = self._encode(texts) if texts else None
        self._articles = rows
        return len(rows)

    def rebuild_index(self):
        deadline = monotonic() + self.timeout_seconds
        rows = self._approved()
        return self._bounded(lambda: self._build(rows), deadline)

    def _rank(self, rows, description, deadline, exclude=()):
        if rows != self._articles:
            self._build(rows)
        if monotonic() >= deadline:
            raise TimeoutError
        query = self._encode([description])[0]
        if self._vectors.shape[1] != len(query):
            raise InvalidEmbedding
        scores = self._vectors @ query
        # Checked after scoring, so the index is the same for every request.
        best = max((i for i, row in enumerate(rows) if row['id'] not in exclude), key=lambda i: scores[i])
        score = float(scores[best])
        if not isfinite(score) or abs(score) > 1.000001:
            raise InvalidEmbedding
        return rows[best], max(-1., min(1., score)), bool(score == scores.max())

    def calibrate(self, result, rows):
        """Add a probability if there is a calibration for this model and catalog."""
        return result

    def retrieve(self, description: str, exclude=()) -> RetrievalResult:
        """Rank a redacted description.

        `exclude` holds the IDs of articles that already failed for this incident.
        """
        start = monotonic()
        deadline = start + self.timeout_seconds

        def result(status, explanation, row=None, score=None):
            return RetrievalResult(row['id'] if row else None, score, None, explanation,
                                   self.model_version, (monotonic() - start) * 1000, status,
                                   row['version'] if row else None)

        if not isinstance(description, str) or not description.strip():
            return result('missing_input', 'An issue description is required.')
        try:
            rows = self._approved()
            if not rows:
                return result('no_match', 'No approved articles.')
            if all(row['id'] in exclude for row in rows):
                return result('no_match', 'All approved articles already failed.')
            row, score, first = self._bounded(lambda: self._rank(rows, description, deadline, exclude), deadline)
            if rows != self._approved():
                return result('no_match', 'The approved catalog changed during retrieval.')
            if monotonic() >= deadline:
                raise TimeoutError
            match = result(None, 'Highest cosine similarity among approved articles.', row, score)
            # The calibration describes the best match, not a second choice after an exclusion.
            return self.calibrate(match, rows) if first else match
        except TimeoutError:
            return result('timeout', 'Model time limit reached.')
        except InvalidEmbedding:
            return result('invalid_output', 'Invalid model embeddings.')
        except Exception as exc:
            return result('unavailable', f'AI unavailable ({type(exc).__name__})')

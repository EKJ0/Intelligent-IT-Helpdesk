"""SQLite binding for the semantic adapter."""
from db import connect
from config import MODEL_NAME, MODEL_REVISION
from smart.adapter import SemanticAdapter
from smart.calibration import recorded


def approved_articles():
    with connect() as conn:
        return conn.execute("""SELECT id,version,category,title,content
                               FROM articles WHERE approved=1 ORDER BY id""").fetchall()


class Retriever(SemanticAdapter):
    def __init__(self, model_name, timeout_seconds=5):
        super().__init__(model_name, approved_articles, timeout_seconds)
        self.revision = MODEL_REVISION if model_name == MODEL_NAME else None
        self._curve, self._catalog = recorded()

    def calibrate(self, result, rows):
        """The recorded calibration is valid only for the evaluated model and article versions."""
        if self._curve and [[r['id'], r['version']] for r in rows] == self._catalog:
            return self._curve.apply(result)
        return result

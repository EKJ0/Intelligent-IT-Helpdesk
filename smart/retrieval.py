"""SQLite binding for the semantic adapter."""
from db import connect
from smart.adapter import SemanticAdapter


def approved_articles():
    with connect() as conn:
        return conn.execute("""SELECT id,version,category,title,content
                               FROM articles WHERE approved=1 ORDER BY id""").fetchall()


class Retriever(SemanticAdapter):
    def __init__(self, model_name, timeout_seconds=5):
        super().__init__(model_name, approved_articles, timeout_seconds)

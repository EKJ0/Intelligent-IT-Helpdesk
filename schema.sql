-- Tables of the current prototype. Existing tables and data are never changed.
CREATE TABLE IF NOT EXISTS articles (
    id INTEGER PRIMARY KEY, category TEXT NOT NULL, title TEXT NOT NULL,
    content TEXT NOT NULL, approved INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT, description TEXT NOT NULL,
    category TEXT NOT NULL, status TEXT NOT NULL,
    article_id INTEGER, similarity REAL, feedback TEXT,
    created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS evaluations (
    id INTEGER PRIMARY KEY AUTOINCREMENT, period TEXT NOT NULL,
    accuracy REAL NOT NULL, wrong_high_confidence REAL NOT NULL,
    escalation REAL NOT NULL, feedback_coverage REAL NOT NULL,
    alarm INTEGER NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT, detail TEXT NOT NULL,
    acknowledged INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
INSERT OR IGNORE INTO settings VALUES ('degraded', '0');

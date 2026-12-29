CREATE TABLE IF NOT EXISTS articles (
    id INTEGER PRIMARY KEY, category TEXT NOT NULL, title TEXT NOT NULL,
    content TEXT NOT NULL, approved INTEGER NOT NULL DEFAULT 0 CHECK(approved IN (0,1)),
    version INTEGER NOT NULL DEFAULT 1 CHECK(version > 0),
    demo INTEGER NOT NULL DEFAULT 1 CHECK(demo=1));
CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL COLLATE NOCASE, name TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('requester','agent','technician','manager')),
    password_hash TEXT NOT NULL, session_version INTEGER NOT NULL DEFAULT 1,
    failed_logins INTEGER NOT NULL DEFAULT 0, locked_until TEXT);
CREATE TABLE IF NOT EXISTS requesters (
    email TEXT PRIMARY KEY COLLATE NOCASE, name TEXT NOT NULL, department TEXT, phone TEXT);
CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL COLLATE NOCASE, description TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS priority_rules (
    category_id INTEGER NOT NULL REFERENCES categories(id),
    urgency TEXT NOT NULL, impact TEXT NOT NULL,
    priority TEXT NOT NULL CHECK(priority IN ('low','medium','high','critical')),
    response_hours INTEGER NOT NULL CHECK(response_hours > 0),
    PRIMARY KEY(category_id,urgency,impact));
CREATE TABLE IF NOT EXISTS technicians (
    id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL COLLATE NOCASE,
    name TEXT NOT NULL, available INTEGER NOT NULL CHECK(available IN (0,1)));
CREATE TABLE IF NOT EXISTS skills (
    technician_id INTEGER NOT NULL REFERENCES technicians(id),
    category_id INTEGER NOT NULL REFERENCES categories(id),
    PRIMARY KEY(technician_id,category_id));
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT, description TEXT NOT NULL,
    requester_email TEXT REFERENCES requesters(email), subject TEXT, device_number TEXT,
    name TEXT, department TEXT, phone TEXT,
    category_id INTEGER REFERENCES categories(id), urgency TEXT, impact TEXT,
    priority TEXT, due_at TEXT, technician_id INTEGER REFERENCES technicians(id),
    assigned_at TEXT, cause TEXT, solution_steps TEXT, resolved_at TEXT,
    status TEXT NOT NULL CHECK(status IN ('open','assigned','in progress','waiting for reply',
        'resolved','closed','solution_suggested','escalated')),
    article_id INTEGER, similarity REAL, feedback TEXT, created_at TEXT NOT NULL,
    demo_owner TEXT COLLATE NOCASE,  -- account that created an AI demo ticket
    support_queue TEXT, baseline_rule TEXT);  -- decision of the rule-based baseline
CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY, ticket_id INTEGER NOT NULL REFERENCES tickets(id),
    author TEXT NOT NULL, created_at TEXT NOT NULL, type TEXT NOT NULL,
    text TEXT NOT NULL, old_status TEXT, new_status TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ticket_history ON history(ticket_id,id);
CREATE TABLE IF NOT EXISTS attachments (
    history_entry_id INTEGER PRIMARY KEY REFERENCES history(id),
    file_name TEXT NOT NULL, content BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS outbox (
    id INTEGER PRIMARY KEY, ticket_id INTEGER NOT NULL REFERENCES tickets(id),
    recipient TEXT NOT NULL, body TEXT NOT NULL, created_at TEXT NOT NULL);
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

-- SR-01. The ticket supplies identity and text, the signal retains event-time features.
CREATE TABLE IF NOT EXISTS signals (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL CHECK(source IN ('desk','ai_demo')),
    event_type TEXT NOT NULL CHECK(event_type IN
        ('ticket_submitted','solution_failed','solution_helpful','human_requested')),
    occurred_at TEXT NOT NULL,
    ticket_id INTEGER NOT NULL REFERENCES tickets(id),
    history_id INTEGER UNIQUE REFERENCES history(id),
    article_id INTEGER,
    incident_key TEXT NOT NULL,
    description_length INTEGER NOT NULL CHECK(description_length > 0),
    repeated_incident_count INTEGER NOT NULL CHECK(repeated_incident_count >= 0),
    previous_failed_solutions INTEGER NOT NULL CHECK(previous_failed_solutions >= 0));
CREATE UNIQUE INDEX IF NOT EXISTS submission_signal
    ON signals(ticket_id) WHERE event_type='ticket_submitted';
CREATE INDEX IF NOT EXISTS incident_signals ON signals(source,incident_key);

-- SR-05, SR-13. The article as it was shown, and the requester's single answer to it.
CREATE TABLE IF NOT EXISTS recommendations (
    id INTEGER PRIMARY KEY, ticket_id INTEGER NOT NULL UNIQUE REFERENCES tickets(id),
    article_id INTEGER NOT NULL, article_version INTEGER NOT NULL,
    method TEXT NOT NULL CHECK(method IN ('model','rules')), similarity REAL,
    created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY, ticket_id INTEGER NOT NULL UNIQUE REFERENCES tickets(id),
    recommendation_id INTEGER UNIQUE REFERENCES recommendations(id),  -- empty if no article was shown
    signal_id INTEGER NOT NULL UNIQUE REFERENCES signals(id),
    outcome TEXT NOT NULL CHECK(outcome IN ('helpful','failed','needs_human')),
    comment TEXT NOT NULL,
    next_action TEXT NOT NULL CHECK(next_action IN
        ('resolved','closed','handed_to_staff','kept_in_queue')));

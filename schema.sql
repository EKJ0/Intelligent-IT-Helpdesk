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
-- Existing installations keep the obsolete evaluations table as an archive.
CREATE TABLE IF NOT EXISTS monitoring_cycles (
    id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, source TEXT NOT NULL,
    report TEXT NOT NULL, alarm INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS prediction_log (
    ticket_id INTEGER PRIMARY KEY REFERENCES tickets(id),
    top_id INTEGER, similarity REAL, probability REAL, model_version TEXT,
    latency_ms REAL, issued_id INTEGER, label TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT, detail TEXT NOT NULL, created_at TEXT NOT NULL,
    cycle_id INTEGER REFERENCES monitoring_cycles(id), measures TEXT,
    recipient_role TEXT NOT NULL DEFAULT 'IT administrator', recipient TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'new' CHECK(status IN ('new','acknowledged','escalated','resolved')));
CREATE TABLE IF NOT EXISTS alert_events (
    id INTEGER PRIMARY KEY, alert_id INTEGER NOT NULL REFERENCES alerts(id), actor TEXT NOT NULL,
    action TEXT NOT NULL CHECK(action IN ('acknowledge','escalate','resolve')),
    reason TEXT NOT NULL CHECK(length(trim(reason)) >= 10), created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);

-- SR-12. Independent of mutable tickets and their deletion lifecycle.
CREATE TABLE IF NOT EXISTS decision_audit (
    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
    previous_hash TEXT NOT NULL CHECK(length(previous_hash)=64),
    payload TEXT NOT NULL CHECK(json_valid(payload)),
    record_hash TEXT NOT NULL CHECK(length(record_hash)=64));
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON decision_audit
BEGIN SELECT RAISE(ABORT,'Audit log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON decision_audit
BEGIN SELECT RAISE(ABORT,'Audit log is append-only'); END;
-- Also reject INSERT OR REPLACE even when recursive delete triggers are disabled.
CREATE TRIGGER IF NOT EXISTS audit_append BEFORE INSERT ON decision_audit
WHEN NEW.sequence <> coalesce((SELECT max(sequence) FROM decision_audit),0)+1
  OR NEW.previous_hash <> coalesce((SELECT record_hash FROM decision_audit
                                    ORDER BY sequence DESC LIMIT 1),printf('%064d',0))
BEGIN SELECT RAISE(ABORT,'Audit log is append-only'); END;
INSERT OR IGNORE INTO settings VALUES ('degraded', '0');

-- SR-11. The AI is switched on again only by a passed check that an administrator asked for.
CREATE TABLE IF NOT EXISTS recoveries (
    id INTEGER PRIMARY KEY, cycle_id INTEGER NOT NULL UNIQUE REFERENCES monitoring_cycles(id),
    requested_by TEXT NOT NULL, reason TEXT NOT NULL CHECK(length(trim(reason)) >= 10),
    approved INTEGER NOT NULL CHECK(approved IN (0,1)), failures TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS recovery_needs_check BEFORE UPDATE ON settings
WHEN OLD.key='degraded' AND OLD.value='1' AND NEW.value<>'1' AND NOT EXISTS (
    SELECT 1 FROM recoveries r JOIN monitoring_cycles c ON c.id=r.cycle_id
    WHERE r.approved=1 AND c.source='recovery' AND c.alarm=0
      AND c.id=(SELECT max(id) FROM monitoring_cycles))
BEGIN SELECT RAISE(ABORT, 'AI recommendations need a passed recovery check'); END;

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
    method TEXT NOT NULL CHECK(method IN ('model','rules','human')), similarity REAL,
    created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY, ticket_id INTEGER NOT NULL UNIQUE REFERENCES tickets(id),
    recommendation_id INTEGER UNIQUE REFERENCES recommendations(id),  -- empty if no article was shown
    signal_id INTEGER NOT NULL UNIQUE REFERENCES signals(id),
    outcome TEXT NOT NULL CHECK(outcome IN ('helpful','failed','needs_human')),
    comment TEXT NOT NULL,
    next_action TEXT NOT NULL CHECK(next_action IN
        ('resolved','closed','handed_to_staff','kept_in_queue')));

-- SR-04. Every AI ticket starts here. Only the decision engine or a person can take it out.
CREATE TABLE IF NOT EXISTS reviews (
    id INTEGER PRIMARY KEY, ticket_id INTEGER NOT NULL UNIQUE REFERENCES tickets(id),
    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN
        ('pending','waiting_for_requester','approved','overridden','withdrawn')),
    reasons TEXT NOT NULL, explanation TEXT NOT NULL,
    article_id INTEGER, article_version INTEGER, method TEXT CHECK(method IN ('model','rules')),
    similarity REAL, confidence REAL, model_version TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS review_decisions (
    id INTEGER PRIMARY KEY, review_id INTEGER NOT NULL REFERENCES reviews(id),
    reviewer TEXT NOT NULL,
    decision TEXT NOT NULL CHECK(decision IN ('approve','override','request_information')),
    reason TEXT NOT NULL CHECK(length(trim(reason)) >= 10),
    article_id INTEGER, question TEXT, answer TEXT, created_at TEXT NOT NULL);
-- The database refuses to skip the person, even if the program has a mistake.
CREATE TRIGGER IF NOT EXISTS review_needs_decision BEFORE UPDATE OF status ON reviews
WHEN NEW.status IN ('approved','overridden') AND NOT EXISTS (
    SELECT 1 FROM review_decisions WHERE review_id=NEW.id
    AND decision=CASE NEW.status WHEN 'approved' THEN 'approve' ELSE 'override' END)
BEGIN SELECT RAISE(ABORT, 'A review needs a decision with a reason'); END;
CREATE TRIGGER IF NOT EXISTS no_article_before_review BEFORE UPDATE OF status ON tickets
WHEN NEW.status='solution_suggested' AND EXISTS (
    SELECT 1 FROM reviews WHERE ticket_id=NEW.id AND status IN ('pending','waiting_for_requester'))
BEGIN SELECT RAISE(ABORT, 'A person must review this ticket first'); END;
CREATE TRIGGER IF NOT EXISTS keep_review BEFORE DELETE ON reviews WHEN OLD.reasons<>'no_decision'
BEGIN SELECT RAISE(ABORT, 'A review with a routing reason cannot be deleted'); END;

-- Unit 10, Pattern 7. What a reviewer decided and why stays as it was written.
-- Question and answer may still change, because the requester answers later and text can be erased.
CREATE TRIGGER IF NOT EXISTS decision_no_update
BEFORE UPDATE OF id,review_id,reviewer,decision,reason,article_id,created_at ON review_decisions
BEGIN SELECT RAISE(ABORT, 'A review decision cannot be changed'); END;
CREATE TRIGGER IF NOT EXISTS decision_no_delete BEFORE DELETE ON review_decisions
BEGIN SELECT RAISE(ABORT, 'A review decision cannot be deleted'); END;
CREATE TRIGGER IF NOT EXISTS decision_no_replace BEFORE INSERT ON review_decisions
WHEN EXISTS (SELECT 1 FROM review_decisions WHERE id=NEW.id)
BEGIN SELECT RAISE(ABORT, 'A review decision cannot be replaced'); END;
CREATE TRIGGER IF NOT EXISTS keep_routing_reasons BEFORE UPDATE OF reasons ON reviews
WHEN OLD.reasons<>'no_decision' AND NEW.reasons<>OLD.reasons
BEGIN SELECT RAISE(ABORT, 'The reasons for a review cannot be changed'); END;

-- SEC-05, Unit 10, Pattern 4. Every export request of a signed-in account, also refused ones.
CREATE TABLE IF NOT EXISTS export_requests (
    id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL REFERENCES accounts(id),
    requested_at TEXT NOT NULL,
    outcome TEXT NOT NULL CHECK(outcome IN ('exported','rate_limited','refused')));
CREATE INDEX IF NOT EXISTS recent_exports ON export_requests(account_id,requested_at);

-- SR-15. High-stakes actions wait here until a second person allows them.
CREATE TABLE IF NOT EXISTS action_requests (
    id INTEGER PRIMARY KEY, ticket_id INTEGER NOT NULL REFERENCES tickets(id),
    action TEXT NOT NULL CHECK(action IN ('unlock_account','erase_ticket_text')),
    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','executed','rejected')),
    requested_by TEXT NOT NULL, reason TEXT NOT NULL CHECK(length(trim(reason)) >= 10),
    requested_at TEXT NOT NULL, decided_by TEXT, decision_reason TEXT, decided_at TEXT,
    CHECK(status='pending' OR (decided_by IS NOT NULL AND lower(decided_by)<>lower(requested_by)
          AND decision_reason IS NOT NULL AND length(trim(decision_reason)) >= 10
          AND decided_at IS NOT NULL)));
CREATE UNIQUE INDEX IF NOT EXISTS one_pending_action
    ON action_requests(ticket_id,action) WHERE status='pending';
CREATE TRIGGER IF NOT EXISTS action_starts_pending BEFORE INSERT ON action_requests
WHEN NEW.status<>'pending'
BEGIN SELECT RAISE(ABORT, 'An action must wait for approval'); END;

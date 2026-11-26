"""HelpWise AI: educational prototype, NOT a production IT support system."""
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from flask import Flask, jsonify, render_template_string, request

ROOT = Path(__file__).parent
DATABASE = Path(os.environ.get('HELPWISE_DB', str(ROOT / 'helpwise.db')))
MODEL_NAME = 'sentence-transformers/all-MiniLM-L6-v2'
SIMILARITY_THRESHOLD = 0.70  # Illustrative: validate before use in production
METRIC_LIMITS = {'accuracy': 0.75, 'wrong_high_confidence': 0.10,
                 'escalation': 0.40, 'feedback_coverage': 0.60}

app = Flask(__name__)
_model = None
_vectors = None
_article_ids = None


def db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db() as conn:
        conn.executescript('''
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
        ''')
        count = conn.execute('SELECT COUNT(*) FROM articles').fetchone()[0]
        if not count:
            seed = json.loads((ROOT / 'knowledge_base.json').read_text(encoding='utf-8'))
            conn.executemany('INSERT INTO articles(id,category,title,content,approved) VALUES (?,?,?,?,1)',
                             [(a['id'], a['category'], a['title'], a['content']) for a in seed])


def now():
    return datetime.now(timezone.utc).isoformat()


def degraded():
    with db() as conn:
        return conn.execute("SELECT value FROM settings WHERE key='degraded'").fetchone()[0] == '1'


def set_degraded(flag):
    with db() as conn:
        conn.execute("UPDATE settings SET value=? WHERE key='degraded'", ('1' if flag else '0',))


def load_model():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer(MODEL_NAME)
    return _model


def rebuild_index():
    global _vectors, _article_ids
    with db() as conn:
        rows = conn.execute('SELECT * FROM articles WHERE approved=1 ORDER BY id').fetchall()
    if not rows:
        _vectors, _article_ids = None, []
        return
    texts = [f"{r['category']} {r['title']} {r['content']}" for r in rows]
    _vectors = load_model().encode(texts, normalize_embeddings=True)
    _article_ids = [r['id'] for r in rows]


def retrieve(description):
    if _vectors is None:
        rebuild_index()
    if _vectors is None:
        return None, 0.0
    query = load_model().encode([description], normalize_embeddings=True)[0]
    scores = np.asarray(_vectors) @ query
    i = int(np.argmax(scores))
    return _article_ids[i], float(scores[i])


@app.get('/')
def home():
    return render_template_string('''<!DOCTYPE html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1"><title>HelpWise AI</title>
    <style>body{font-family:system-ui;max-width:830px;margin:35px auto;padding:15px;color:#16283a}
    h1{color:#1d507b;margin-bottom:6px}.model-info{color:#64748b;font-size:14px;margin-top:0}textarea{width:100%;height:85px;padding:12px;box-sizing:border-box}
    button{background:#175f99;color:white;border:0;padding:12px 16px;border-radius:6px;cursor:pointer;margin:6px 5px 6px 0}
    pre{white-space:pre-wrap;background:#f1f5f9;padding:16px;border-radius:7px}
    .panel{border:1px solid #cbd5e1;border-radius:8px;padding:18px;margin:18px 0}</style>
    <h1>HelpWise AI</h1><p class="model-info">Uses all-MiniLM-L6-v2 with 384-dimensional embeddings and cosine similarity to match IT issues with solutions.</p>
    <section class="panel"><h2>1. Submit IT incident</h2><textarea id="issue">My university VPN disconnects every five minutes.</textarea>
    <p><button onclick="ticket()">Submit ticket</button></p><pre id="ticketOut">Submit a ticket to see a recommendation.</pre></section>
    <section class="panel"><h2>2. Report feedback</h2><p>Ticket ID <input type="number" id="ticketId" min="1" value="1"></p>
    <button onclick="feedback('helpful')">Solution worked</button><button onclick="feedback('failed')">Solution failed</button>
    <pre id="feedbackOut">Feedback changes ticket state.</pre></section>
    <section class="panel"><h2>3. Monitoring dashboard</h2>
    <button onclick="dashboard()">Refresh dashboard</button><button onclick="simulate()">Run synthetic drift scenario</button>
    <button onclick="recover()">Admin: acknowledge and recover (demo)</button><pre id="dashOut"></pre></section>
    <script>
    async function call(path,method='GET',body){let r=await fetch(path,{method,headers:{'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});return await r.json()}
    async function ticket(){let d=await call('/api/tickets','POST',{description:document.getElementById('issue').value});document.getElementById('ticketOut').textContent=JSON.stringify(d,null,2);if(d.ticket_id)document.getElementById('ticketId').value=d.ticket_id}
    async function feedback(value){let id=document.getElementById('ticketId').value;let d=await call('/api/tickets/'+id+'/feedback','POST',{outcome:value});document.getElementById('feedbackOut').textContent=JSON.stringify(d,null,2)}
    async function dashboard(){document.getElementById('dashOut').textContent=JSON.stringify(await call('/api/dashboard'),null,2)}
    async function simulate(){document.getElementById('dashOut').textContent=JSON.stringify(await call('/api/demo/evaluate','POST',{}),null,2)}
    async function recover(){document.getElementById('dashOut').textContent=JSON.stringify(await call('/api/demo/recover','POST',{}),null,2)}
    dashboard()</script></html>''')


@app.post('/api/tickets')
def create_ticket():
    data = request.get_json(silent=True) or {}
    description = str(data.get('description', '')).strip()
    if len(description) < 15:
        return jsonify(error='Please describe the issue in at least 15 characters.'), 400
    article_id, score, status = None, None, 'escalated'
    error = None
    if not degraded():
        try:
            article_id, score = retrieve(description)
            status = 'solution_suggested' if article_id and score >= SIMILARITY_THRESHOLD else 'escalated'
        except Exception as exc:
            # Model unavailable: preserve the conventional helpdesk rather than fail the ticket.
            error = f'AI unavailable ({type(exc).__name__}); ticket escalated safely.'
    with db() as conn:
        cur = conn.execute('INSERT INTO tickets(description,category,status,article_id,similarity,created_at) VALUES (?,?,?,?,?,?)',
                           (description, 'VPN', status, article_id if status == 'solution_suggested' else None, score, now()))
        ticket_id = cur.lastrowid
        article = conn.execute('SELECT id,title,content FROM articles WHERE id=?', (article_id,)).fetchone() if status == 'solution_suggested' else None
    return jsonify(ticket_id=ticket_id, status=status, similarity=score,
                   article=dict(article) if article else None, notice=error or ('AI degraded; human routing active' if degraded() else None)), 201


@app.post('/api/tickets/<int:ticket_id>/feedback')
def post_feedback(ticket_id):
    data = request.get_json(silent=True) or {}
    outcome = data.get('outcome')
    if outcome not in ('helpful', 'failed'):
        return jsonify(error="outcome must be 'helpful' or 'failed'"), 400
    with db() as conn:
        ticket = conn.execute('SELECT id,status FROM tickets WHERE id=?', (ticket_id,)).fetchone()
        if not ticket:
            return jsonify(error='Ticket not found'), 404
        if ticket['status'] != 'solution_suggested':
            return jsonify(error='Only tickets with a recommended solution can receive resolution feedback'), 409
        status = 'resolved' if outcome == 'helpful' else 'escalated'
        conn.execute('UPDATE tickets SET feedback=?,status=? WHERE id=?', (outcome, status, ticket_id))
    return jsonify(ticket_id=ticket_id, feedback=outcome, status=status)


def metric_alarms(metrics):
    checks = {
        'accuracy_below_75_percent': metrics['accuracy'] < METRIC_LIMITS['accuracy'],
        'wrong_high_confidence_above_10_percent': metrics['wrong_high_confidence'] > METRIC_LIMITS['wrong_high_confidence'],
        'escalation_above_40_percent': metrics['escalation'] > METRIC_LIMITS['escalation'],
        'feedback_coverage_below_60_percent': metrics['feedback_coverage'] < METRIC_LIMITS['feedback_coverage'],
    }
    return [name for name, triggered in checks.items() if triggered]


@app.post('/api/demo/evaluate')
def evaluate_demo():
    """Made-up time-series for assignment demonstration; NOT measured AI performance."""
    demo = [(1,.92,.04,.21,.88),(2,.89,.05,.23,.85),(3,.83,.06,.24,.84),
            (4,.68,.14,.43,.78),(5,.61,.19,.52,.72),(6,.85,.07,.29,.86)]
    with db() as conn:
        conn.execute('DELETE FROM evaluations')
        conn.execute('DELETE FROM alerts')
        for period, accuracy, wrong, escalation, coverage in demo:
            metrics = dict(accuracy=accuracy, wrong_high_confidence=wrong,
                           escalation=escalation, feedback_coverage=coverage)
            alarms = metric_alarms(metrics)
            conn.execute('INSERT INTO evaluations(period,accuracy,wrong_high_confidence,escalation,feedback_coverage,alarm,created_at) VALUES (?,?,?,?,?,?,?)',
                         (f'Cycle {period}',accuracy,wrong,escalation,coverage,int(bool(alarms)),now()))
            if alarms:
                conn.execute('INSERT INTO alerts(detail,created_at) VALUES (?,?)',
                             (f'Cycle {period}: '+', '.join(alarms),now()))
    # Stay degraded until an explicit admin recovery action; no automatic restoration.
    set_degraded(True)
    return jsonify(message='Synthetic evaluation completed; incident recommendations safely disabled pending admin review',
                   simulated=True, degraded=True, evaluation_periods=len(demo))


@app.post('/api/demo/recover')
def recover_demo():
    """Classroom simulation only. A production system MUST require auth and passing evaluation."""
    set_degraded(False)
    with db() as conn:
        conn.execute('UPDATE alerts SET acknowledged=1')
    return jsonify(degraded=False, message='DEMO ONLY: admin recovery simulated; no real validation performed')


@app.get('/api/dashboard')
def dashboard():
    with db() as conn:
        evaluations = [dict(r) for r in conn.execute('SELECT * FROM evaluations ORDER BY id')]
        alerts = [dict(r) for r in conn.execute('SELECT * FROM alerts ORDER BY id DESC')]
        counts = {r['status']:r['n'] for r in conn.execute('SELECT status,COUNT(*) n FROM tickets GROUP BY status')}
    return jsonify(degraded=degraded(), ticket_counts=counts, evaluations=evaluations, alerts=alerts,
                   evaluation_type='synthetic class demo, not measured model quality')


@app.get('/health')
def health():
    return jsonify(status='ok', ai_recommendations_enabled=not degraded())


init_db()
if __name__ == '__main__':
    app.run(debug=False, host='127.0.0.1', port=5000)

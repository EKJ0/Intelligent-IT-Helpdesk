"""HTTP adapter for the conventional helpdesk."""
import base64
import sqlite3
from contextlib import contextmanager

from flask import Blueprint, jsonify, request

import lifecycle as service
from auth import current_account, identity
from db import connect
from lifecycle import fields, identifier, require

desk = Blueprint('desk', __name__, url_prefix='/api/desk')


def payload():
    data = request.get_json(silent=True)
    require(isinstance(data, dict), 'Expected a JSON object')
    for value in data.values():
        if isinstance(value, str):
            try:
                value.encode('utf-8')
            except UnicodeError:
                require(False, 'Invalid text encoding')
    return data


@contextmanager
def transaction():
    with connect() as db:
        # Serialize the state check and updates, including history and notices.
        db.execute('BEGIN IMMEDIATE')
        yield db


@desk.get('/me')
def me():
    role, address = identity()
    return jsonify(role=role, email=address)


@desk.post('/tickets')
def submit():
    account = current_account()
    try:
        with transaction() as db:
            return jsonify(service.register(db, payload(), account and account['email'])), 201
    except sqlite3.OperationalError:
        return jsonify(error='Could not save the ticket. Please try again later.'), 503


@desk.get('/tickets')
def listing():
    with connect() as db:
        return jsonify(service.search(db, identity(), request.args))


@desk.get('/tickets/<int:tid>')
def detail(tid):
    with connect() as db:
        ticket = service.get(db, identity(), tid)
        ticket['history'] = service.history(db, tid)
        return jsonify(ticket)


@desk.get('/tickets/<int:tid>/attachments/<int:entry>')
def attachment(tid, entry):
    with connect() as db:
        service.get(db, identity(), tid)
        row = db.execute('''SELECT a.* FROM attachments a JOIN history h ON h.id=a.history_entry_id
                            WHERE h.ticket_id=? AND h.id=?''', (tid, identifier(entry))).fetchone()
        require(row, 'Attachment not found', 404)
        return jsonify(file_name=row['file_name'], content=base64.b64encode(row['content']).decode())


@desk.get('/tickets/<int:tid>/candidates')
def candidates(tid):
    with connect() as db:
        ticket = service.get(db, identity('agent'), tid)
        return jsonify(service.candidates(db, ticket))


@desk.post('/tickets/<int:tid>/<action>')
def update(tid, action):
    with transaction() as db:
        return jsonify(service.change(db, identity(), tid, action, payload()))


@desk.get('/reports')
def reports():
    identity('manager')
    with connect() as db:
        return jsonify(service.report(db, request.args))


@desk.get('/categories')
def categories():
    identity('agent', 'manager')
    with connect() as db:
        return jsonify(categories=[dict(r) for r in db.execute('SELECT * FROM categories ORDER BY name')],
                       rules=[dict(r) for r in db.execute('SELECT * FROM priority_rules')])


def category_id(db, name):
    require(service.text(name), 'Category required')
    row = db.execute('SELECT id FROM categories WHERE name=?', (name,)).fetchone()
    require(row, 'Unknown category')
    return row['id']


@desk.post('/categories')
def category():
    identity('manager')
    data = payload()
    fields(data, 'name')
    name = data['name'].strip()
    description = data.get('description', '')
    require(isinstance(description, str), 'Invalid description')
    with transaction() as db:
        cid = identifier(data['id']) if 'id' in data else None
        duplicate = db.execute('SELECT id FROM categories WHERE name=?', (name,)).fetchone()
        require(not duplicate or duplicate['id'] == cid, 'Duplicate category', 409)
        if cid:
            changed = db.execute('UPDATE categories SET name=?,description=? WHERE id=?',
                                 (name, description, cid))
            require(changed.rowcount, 'Category not found', 404)
        else:
            cid = db.execute('INSERT INTO categories(name,description) VALUES (?,?)',
                             (name, description)).lastrowid
    return jsonify(id=cid, name=name, description=description)


@desk.post('/rules')
def rule():
    identity('manager')
    data = payload()
    fields(data, 'category', 'urgency', 'impact', 'priority')
    hours = data.get('response_hours')
    require(type(hours) is int and 0 < hours <= 87600, 'Invalid response_hours')
    require(data['priority'] in ('low', 'medium', 'high', 'critical'), 'Invalid priority')
    with transaction() as db:
        cid = category_id(db, data['category'])
        db.execute('''INSERT INTO priority_rules VALUES (?,?,?,?,?)
            ON CONFLICT(category_id,urgency,impact) DO UPDATE SET
            priority=excluded.priority,response_hours=excluded.response_hours''',
            (cid, data['urgency'], data['impact'], data['priority'], hours))
    return jsonify(data)


@desk.post('/technicians')
def technician():
    identity('manager')
    data = payload()
    fields(data, 'name', 'email')
    require(service.email(data['email']), 'Invalid email')
    skills = data.get('skills')
    require(isinstance(skills, list) and skills, 'Skills required')
    available = data.get('available')
    require(isinstance(available, bool), 'Boolean available required')
    with transaction() as db:
        ids = {category_id(db, name) for name in skills}
        db.execute('''INSERT INTO technicians(email,name,available) VALUES (?,?,?)
            ON CONFLICT(email) DO UPDATE SET name=excluded.name,available=excluded.available''',
            (data['email'], data['name'], available))
        tid = db.execute('SELECT id FROM technicians WHERE email=?', (data['email'],)).fetchone()[0]
        db.execute('DELETE FROM skills WHERE technician_id=?', (tid,))
        db.executemany('INSERT INTO skills VALUES (?,?)', [(tid, cid) for cid in ids])
    return jsonify(id=tid, **{k: data[k] for k in ('email', 'name', 'skills', 'available')})

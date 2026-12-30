"""HTTP routes for human oversight, the knowledge base and the export of own data."""
import json

from flask import Blueprint, Response, jsonify, request

import approvals
import articles
import data_export
from auth import current_account, identity
from desk import payload
from db import connect
from lifecycle import require
from smart import alerts, audit, review

oversight = Blueprint('oversight', __name__, url_prefix='/api')


@oversight.get('/reviews')
def reviews():
    identity('agent')
    return jsonify(review.queue(show_closed=request.args.get('status') == 'closed'))


@oversight.get('/reviews/<int:rid>')
def review_detail(rid):
    identity('agent')
    return jsonify(review.detail(rid))


@oversight.post('/reviews/<int:rid>/<decision>')
def review_decision(rid, decision):
    _, reviewer = identity('agent')
    return jsonify(review.decide(rid, reviewer, decision, payload()))


@oversight.get('/tickets/<int:tid>')
def own_ai_ticket(tid):
    _, owner = identity('requester')
    return jsonify(review.requester_view(tid, owner))


@oversight.post('/tickets/<int:tid>/information')
def information(tid):
    _, owner = identity('requester')
    return jsonify(review.answer(tid, owner, payload()))


@oversight.get('/actions')
def actions():
    identity('manager')
    return jsonify(approvals.listing())


@oversight.post('/actions')
def request_action():
    return jsonify(approvals.request(identity('agent', 'technician'), payload())), 201


@oversight.post('/actions/<int:rid>/<decision>')
def decide_action(rid, decision):
    _, manager = identity('manager')
    return jsonify(approvals.decide(rid, manager, decision, payload()))


@oversight.post('/alerts/<int:rid>/<decision>')
def alert_action(rid, decision):
    _, manager = identity('manager')
    return jsonify(alerts.act(rid, manager, decision, payload()))


@oversight.get('/export')
def export_own_data():
    identity()  # Every role, but only for the own account
    account = current_account()
    data_export.refuse_parameters(account, request.args)
    data, wait = data_export.export(account)
    if data is None:
        response = jsonify(error='Too many exports. Try again later.', retry_after_seconds=wait)
        response.headers['Retry-After'] = str(wait)
        return response, 429
    return Response(json.dumps(data, ensure_ascii=False, indent=2), mimetype='application/json',
                    headers={'Content-Disposition': 'attachment; filename="helpwise-export.json"'})


@oversight.get('/articles')
def article_list():
    identity('manager')
    return jsonify(articles.listing())


@oversight.post('/articles')
def save_article():
    _, manager = identity('manager')
    return jsonify(articles.save(manager, payload()))


@oversight.post('/audit/verify')
def verify_audit():
    """The same check as the command `verify-audit`. It changes nothing."""
    identity('manager')
    checkpoint = payload().get('checkpoint') or None
    require(checkpoint is None or isinstance(checkpoint, str), 'Invalid checkpoint')
    try:
        with connect() as db:
            result = audit.check(db, checkpoint and checkpoint.strip())
    except audit.AuditError as exc:
        return jsonify(verified=False, message=f'Verification failed: {exc}. Do not repair the log. '
                                               'Keep the database and inform the auditor.')
    return jsonify(dict(result, verified=True, message=(
        f"Verified: {result['records']} records and {result['linked_reviews']} reviewer decisions are unchanged. "
        f"Save this checkpoint outside HelpWise: {result['checkpoint']}")))

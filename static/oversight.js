// Review queue for the helpdesk and approval of high-stakes actions for administrators.
const REASONS = {
    unsafe: 'Unsafe or sensitive', low_confidence: 'Low confidence', contested: 'Contested',
    spot_check: 'Random spot check', no_recommendation: 'No article found', human_requested: 'A person was requested', no_decision: 'No decision was completed'
};

function decisionForm(parent, title, url, fields, done) {
    const form = add(parent, 'form', '');
    for (const [name, label, choices] of fields) {
        const box = add(form, 'label', label);
        const field = add(box, choices ? 'select' : 'textarea', '');
        field.name = name;
        if (choices) field.append(new Option('No article, pass to the helpdesk', ''), ...choices.map(c => new Option(c.title, c.id)));
        else { field.required = true; field.minLength = 10; }
    }
    add(form, 'button', title);
    form.onsubmit = handle(async () => {
        const data = Object.fromEntries(new FormData(form));
        if ('article_id' in data) data.article_id = data.article_id ? Number(data.article_id) : null;
        await api(url, data);
        $('#notice').textContent = 'Saved.';
        await done();
    });
}

async function showReviews() {
    const list = $('#reviewList');
    const rows = await api('/api/reviews');
    list.textContent = rows.length ? '' : 'No open reviews.';
    for (const r of rows) {
        add(list, 'button', '#' + r.ticket_id + ' · ' + r.reasons.map(x => REASONS[x]).join(', ') + ' · ' +
            r.status.replaceAll('_', ' ')).onclick = handle(() => showReview(r.id));
    }
}

async function showReview(id) {
    const r = await api('/api/reviews/' + id);
    const panel = $('#reviewDetail');
    panel.hidden = false;
    panel.replaceChildren();
    add(panel, 'h4', 'Ticket #' + r.ticket_id + ' · ' + r.status.replaceAll('_', ' '));
    add(panel, 'p', r.description);
    add(panel, 'p', 'Why it is here: ' + r.reasons.map(x => REASONS[x]).join(', '));
    add(panel, 'p', 'Suggested article: ' + (r.article ? r.article.id + ', ' + r.article.title + '\n' + r.article.content : 'none') +
        (r.article_changed ? '\nThe article changed or was withdrawn after the suggestion.' : ''));
    add(panel, 'p', 'Confidence: ' + (r.confidence === null ? 'no calibrated value available' : r.confidence) +
        '\nSimilarity of the best model match: ' + (r.similarity === null ? 'none' : r.similarity.toFixed(2) + ' (not a probability)') +
        '\nSuggested by: ' + (r.method || 'nobody'));
    add(panel, 'p', 'Explanation: ' + r.explanation);
    if (r.failed_articles.length) add(panel, 'p', 'Already failed for this incident: article ' + r.failed_articles.join(', '));
    for (const d of r.decisions) {
        add(panel, 'p', d.created_at + ' · ' + d.reviewer + ' · ' + d.decision.replace('_', ' ') + '\nReason: ' + d.reason +
            (d.audit_sequence ? '\nAudit record: ' + d.audit_sequence : '') +
            (d.question ? '\nQuestion: ' + d.question : '') + (d.answer ? '\nAnswer: ' + d.answer : ''));
    }
    if (r.status !== 'pending') return;
    const url = '/api/reviews/' + id + '/';
    const done = async () => { panel.hidden = true; await showReviews(); await refresh(); };
    const reason = ['reason', 'Reason (required)'];
    if (r.article && !r.article_changed) decisionForm(panel, 'Approve article', url + 'approve', [reason], done);
    decisionForm(panel, 'Override', url + 'override',
        [['article_id', 'Instead', r.choices.filter(c => c.id !== r.article_id || r.article_changed)], reason], done);
    decisionForm(panel, 'Ask requester', url + 'request_information', [['question', 'Question to the requester'], reason], done);
}

async function showActions() {
    const list = $('#actionList');
    const rows = await api('/api/actions');
    list.textContent = rows.length ? '' : 'No requests.';
    for (const r of rows) {
        const box = add(list, 'article', '');
        add(box, 'h4', 'Ticket #' + r.ticket_id + ' · ' + r.label + ' · ' + r.status);
        if (r.account) add(box, 'p', 'Account: ' + r.account);
        add(box, 'p', 'Requested by ' + r.requested_by + ': ' + r.reason);
        if (r.decided_by) add(box, 'p', 'Decided by ' + r.decided_by + ': ' + r.decision_reason);
        if (r.status !== 'pending') continue;
        decisionForm(box, 'Approve and run', '/api/actions/' + r.id + '/approve', [['reason', 'Reason (required)']], showActions);
        decisionForm(box, 'Reject', '/api/actions/' + r.id + '/reject', [['reason', 'Reason (required)']], showActions);
    }
}

$('#reviews').hidden = role !== 'agent';
$('#actions').hidden = role !== 'manager';
if (role === 'agent') handle(showReviews)(new Event('load'));
if (role === 'manager') handle(showActions)(new Event('load'));

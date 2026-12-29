const $ = selector => document.querySelector(selector);
const role = $('main').dataset.role;
let catalog;

async function api(path, data) {
    const response = await fetch(path.startsWith('/') ? path : '/api/desk/' + path, {
        method: data ? 'POST' : 'GET',
        headers: {'X-CSRF-Token': csrfToken, 'Content-Type': 'application/json'},
        body: data ? JSON.stringify(data) : undefined
    });
    if (response.status === 401) location.href = '/login';
    const result = await response.json();
    if (!response.ok) throw Error(result.error);
    return result;
}

function handle(action) {
    return async event => {
        event.preventDefault();
        $('#notice').textContent = '';
        try {
            await action(event);
        } catch (error) {
            $('#notice').textContent = error.message;
            $('#notice').scrollIntoView();
        }
    };
}

function add(parent, tag, value) {
    const el = document.createElement(tag);
    el.textContent = value;
    parent.append(el);
    return el;
}

function ruleText(rule) {
    const category = catalog.categories.find(c => c.id === rule.category_id);
    return category.name + ' / ' + rule.urgency + ' / ' + rule.impact +
        ' → ' + rule.priority + ' (' + rule.response_hours + ' h)';
}

async function refresh() {
    if (role === 'manager' || role === 'agent') catalog = await api('categories');
    if (role === 'manager') {
        $('#catalog').textContent = catalog.rules.map(ruleText).join('\n') || 'No priority rules yet.';
        for (const field of document.querySelectorAll('select[name=category],select[name=skills]')) {
            field.replaceChildren(...catalog.categories.map(c => new Option(c.name, c.name)));
        }
        return;
    }
    const query = new URLSearchParams();
    for (const [key, value] of new FormData($('#filters'))) if (value) query.set(key, value);
    const rows = await api('tickets?' + query);
    $('#list').textContent = rows.length ? '' : 'No matching tickets.';
    for (const ticket of rows) {
        const title = ticket.subject || ticket.description.slice(0, 48);
        add($('#list'), 'button', '#' + ticket.id + ' · ' + title + ' · ' + ticket.status)
            .onclick = handle(() => show(ticket.id));
    }
}

$('#setup').hidden = role !== 'manager';
$('#work').hidden = role === 'manager';
$('#queue').hidden = $('#supportQueue').hidden = role !== 'agent';

$('#filters').onsubmit = handle(async () => {
    $('article').hidden = true;
    await refresh();
});

for (const [form, path] of [['category','categories'], ['rule','rules'], ['technician','technicians']]) {
    $('#' + form).onsubmit = handle(async event => {
        const data = new FormData(event.target);
        const values = Object.fromEntries(data);
        if (form === 'rule') values.response_hours = Number(values.response_hours);
        if (form === 'technician') {
            values.skills = data.getAll('skills');
            values.available = data.has('available');
        }
        await api(path, values);
        await refresh();
        $('#notice').textContent = 'Saved.';
    });
}

async function show(id) {
    const path = 'tickets/' + id;
    const t = await api(path);
    const panel = $('article');
    panel.hidden = false;
    panel.replaceChildren();
    add(panel, 'h3', '#' + id + ' · ' + (t.subject || 'Support request') + ' · ' + t.status);
    add(panel, 'p', [t.name, t.requester_email, t.department, t.phone, t.device_number].filter(Boolean).join(' · '));
    add(panel, 'p', t.description);
    add(panel, 'p', [t.category, t.priority, t.due_at, t.technician_email].filter(Boolean).join(' · '));
    if (t.support_queue) {
        add(panel, 'p', 'Support queue: ' + t.support_queue + (t.baseline_rule ? ' (rule ' + t.baseline_rule + ')' : '') +
            (t.article_id ? ' · Article ' + t.article_id + ' was shown to the requester' : ''));
    }
    if (t.solution_steps) add(panel, 'p', 'Solution: ' + t.solution_steps);
    const history = add(panel, 'ol', '');
    for (const entry of t.history) {
        const line = add(history, 'li', entry.created_at + ' · ' + entry.author + ' · ' + entry.type + '\n' + entry.text);
        if (entry.file_name) {
            add(line, 'button', 'Download ' + entry.file_name).onclick = handle(async () => {
                const file = await api(path + '/attachments/' + entry.id);
                const link = document.createElement('a');
                link.download = file.file_name;
                link.href = 'data:application/octet-stream;base64,' + file.content;
                link.click();
            });
        }
    }
    function action(title, endpoint, names, fixed = {}) {
        const form = add(panel, 'form', '');
        for (const name of names) {
            const label = add(form, 'label', name.replace('_', ' '));
            const field = add(label, name === 'attachment' ? 'input' : 'textarea', '');
            field.name = name;
            if (name === 'attachment') field.type = 'file';
            else field.required = name !== 'comment';
        }
        add(form, 'button', title);
        form.onsubmit = handle(async () => {
            const data = Object.fromEntries(new FormData(form));
            const file = data.attachment;
            delete data.attachment;
            if (file && file.name) {
                const reader = new FileReader();
                const content = await new Promise((resolve, reject) => {
                    reader.onload = () => resolve(reader.result.split(',')[1]);
                    reader.onerror = () => reject(reader.error);
                    reader.readAsDataURL(file);
                });
                data.attachment = {file_name: file.name, content};
            }
            await api(endpoint.startsWith('/') ? endpoint : path + '/' + endpoint, {...data, ...fixed});
            await refresh();
            await show(id);
            if (endpoint === '/api/actions') $('#notice').textContent = 'Request saved. An administrator must approve it.';
        });
    }
    if (role === 'agent' && !t.technician_id && t.status === 'open') {
        if (!t.category) {
            if (!catalog.rules.length) add(panel, 'p', 'A manager must add priority rules first.');
            for (const rule of catalog.rules) {
                const category = catalog.categories.find(c => c.id === rule.category_id).name;
                action(ruleText(rule), 'classify', [], {category, urgency: rule.urgency, impact: rule.impact});
            }
        } else {
            const candidates = await api(path + '/candidates');
            if (!candidates.length) add(panel, 'p', 'No available technician with matching skills.');
            for (const tech of candidates) {
                action('Assign ' + tech.name + ' · ' + tech.workload + ' unresolved', 'assign', [], {technician_id: tech.id});
            }
        }
    }
    if (role === 'technician' && !['resolved','closed'].includes(t.status)) {
        if (t.status !== 'waiting for reply' || t.history.at(-1).type === 'reply') action('Save work note', 'note', ['text']);
        if (t.status !== 'waiting for reply') {
            action('Ask requester', 'question', ['text']);
            action('Resolve', 'resolve', ['cause','solution_steps']);
        }
    }
    if (role === 'agent' || role === 'technician') {
        // These only create a request. An administrator must approve it.
        action('Request: unlock HelpWise account', '/api/actions', ['reason'], {ticket_id: id, action: 'unlock_account'});
        action('Request: erase ticket text', '/api/actions', ['reason'], {ticket_id: id, action: 'erase_ticket_text'});
    }
    if (role === 'requester' && t.article_id && !t.feedback && t.status === 'open' && !t.technician_id) {
        const url = '/api/tickets/' + id + '/feedback';
        action('Article solved it, close ticket', url, [], {outcome:'helpful'});
        action('Article did not help', url, ['comment'], {outcome:'failed'});
        action('I need a person', url, [], {outcome:'needs_human'});
    }
    if (role === 'requester' && t.status === 'waiting for reply') action('Reply', 'reply', ['text','attachment']);
    if (role === 'requester' && t.status === 'resolved') {
        action('Confirm closure', 'feedback', [], {outcome:'solved'});
        action('Reopen', 'feedback', ['comment'], {outcome:'not solved'});
    }
}

refresh().then(() => { $('main').hidden = false; })
    .catch(error => { $('#notice').textContent = error.message; });

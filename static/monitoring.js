// Monitoring dashboard: one chart for each measure, alert inbox and recovery.
const $ = selector => document.querySelector(selector);
const percent = v => (v * 100).toFixed(1) + '%';
const MEASURES = {
    fpr: ['False positive rate', 'Requests for a person that received an article', percent, 1],
    recall: ['Article recall', 'Answerable requests that received the correct article', percent, 1],
    ece: ['Calibration error (ECE)', 'Gap between stated probability and correct answers', v => v.toFixed(3), 0],
    escalation_rate: ['Escalation rate', 'Requests that went to a person', percent, 1],
    psi: ['Population shift (PSI)', 'Change of the similarity scores against the reference', v => v.toFixed(3), 0],
    p95_ms: ['p95 retrieval time', '95% of the model calls were faster', v => v.toFixed(1) + ' ms', 0]
};
const SOURCES = {benchmark: 'Benchmark replay', tickets: 'Recent tickets', recovery: 'Recovery check'};
const W = 440, H = 200, LEFT = 48, RIGHT = 74, TOP = 14, BOTTOM = 26;

function add(parent, tag, text = '', attributes = {}) {
    const node = parent instanceof SVGElement || tag === 'svg'
        ? document.createElementNS('http://www.w3.org/2000/svg', tag) : document.createElement(tag);
    for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
    node.textContent = text;
    parent.append(node);
    return node;
}

async function api(path, data) {
    const response = await fetch(path, data && {method: 'POST', body: JSON.stringify(data),
        headers: {'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken}});
    const result = await response.json();
    if (!response.ok) throw new Error(result.error);
    return result;
}

// Runs an action, shows its error and always loads the stored state again.
async function run(message, action, button) {
    if (button) button.disabled = true;
    $('#notice').textContent = 'Working…';
    try {
        const text = await action();
        $('#notice').textContent = text || message;
    } catch (error) {
        $('#notice').textContent = error.message;
    }
    if (button) button.disabled = false;
    await refresh();
}

function triangle(x, y) { return `M${x} ${y - 6} l6 10 h-12 Z`; }

function chart(key, cycles) {
    const [title, note, format, fullScale] = MEASURES[key];
    const figure = add($('#charts'), 'figure');
    add(figure, 'figcaption', title);
    add(figure, 'p', note);
    const values = cycles.map(c => c.metrics[key]);
    const known = values.filter(v => v !== null);
    const limits = cycles.map(c => c.limits[key]);
    const highest = Math.max(...known, ...limits) * 1.15;
    // Round the top of the axis up to 1, 2, 2.5 or 5 times a power of ten.
    const power = 10 ** Math.floor(Math.log10(highest || 1));
    const top = fullScale || [1, 2, 2.5, 5, 10].map(n => n * power).find(n => n >= highest) || 1;
    const x = i => cycles.length === 1 ? (LEFT + W - RIGHT) / 2 : LEFT + 8 + i * (W - LEFT - RIGHT - 16) / (cycles.length - 1);
    const y = v => H - BOTTOM - v / top * (H - TOP - BOTTOM);
    const svg = add(figure, 'svg', '', {viewBox: `0 0 ${W} ${H}`, tabindex: 0, role: 'img',
        'aria-label': `${title}, ${cycles.length} cycles. Use the arrow keys to read values. The table below has all values.`});
    for (const part of [0, .5, 1]) {
        add(svg, 'line', '', {x1: LEFT, x2: W - RIGHT, y1: y(part * top), y2: y(part * top), stroke: 'var(--grid)'});
        add(svg, 'text', fullScale ? part * 100 + '%' : String(+(part * top).toPrecision(3)),
            {x: LEFT - 7, y: y(part * top) + 4, 'text-anchor': 'end'});
    }
    const step = Math.ceil(cycles.length / 8);
    cycles.forEach((c, i) => { if (i % step === 0) add(svg, 'text', '#' + c.id, {x: x(i), y: H - 7, 'text-anchor': 'middle'}); });

    // The limit is stored with each cycle, so a changed limit appears as a step.
    let path = `M${LEFT} ${y(limits[0])}`;
    limits.forEach((limit, i) => { if (i && limit !== limits[i - 1]) path += ` H${(x(i) + x(i - 1)) / 2} V${y(limit)}`; });
    add(svg, 'path', '', {d: path + ` H${W - RIGHT}`, fill: 'none', stroke: 'var(--muted)', 'stroke-width': 1.5, 'stroke-dasharray': '6 4'});
    const last = limits.at(-1);
    add(svg, 'text', key === 'recall' ? 'minimum' : 'maximum', {x: W - RIGHT + 6, y: y(last) - 1});
    add(svg, 'text', format(last), {x: W - RIGHT + 6, y: y(last) + 12});

    // Different sources measure different things, so only equal sources are connected.
    for (const source of Object.keys(SOURCES)) {
        let line = '';
        cycles.forEach((c, i) => {
            if (c.source === source && values[i] !== null) line += (line ? 'L' : 'M') + x(i) + ' ' + y(values[i]);
        });
        add(svg, 'path', '', {d: line, fill: 'none', stroke: `var(--${source})`, 'stroke-width': 2, 'stroke-linejoin': 'round'});
    }
    cycles.forEach((c, i) => {
        if (values[i] === null) return add(svg, 'text', '×', {x: x(i), y: y(0) - 3, 'text-anchor': 'middle'});
        const alarm = c.alarms.includes(key);
        add(svg, alarm ? 'path' : 'circle', '', {...(alarm ? {d: triangle(x(i), y(values[i])), fill: 'var(--alarm)'} :
            {cx: x(i), cy: y(values[i]), r: 4.5, fill: `var(--${c.source})`}), stroke: 'white', 'stroke-width': 2, 'paint-order': 'stroke'});
    });
    if (!known.length) add(svg, 'text', 'Not enough data yet', {x: (LEFT + W - RIGHT) / 2, y: H / 2, 'text-anchor': 'middle'});

    // Hover or arrow keys: snap to the nearest cycle.
    const cross = add(svg, 'line', '', {y1: TOP, y2: H - BOTTOM, stroke: 'var(--muted)', visibility: 'hidden'});
    const tip = add(figure, 'div', '', {class: 'tip'});
    tip.hidden = true;
    let current = cycles.length - 1;
    const show = i => {
        current = Math.max(0, Math.min(cycles.length - 1, i));
        const c = cycles[current], value = values[current];
        tip.replaceChildren();
        add(tip, 'strong', value === null ? 'Not enough data' : format(value));
        tip.append(`\nCycle ${c.id}, ${SOURCES[c.source]}\nLimit ${format(c.limits[key])}, ${c.samples[key]} samples` +
            (c.alarms.includes(key) ? '\n▲ Alarm' : ''));
        tip.hidden = false;
        cross.setAttribute('visibility', 'visible');
        cross.setAttribute('x1', x(current)); cross.setAttribute('x2', x(current));
        const px = svg.offsetLeft + x(current) * svg.getBoundingClientRect().width / W || x(current);
        tip.style.left = Math.max(0, Math.min(px + 12, figure.clientWidth - tip.offsetWidth - 4)) + 'px';
        tip.style.top = '60px';
    };
    const hide = () => { tip.hidden = true; cross.setAttribute('visibility', 'hidden'); };
    svg.onpointermove = event => {
        const box = svg.getBoundingClientRect(), at = (event.clientX - box.left) * W / box.width;
        show(cycles.reduce((best, _, i) => Math.abs(x(i) - at) < Math.abs(x(best) - at) ? i : best, 0));
    };
    svg.onpointerleave = hide;
    svg.onfocus = () => show(current);
    svg.onblur = hide;
    svg.onkeydown = event => {
        const move = {ArrowLeft: -1, ArrowRight: 1}[event.key];
        if (move) { event.preventDefault(); show(current + move); }
    };
}

function legend() {
    const box = $('#legend');
    const item = (text, tag, attributes) => {
        const span = add(box, 'span');
        add(add(span, 'svg', '', {viewBox: '0 0 26 12'}), tag, '', attributes);
        span.append(text);
    };
    for (const [source, label] of Object.entries(SOURCES))
        item(label, 'path', {d: 'M1 6 H25', stroke: `var(--${source})`, 'stroke-width': 3});
    item('Alarm limit', 'path', {d: 'M1 6 H25', stroke: 'var(--muted)', 'stroke-width': 1.5, 'stroke-dasharray': '6 4'});
    item('Limit crossed', 'path', {d: triangle(13, 7), fill: 'var(--alarm)'});
    item('Not enough data', 'text', {x: 9, y: 10});
    box.lastChild.querySelector('text').textContent = '×';
}

function reasonForm(parent, buttons) {
    const form = add(parent, 'form');
    const label = add(form, 'label', 'Reason (at least 10 characters)');
    const field = add(label, 'textarea', '', {required: '', minlength: 10});
    for (const [text, path, done] of buttons) {
        add(form, 'button', text).onclick = event => {
            event.preventDefault();
            if (form.reportValidity()) run(done, async () => { await api(path, {reason: field.value}); }, event.target);
        };
    }
}

function showAlerts(alerts) {
    const box = $('#alerts');
    box.replaceChildren();
    const lists = [box];
    if (!alerts.some(a => a.status !== 'resolved')) add(box, 'p', 'No open alerts.');
    if (alerts.some(a => a.status === 'resolved')) {
        const old = document.createElement('details');
        add(old, 'summary', 'Resolved alerts');
        lists.push(old);
    }
    for (const a of alerts) {
        const item = add(lists[a.status === 'resolved' ? 1 : 0], 'div', '', {class: 'alert'});
        add(item, 'p', 'Alert ' + a.id + ' · ' + a.status, {class: 'status'});
        add(item, 'p', a.detail);
        add(item, 'p', 'For: ' + a.recipient_role + (a.recipient ? ' (' + a.recipient + ')' : '') + ' · ' + new Date(a.created_at).toLocaleString());
        for (const e of a.events) add(item, 'p', '• ' + e.action + ' by ' + e.actor + ': ' + e.reason);
        const buttons = [];
        const url = '/api/alerts/' + a.id + '/';
        if (['new', 'escalated'].includes(a.status)) buttons.push(['Acknowledge', url + 'acknowledge', 'Alert acknowledged.']);
        if (['new', 'acknowledged'].includes(a.status)) buttons.push(['Escalate', url + 'escalate', 'Alert escalated.']);
        if (buttons.length) reasonForm(item, buttons);
    }
    if (lists[1]) box.append(lists[1]);
}

function showTable(cycles) {
    const head = $('#head'), rows = $('#rows');
    head.replaceChildren(); rows.replaceChildren();
    for (const text of ['Cycle', 'Source', 'Time', ...Object.values(MEASURES).map(m => m[0])]) add(head, 'th', text);
    for (const c of [...cycles].reverse()) {
        const row = add(rows, 'tr');
        add(row, 'td', '#' + c.id); add(row, 'td', SOURCES[c.source]); add(row, 'td', new Date(c.created_at).toLocaleString());
        for (const [key, [, , format]] of Object.entries(MEASURES)) {
            add(row, 'td', (c.metrics[key] === null ? 'not enough data' : format(c.metrics[key])) +
                (c.alarms.includes(key) ? ' ▲ alarm' : '') + ' (limit ' + format(c.limits[key]) + ')');
        }
    }
}

async function refresh() {
    const data = await api('/api/dashboard');
    $('#mode').className = data.degraded ? 'off' : 'on';
    $('#mode').textContent = data.degraded
        ? '▲ AI recommendations are paused. New requests use the fixed rules or go to a person.'
        : '✓ AI recommendations are on.';
    $('#recovery').hidden = !data.degraded;
    showAlerts(data.alerts);
    const count = Number($('#range').value);
    const cycles = count ? data.evaluations.slice(-count) : data.evaluations;
    $('#charts').replaceChildren();
    if (cycles.length) for (const key of Object.keys(MEASURES)) chart(key, cycles);
    else add($('#charts'), 'p', 'No cycle has been measured yet.');
    showTable(cycles);
    $('#attempts').replaceChildren();
    if (!data.recoveries.length) add($('#attempts'), 'p', 'None yet.');
    for (const r of data.recoveries) add($('#attempts'), 'p', `Cycle ${r.cycle_id}, ${r.requested_by}: ` +
        (r.approved ? 'passed, AI switched on.' : 'refused. ' + r.failures.join('; ') + '.') + ' Reason: ' + r.reason);
    const b = data.input_balance;
    $('#balance').textContent = ['category', 'channel'].map(name => {
        const flags = b[name].flags.map(f => f.group + ' ' + f.type.replace('_', ' ')).join(', ');
        return name + ': ' + b[name].status.replaceAll('_', ' ') + ' (' + b[name].sample_size + ' tickets, minimum ' +
            b.min_sample + ')' + (flags ? '\n  Flags: ' + flags : '');
    }).join('\n') + '\nLast ' + b.window_days + ' days. Reference: ' + b.reference;
    $('#raw').textContent = JSON.stringify(data, null, 2);
}

for (const button of document.querySelectorAll('[data-measure]')) {
    button.onclick = () => run('', async () => {
        const alarms = (await api(button.dataset.measure, {})).cycle.alarms;
        return alarms.length ? 'Alarm: ' + alarms.map(k => MEASURES[k][0]).join(', ') + '. The AI is paused.' : 'Cycle saved. No alarm.';
    }, button);
}
$('#recoverForm').onsubmit = event => {
    event.preventDefault();
    const form = event.currentTarget;
    run('All checks passed. AI recommendations are on.',
        async () => { await api('/api/monitoring/recover', {reason: form.reason.value}); }, form.querySelector('button'));
};
$('#range').onchange = refresh;
legend();
refresh().catch(error => { $('#notice').textContent = error.message; });

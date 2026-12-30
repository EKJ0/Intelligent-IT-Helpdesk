for (const time of document.querySelectorAll('time')) {
    time.textContent = new Date(time.dateTime).toLocaleString('en-GB', {
        dateStyle: 'medium', timeStyle: $('.row') ? undefined : 'short'
    });
}

if ($('#search')) $('#search').oninput = event => {
    const query = event.target.value.toLowerCase().trim();
    for (const row of document.querySelectorAll('.row')) {
        row.hidden = !row.textContent.toLowerCase().includes(query);
    }
    $('#empty').hidden = Boolean($('.row:not([hidden])'));
};

if ($('#mode')) {
    const changeMode = () => {
        const direct = $('#mode').value === 'desk';
        $('#contact').disabled = $('#contact').hidden = !direct;
        $('#extra fieldset').disabled = $('#extra').hidden = !direct;
        if ($('#previous')) {
            $('#previous').hidden = direct;
            $('#previous select').disabled = direct;
        }
        $('#mode').form.dataset.api = direct ? '/api/desk/tickets' : '/api/tickets';
    };
    $('#mode').onchange = changeMode;
    changeMode();
}

function download(url, name) {
    const link = document.createElement('a');
    link.href = url;
    link.download = name;
    link.click();
}

if ($('#export')) $('#export').onclick = handle(async () => {
    $('.account').open = false;
    $('#notice').textContent = 'Preparing export…';
    const data = await api('/api/export');
    const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], {type:'application/json'}));
    download(url, 'helpwise-export.json');
    setTimeout(() => URL.revokeObjectURL(url), 30000);
    $('#notice').textContent = '';
});

for (const button of document.querySelectorAll('[data-file]')) {
    button.onclick = handle(async () => {
        const file = await api(button.dataset.file);
        download('data:application/octet-stream;base64,' + file.content, file.file_name);
    });
}

function showReceipt(result) {
    const box = $('#receipt');
    $('#request form').hidden = true;
    box.hidden = false;
    add(box, 'h3', 'Ticket #' + result.ticket_id + ' submitted');
    add(box, 'p', 'Keep this number for follow-up. Your ticket is open with ' + result.support_queue + '.');
    if (result.article) {
        add(box, 'b', 'Rule-based suggestion · ' + result.article.title);
        add(box, 'p', result.article.content);
        add(box, 'small', 'Fixed rules selected this article without AI. IT staff will still review your request.');
    }
    add(box, 'a', 'Submit another ticket').href = '/';
    box.scrollIntoView({block:'center'});
}

// A message that has to survive the reload after a saved form.
const saved = sessionStorage.getItem('notice');
if (saved) {
    sessionStorage.removeItem('notice');
    const {text, ok} = JSON.parse(saved);
    $('#notice').textContent = text;
    $('#notice').classList.toggle('ok', ok);
}

function reload(text, ok = true) {
    if (text) sessionStorage.setItem('notice', JSON.stringify({text, ok}));
    location.reload();
}

function formValues(form) {
    const data = Object.fromEntries(new FormData(form));
    for (const field of form.querySelectorAll('[name]')) {
        if (field.matches(':disabled')) continue;
        if (field.type === 'checkbox') data[field.name] = field.checked;
        else if (field.type === 'select-multiple') data[field.name] = [...field.selectedOptions].map(o => o.value);
        else if (field.dataset.type === 'number' || field.type === 'number') data[field.name] = field.value ? Number(field.value) : null;
        else if (field.dataset.type === 'json') {
            delete data[field.name];
            Object.assign(data, JSON.parse(field.value));
        }
    }
    return data;
}

for (const form of document.querySelectorAll('form[data-api], form[data-done]')) {
    form.onsubmit = handle(async event => {
        if (form.inert) return;
        const button = event.submitter || form.querySelector('button');
        if (button.dataset.confirm && !confirm(button.dataset.confirm)) return;
        const data = formValues(form);
        if (data.previous_ticket) data.previous_ticket = Number(data.previous_ticket);
        else delete data.previous_ticket;
        if (button.value) data.outcome = button.value;
        const original = button.innerHTML;
        form.inert = true;
        button.textContent = 'Working…';
        try {
            const file = data.attachment;
            delete data.attachment;
            if (file?.name) {
                const content = await new Promise((resolve, reject) => {
                    const reader = new FileReader();
                    reader.onload = () => resolve(reader.result.split(',')[1]);
                    reader.onerror = () => reject(reader.error);
                    reader.readAsDataURL(file);
                });
                data.attachment = {file_name:file.name, content};
            }
            const path = button.dataset.api || form.dataset.api;
            const result = await api(path, data);
            if (path === '/api/auth/login') location.assign('/desk');
            else if (path === '/api/articles/rebuild') $('#notice').textContent = result.indexed + ' articles indexed.';
            else if (path === '/api/desk/tickets' && !$('#mode')) showReceipt(result);
            else if ($('#mode')) location.assign('/?ticket=' + result.ticket_id);
            else if (form.dataset.output) {
                const output = $(form.dataset.output);
                output.textContent = result.message;
                output.className = 'copy result ' + (result.verified ? 'ok' : 'bad');
                output.hidden = false;
            } else if (result.cycle && !form.dataset.done) {
                reload(result.cycle.alarms.length
                    ? 'Alarm: ' + result.cycle.alarms.join(', ') + '. AI recommendations are paused.'
                    : 'Cycle saved. No alarm.', !result.cycle.alarms.length);
            } else reload(form.dataset.done);
        } catch (error) {
            // A refused recovery was still saved as a cycle, so the page shows it.
            if ('alwaysReload' in form.dataset && !(error instanceof TypeError)) reload(error.message, false);
            else throw error;
        } finally {
            form.inert = false;
            button.innerHTML = original;
        }
    });
}

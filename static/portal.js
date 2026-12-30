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

for (const form of document.querySelectorAll('form[data-api]')) {
    form.onsubmit = handle(async event => {
        if (form.inert) return;
        const button = event.submitter || form.querySelector('button');
        const data = Object.fromEntries(new FormData(form));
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
            const path = form.dataset.api;
            const result = await api(path, data);
            if (path === '/api/auth/login') location.assign('/desk');
            else if (path === '/api/articles/rebuild') $('#notice').textContent = result.indexed + ' articles indexed.';
            else if (path === '/api/desk/tickets' && !$('#mode')) showReceipt(result);
            else if ($('#mode')) location.assign('/?ticket=' + result.ticket_id);
            else location.reload();
        } finally {
            form.inert = false;
            button.innerHTML = original;
        }
    });
}

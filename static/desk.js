const $ = selector => document.querySelector(selector);

async function api(path, data) {
    const response = await fetch(path.startsWith('/') ? path : '/api/desk/' + path, {
        method: data ? 'POST' : 'GET',
        headers: {'X-CSRF-Token': csrfToken, 'Content-Type': 'application/json'},
        body: data ? JSON.stringify(data) : undefined
    });
    if (response.status === 401 && path !== '/api/auth/login') location.href = '/login';
    const result = await response.json().catch(() => { throw Error('Service unavailable. Please try again later.'); });
    if (!response.ok) throw Error(result.error);
    return result;
}

function handle(action) {
    return async event => {
        event.preventDefault();
        $('#notice').textContent = '';
        $('#notice').classList.remove('ok');
        try {
            await action(event);
        } catch (error) {
            $('#notice').textContent = error instanceof TypeError
                ? 'Could not complete the request. Check your connection and try again.'
                : error.message;
            $('#notice').focus();
            $('#notice').scrollIntoView();
        }
    };
}

function add(parent, tag, value = '', attributes = {}) {
    const el = parent instanceof SVGElement || tag === 'svg'
        ? document.createElementNS('http://www.w3.org/2000/svg', tag) : document.createElement(tag);
    for (const [name, content] of Object.entries(attributes)) el.setAttribute(name, content);
    el.textContent = value;
    parent.append(el);
    return el;
}

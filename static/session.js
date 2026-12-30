// Shared by the start page and the ticket desk.
const csrfToken = document.querySelector('meta[name=csrf-token]').content;
const signOutLink = document.getElementById('signOut');

if (signOutLink) signOutLink.onclick = async event => {
    event.preventDefault();
    try {
        const response = await fetch('/api/auth/logout', {method: 'POST', headers: {'X-CSRF-Token': csrfToken}});
        if (!response.ok && response.status !== 401) throw Error();
        location.href = '/login';
    } catch {
        signOutLink.textContent = 'Sign out failed. Try again';
    }
};

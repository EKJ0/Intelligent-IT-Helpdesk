// Shared by the start page and the ticket desk.
const csrfToken = document.querySelector('meta[name=csrf-token]').content;
const signOutLink = document.getElementById('signOut');

if (signOutLink) signOutLink.onclick = async event => {
    event.preventDefault();
    await fetch('/api/auth/logout', {method: 'POST', headers: {'X-CSRF-Token': csrfToken}});
    location.href = '/login';
};

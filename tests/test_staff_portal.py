"""Pages of IT technicians and administrators, used through their real forms."""
import re

import pytest

from db import connect
from page import Page
from scripts.alarm_scenario import LIMITS, RecordedModel
from smart.adapter import RetrievalResult

VPN = 'My university VPN disconnects every five minutes.'
REASON = 'Checked against the description.'


@pytest.fixture
def agent(sign_in):
    return sign_in('desk@example.test', 'agent')


@pytest.fixture
def tech(sign_in):
    return sign_in('tech@example.test', 'technician')


@pytest.fixture
def ready(manager):
    """Setup through the page of the administrator."""
    Page(manager, '/admin/setup').send('Add category', name='Display', description='Screens')
    Page(manager, '/admin/setup').send('Save rule', category='Display', urgency='high', impact='one person',
                                      priority='high', response_hours=8)
    Page(manager, '/admin/setup').send('Add technician', name='Alex Demo', email='tech@example.test',
                                      skills=['Display'])


@pytest.fixture
def ticket(student):
    return student.post('/api/desk/tickets', json=dict(
        name='Sam Demo', email='sam@example.test', subject='Dark monitor',
        description='The monitor in the library stays dark.')).json['ticket_id']


@pytest.fixture
def held(student, retriever, monkeypatch):
    """An uncertain suggestion that waits in the review queue."""
    monkeypatch.setattr(retriever, 'retrieve', lambda *_, **__: RetrievalResult(
        1, 0.3, None, 'Closest article.', 'test-model', 1.0, None, 1))
    return student.post('/api/tickets', json={'description': VPN}).json['ticket_id']


# Access

STAFF_PAGES = {
    'agent': ['/desk', '/desk/tickets/1', '/desk/reviews', '/desk/reviews?status=closed', '/desk/reviews/1'],
    'technician': ['/desk'],
    'manager': ['/desk', '/admin/approvals', '/admin/articles', '/admin/setup', '/admin/reports',
                '/monitoring', '/admin/audit'],
}


@pytest.mark.parametrize('role', ['requester', *STAFF_PAGES])
def test_each_role_opens_only_its_own_pages(sign_in, ticket, held, role):
    browser = sign_in('person@example.test', role)
    allowed = STAFF_PAGES.get(role, [])
    for url in sorted({u for urls in STAFF_PAGES.values() for u in urls} - {'/desk'}):
        # A technician can open ticket pages, but this ticket is not assigned.
        expected = 200 if url in allowed else 404 if (role, url) == ('technician', '/desk/tickets/1') else 403
        page = Page(browser, url, expected)
        assert 'monitor in the library' not in page.html or expected == 200


@pytest.mark.parametrize('role', STAFF_PAGES)
def test_all_links_of_the_menu_work(sign_in, ticket, held, role):
    browser = sign_in('person@example.test', role)
    for url in STAFF_PAGES[role]:
        page = Page(browser, url)
        assert 'href="/static/portal.css"' in page.html and 'src="/static/portal.js"' in page.html
        assert '<style' not in page.html
        for link in set(page.links) - {'/api/export'}:  # Limited to a few downloads
            assert browser.get(link).status_code in (200, 302), link


def test_visitors_get_a_page_with_a_sign_in_link(client):
    page = Page(client, '/admin/audit', 401)
    assert '/login' in page.links and 'Verify audit log' not in page.html


# IT technician

def test_ticket_from_queue_to_closure(ready, agent, tech, student, ticket):
    url = f'/desk/tickets/{ticket}'
    assert url in Page(agent, '/desk?queue=triage').links
    assert Page(tech, '/desk').links.count(url) == 0
    Page(agent, url).send('Save category')
    assert url in Page(agent, '/desk?queue=assignment').links
    page = Page(agent, url)
    assert 'Save category' not in page.buttons() and 'Alex Demo · 0 unresolved' in page.text
    page.send('Assign ticket')
    assert 'Assign ticket' not in Page(agent, url).buttons()

    assert url in Page(tech, '/desk').links
    Page(tech, url).send('Save work note', text='Cable is checked.')
    Page(tech, url).send('Send question', text='Which monitor is it?')
    assert {'Resolve ticket', 'Save work note'}.isdisjoint(Page(tech, url).buttons())
    Page(student, f'/?ticket={ticket}').send('Send reply', text='The left one.')
    Page(tech, url).send('Save work note', text='Thank you.')
    Page(tech, url).send('Resolve ticket', cause='Loose cable', solution_steps='Cable replaced.')
    assert 'Resolve ticket' not in Page(tech, url).buttons()
    assert 'Cable replaced.' in Page(student, f'/?ticket={ticket}').text
    assert student.post(f'/api/desk/tickets/{ticket}/feedback', json={'outcome': 'solved'}).status_code == 200
    page = Page(agent, '/desk?status=closed')
    assert url in page.links


def test_filters_use_stored_values(ready, agent, student, ticket):
    other = student.post('/api/desk/tickets', json=dict(
        name='Sam Demo', email='sam@example.test', description='My coffee machine is leaking water.')).json['ticket_id']
    Page(agent, f'/desk/tickets/{ticket}').send('Save category')

    def found(query):
        links = Page(agent, '/desk?' + query).links
        return [t for t in (ticket, other) if f'/desk/tickets/{t}' in links]
    assert found('') == [ticket, other]
    assert found('priority=high') == found('category=Display') == found('keyword=library') == [ticket]
    assert found('queue=triage') == [other] and found('status=closed') == []
    assert found('priority=high&keyword=coffee') == []


def test_overdue_is_calculated_from_the_due_time(ready, agent, ticket, settings):
    Page(agent, f'/desk/tickets/{ticket}').send('Save category')
    assert 'Overdue' not in Page(agent, '/desk').text
    with connect(settings.database) as db:
        db.execute("UPDATE tickets SET due_at='2020-01-01T00:00:00+00:00'")
    assert 'Overdue' in Page(agent, '/desk').text


# Human review

def test_review_approve(agent, student, held):
    link = next(x for x in Page(agent, '/desk/reviews').links if x.startswith('/desk/reviews/'))
    page = Page(agent, link)
    assert 'VPN disconnects repeatedly' in page.text and 'Low confidence' in page.text and '0.30' in page.text
    page.send('Approve article', status=400, reason='short')
    page.send('Approve article', reason=REASON)
    done = Page(agent, link)
    assert REASON in done.text and 'audit record 2' in done.text and 'Approve article' not in done.buttons()
    assert link in Page(agent, '/desk/reviews?status=closed').links and link not in Page(agent, '/desk/reviews').links
    assert 'Reviewed and approved by a technician' in Page(student, f'/?ticket={held}').text


def test_review_question_and_override(agent, student, held):
    link = '/desk/reviews/1'
    Page(agent, link).send('Send question', question='Which client do you use?', reason=REASON)
    assert Page(agent, link).buttons() == []
    Page(student, f'/?ticket={held}').send('Send reply', answer='Client 5')
    page = Page(agent, link)
    assert 'Client 5' in page.text
    page.send('Override suggestion', article_id='2', reason=REASON)
    assert 'VPN credentials rejected' in Page(student, f'/?ticket={held}').text


def test_override_without_article_reaches_the_queue(agent, held):
    Page(agent, '/desk/reviews/1').send('Override suggestion', reason=REASON)
    assert f'/desk/tickets/{held}' in Page(agent, '/desk?queue=triage').links


# Administrator

def test_high_stakes_action_needs_the_administrator(agent, manager, ticket):
    url = f'/desk/tickets/{ticket}'
    for action in ('erase_ticket_text', 'unlock_account'):
        Page(agent, url).send('Request action', action=action, reason=REASON)
    assert 'library' in Page(agent, url).text
    page = Page(manager, '/admin/approvals')
    page.send('Approve and run', reason='Identity was checked.')
    page.send('Reject', index=1, reason='Not needed any more.')
    assert '[ERASED]' in Page(agent, url).text and 'library' not in Page(agent, url).text
    done = Page(manager, '/admin/approvals')
    assert done.buttons() == [] and 'Not needed any more.' in done.text


def test_knowledge_base_edit_changes_recommendations(manager, student, known_issue, settings):
    def ask():
        return student.post('/api/tickets', json={'description': known_issue}).json['article']
    assert ask()['version'] == 1
    page = Page(manager, '/admin/articles')
    index = next(i for i, f in enumerate(f for f in page.forms if 'id' in f['fields'])
                 if f['fields']['id']['value'] == '1')
    page.send('Save new version', index=index, status=409, content=article(settings)['content'])
    # The edited version is no longer on the low-risk list, so a person checks it first.
    saved = page.send('Save new version', index=index, content='Restart the approved VPN client.')
    assert (saved['version'], saved['approved'], saved['low_risk']) == (2, True, False)
    assert ask() is None
    page.send('Save new version', index=index, status=409, content='Edit of an old page.')
    assert article(settings)['content'] == 'Restart the approved VPN client.'
    Page(manager, '/admin/articles').send('Save new version', index=index, content=article(settings)['content'], approved=False)
    assert article(settings)['approved'] == 0


def article(settings, number=1):
    with connect(settings.database) as db:
        return dict(db.execute('SELECT * FROM articles WHERE id=?', (number,)).fetchone())


def test_new_article_starts_as_draft(manager, settings):
    text = dict(title='Beamer shows no picture', category='Lecture rooms', content='Check the cable first.')
    saved = Page(manager, '/admin/articles').send('Add article', **text)
    assert (saved['version'], saved['approved'], saved['demo']) == (1, False, True)
    assert article(settings, saved['id'])['title'] == text['title']
    assert 'Beamer shows no picture' in Page(manager, '/admin/articles').html
    records = Page(manager, '/admin/audit?event=catalog_change').text
    assert 'version 1, draft' in records
    assert Page(manager, '/admin/articles').send('Rebuild article index') == {'indexed': 17}


@pytest.mark.parametrize('change', [{'title': ' '}, {'content': 'x' * 5001}, {'approved': 'yes'}, {'id': 999},
                                    {'id': 1, 'version': None}])
def test_invalid_articles_are_refused(manager, settings, change):
    data = dict(title='New', category='VPN', content='Example text.', approved=True)
    assert manager.post('/api/articles', json=dict(data, **change)).status_code in (400, 404, 409)
    with connect(settings.database) as db:
        assert db.execute('SELECT count(*) FROM articles').fetchone()[0] == 18


@pytest.mark.parametrize('role', ['requester', 'agent', 'technician'])
def test_new_routes_need_the_administrator(sign_in, role):
    browser = sign_in('person@example.test', role)
    assert browser.get('/api/articles').status_code == 403
    for path in ('/api/articles', '/api/audit/verify'):
        assert browser.post(path, json={}).status_code == 403


def test_setup_edits_a_technician(ready, manager, agent, tech, ticket):
    page = Page(manager, '/admin/setup')
    page.send('Save technician', available=False)
    assert 'Not available' in Page(manager, '/admin/setup').text
    Page(agent, f'/desk/tickets/{ticket}').send('Save category')
    assert 'Assign ticket' not in Page(agent, f'/desk/tickets/{ticket}').buttons()


def test_alarm_inbox_and_recovery(app, manager, sign_in, retriever, monkeypatch):
    owner = sign_in('owner@example.test', 'manager')
    assert 'AI recommendations are on' in Page(manager, '/desk').text
    assert 'Run check and recover' not in Page(manager, '/monitoring').buttons()
    cycle = Page(manager, '/monitoring').send('Replay held-out benchmark')['cycle']
    assert cycle['alarms'] == ['fpr']
    page = Page(manager, '/monitoring')
    assert 'AI recommendations are paused' in page.text and re.search(r'fpr 0\.\d{3} \(maximum 0\.0625\)', page.text)
    page.send('Run check and recover', status=409, reason=REASON)
    page.send('Escalate', reason=REASON)
    Page(manager, '/monitoring').send('Acknowledge', status=403, reason=REASON)
    Page(owner, '/monitoring').send('Acknowledge', reason=REASON)

    # The model does not reach the default limits, so the AI stays off.
    app.extensions['retriever'] = RecordedModel()
    page = Page(manager, '/monitoring')
    page.send('Run check and recover', status=409, reason=REASON)
    refused = Page(manager, '/monitoring').text
    assert 'refused' in refused and 'recall is 0.333, below the minimum of 0.8' in refused
    app.config['MONITOR_LIMITS'].update(LIMITS)
    assert Page(manager, '/monitoring').send('Run check and recover', reason=REASON)['recovered'] is True
    page = Page(manager, '/monitoring')
    assert 'AI recommendations are on' in page.text and 'Resolved alerts (1)' in page.text
    assert 'Run check and recover' not in page.buttons()


def test_recovery_is_refused_after_a_checked_article_was_edited(app, manager, settings):
    Page(manager, '/monitoring').send('Replay held-out benchmark')
    Page(manager, '/monitoring').send('Acknowledge', reason=REASON)
    app.extensions['retriever'] = RecordedModel()
    app.config['MONITOR_LIMITS'].update(LIMITS)
    changed = dict(article(settings), content='Text that nobody has checked.')
    data = {k: changed[k] for k in ('id', 'version', 'title', 'category', 'content')}
    assert manager.post('/api/articles', json=dict(data, approved=True)).status_code == 200
    answer = Page(manager, '/monitoring').send('Run check and recover', status=409, reason=REASON)
    assert 'do not match the approved articles' in answer['error']
    assert 'AI recommendations are paused' in Page(manager, '/monitoring').text


def test_audit_log_is_verified_from_the_page(manager, student, held, settings):
    first = Page(manager, '/admin/audit').send('Verify audit log')
    assert first['verified'] is True and first['records'] == 1
    assert re.fullmatch(r'1:[0-9a-f]{64}', first['checkpoint']) and first['checkpoint'] in first['message']
    assert Page(manager, '/admin/audit').send('Verify audit log', checkpoint=first['checkpoint'])['verified']
    assert not Page(manager, '/admin/audit').send('Verify audit log', checkpoint='1:' + '0' * 64)['verified']
    with connect(settings.database) as db:
        db.execute('DROP TRIGGER audit_no_update')
        db.execute("UPDATE decision_audit SET payload=json_set(payload,'$.confidence',0.99)")
    result = Page(manager, '/admin/audit').send('Verify audit log')
    assert result['verified'] is False and 'sequence 1' in result['message']


def test_overview_counts_real_records(agent, manager, student, ticket, held):
    Page(agent, f'/desk/tickets/{ticket}').send('Request action', action='unlock_account', reason=REASON)
    text = ' '.join(Page(manager, '/desk').text.split())
    assert 'Actions to approve1' in text and 'Open AI reviews1' in text and 'Alerts to acknowledge0' in text


def test_stored_text_is_escaped(agent, student):
    student.post('/api/desk/tickets', json=dict(name='Sam', email='sam@example.test', subject='<script>alert(1)</script>',
                                                description='<img src=x onerror=alert(1)> does not load'))
    for url in ('/desk', '/desk/tickets/1'):
        html = agent.get(url).text
        assert '<script>alert' not in html and '<img src=x' not in html

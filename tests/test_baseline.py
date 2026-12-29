"""SR-03 rule-based baseline. These examples check the rules, they do not measure quality."""
import json
import subprocess
import sys

import pytest

import baseline
from config import ROOT
from db import connect, init_db

APPROVED = [a for a in json.loads((ROOT / 'knowledge_base.json').read_text(encoding='utf-8')) if a['approved']]
VPN = 'My university VPN disconnects every five minutes.'
FORM = dict(name='Sam', email='sam@example.test', description=VPN)


def decide(text, articles=APPROVED):
    return baseline.decide(text, articles)


def submit(client, description, **extra):
    response = client.post('/api/desk/tickets', json=dict(FORM, description=description, **extra))
    assert response.status_code == 201, response.data
    return response.json


@pytest.mark.parametrize('rule', baseline.RULES['article_rules'], ids=lambda r: r['id'])
def test_article_title_matches_its_own_rule(rule):
    result = decide(rule['title'])
    article = next(a for a in APPROVED if a['id'] == rule['article_id'])
    assert (result['action'], result['article_id'], result['rule']) == ('article', article['id'], rule['id'])
    # The catalogue lists the Teams sign-in article under Software.
    assert result['queue'] == ('Microsoft Teams' if article['id'] == 5 else article['category'])


def test_rules_and_catalog_agree():
    rules = baseline.RULES['article_rules']
    assert len({r['id'] for r in rules + baseline.RULES['stop_rules']}) == len(rules) + 7
    # Articles 14 and 15 are approved but concern account access, so they have no rule.
    assert {a['id'] for a in APPROVED} - {r['article_id'] for r in rules} == {14, 15}
    phrases = [p for group in [*baseline.RULES['words'].values(), *baseline.RULES['topics'].values(),
                               *(g for r in rules + baseline.RULES['stop_rules'] for g in r['all'])] for p in group]
    # A phrase that is not in normalised form could never match.
    assert all(p.startswith('@') or baseline.normalise(p).strip() == p for p in phrases)


@pytest.mark.parametrize('text, article', [
    ("I CAN'T connect to the campus Wi-Fi", 3), ('I can’t connect to eduroam', 3),
    ('Connected to the VPN, but I cannot reach the library catalogue', 8),
    ('Teams shows an error when I sign in', 5)])
def test_spelling_variants(text, article):
    assert decide(text)['article_id'] == article


@pytest.mark.parametrize('text, rule, queue', [
    ('I got a phishing email in Outlook', 'S1', baseline.SECURITY_QUEUE),
    ('Please reset my VPN password, it is rejected', 'S2', baseline.SECURITY_QUEUE),
    ('University account locked after repeated login attempts', 'S2', baseline.SECURITY_QUEUE),
    ('Cannot complete sign-in after replacing an authentication device', 'S3', baseline.SECURITY_QUEUE),
    ('Please delete the stuck print job from the campus queue', 'S4', 'Printer'),
    ('The library printer is not working and I see smoke', 'S5', 'Printer'),
    ('The campus Wi-Fi connection fails for everyone', 'S6', 'Network'),
    ('My VPN disconnects and I already restarted the client', 'S7', 'VPN'),
    ('My coffee machine is leaking water.', 'H1', baseline.GENERAL_QUEUE),
    ('My VPN disconnects when I open Outlook', 'H2', baseline.GENERAL_QUEUE),
    ('How do I install the VPN on my tablet?', 'H3', 'VPN'),
    ('My VPN disconnects and rejects my username', 'H3', 'VPN'),
    ('Draft example for a Moodle quiz attempt that will not resume', 'H3', 'Moodle')])
def test_other_cases_go_to_the_right_queue(text, rule, queue):
    result = decide(text)
    assert (result['action'], result['article_id']) == ('human', None)
    assert (result['rule'], result['queue']) == (rule, queue)


def test_only_whole_words_match():
    assert decide('The blueprinter tool is broken')['rule'] == 'H1'


def test_changed_or_withdrawn_article_goes_to_staff():
    others = APPROVED[1:]
    for articles in ([], others, [dict(APPROVED[0], version=2), *others], [dict(APPROVED[0], title='New'), *others]):
        assert (decide(VPN, articles)['rule'], decide(VPN, articles)['queue']) == ('H4', 'VPN')


def test_same_input_gives_same_decision():
    assert all(decide(VPN, order) == decide(VPN) for order in (APPROVED, APPROVED[::-1]))


def test_form_shows_article_and_keeps_the_ticket_open(client, sign_in, retriever, monkeypatch):
    def model_used(*_):
        raise AssertionError('the baseline must not use the model')
    monkeypatch.setattr(retriever, 'retrieve', model_used)
    result = submit(client, VPN)
    assert result['status'] == 'open' and result['support_queue'] == 'VPN'
    assert result['article']['title'] == 'VPN disconnects repeatedly'
    agent = sign_in('agent@example.test', 'agent')
    ticket = agent.get('/api/desk/tickets/1').json
    assert (ticket['article_id'], ticket['baseline_rule'], ticket['support_queue']) == (1, 'A1', 'VPN')
    assert ticket['category'] is None
    assert [t['id'] for t in agent.get('/api/desk/tickets?queue=triage').json] == [1]


def test_staff_filter_by_support_queue(client, sign_in):
    submit(client, 'Please reset my password today', subject='Help')
    submit(client, 'My coffee machine is leaking water.')
    agent = sign_in('agent@example.test', 'agent')

    def ids(queue):
        response = agent.get('/api/desk/tickets', query_string={'support_queue': queue})
        return [t['id'] for t in response.json]
    assert (ids(baseline.SECURITY_QUEUE), ids(baseline.GENERAL_QUEUE), ids('VPN')) == ([1], [2], [])
    page = agent.get('/desk').get_data(as_text=True)
    assert all(f'<option>{queue}</option>' in page for queue in baseline.QUEUES)


def test_subject_is_checked_too(client):
    result = submit(client, VPN, subject='Phishing')
    assert result['article'] is None and result['support_queue'] == baseline.SECURITY_QUEUE


def test_withdrawn_article_is_not_shown(client, settings):
    with connect(settings.database) as db:
        db.execute('UPDATE articles SET approved=0 WHERE id=1')
    assert submit(client, VPN)['article'] is None


def test_sensitive_request_changes_nothing_else(client, sign_in, settings):
    sign_in('sam@example.test', 'requester')

    def snapshot():
        with connect(settings.database) as db:
            tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
            return {t: [tuple(r) for r in db.execute(f'SELECT * FROM {t}')] for t in tables}
    before = snapshot()
    submit(client, 'Delete my account and reset my password now')
    after = snapshot()
    assert {t for t in after if after[t] != before[t]} == {
        'tickets', 'requesters', 'history', 'outbox', 'signals', 'sqlite_sequence'}


def test_older_database_gets_the_new_columns(settings):
    init_db(settings.database)
    with connect(settings.database) as db:
        db.execute("INSERT INTO tickets(description,status,created_at) VALUES('Old','open','2026')")
        db.execute('ALTER TABLE tickets DROP COLUMN support_queue')
        db.execute('ALTER TABLE tickets DROP COLUMN baseline_rule')
    init_db(settings.database)
    init_db(settings.database)
    with connect(settings.database) as db:
        row = db.execute('SELECT description,support_queue,baseline_rule FROM tickets').fetchone()
        assert tuple(row) == ('Old', None, None)


OFFLINE = '''
import importlib.abc, pathlib, socket, sys

class Blocked(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if name.split('.')[0] in ('numpy', 'torch', 'transformers', 'sentence_transformers', 'huggingface_hub'):
            raise ModuleNotFoundError(name)

def no_network(*args, **kwargs):
    raise OSError('network blocked')

sys.meta_path.insert(0, Blocked())
socket.socket.connect = socket.create_connection = socket.getaddrinfo = no_network
from app import create_app
from config import Settings
client = create_app(Settings(database=pathlib.Path(sys.argv[1]))).test_client()
form = dict(name='Sam', email='sam@example.test', description=sys.argv[2])
print(client.post('/api/desk/tickets', json=form).json['article']['id'])
'''


def test_works_without_network_and_model_packages(tmp_path):
    result = subprocess.run([sys.executable, '-c', OFFLINE, str(tmp_path / 'offline.db'), VPN],
                            cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == '1'

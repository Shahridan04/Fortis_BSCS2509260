import pytest
from fastapi.testclient import TestClient

from core import store, vectorstore
from core.main import app
from core.timeline import analyse, utc_timestamp, candidates


def event(phase, time, **changes):
    return dict(id=phase + str(time), action_key='revocation', phase=phase,
                timestamp=time, confirmed=True, source_check='matched', **changes)


def test_request_is_not_start_and_unknown_is_not_failure():
    result = analyse([event('requested', '2026-12-01T09:10:00Z')])['actions'][0]
    assert result['duration_seconds'] is None
    assert not result['completion_recorded']
    assert 'request time cannot substitute' in ' '.join(result['warnings'])


def test_execution_duration_conflicts_and_reversed_order():
    start = event('started', '2026-12-01T09:11:00Z')
    end = event('completed', '2026-12-01T09:13:00Z')
    assert analyse([start, end])['actions'][0]['duration_seconds'] == 120
    conflict = event('completed', '2026-12-01T09:14:00Z')
    result = analyse([start, end, conflict])['actions'][0]
    assert result['duration_seconds'] is None and len(result['conflicts']) == 1
    assert len(result['conflicts'][0]['event_ids']) == 2
    assert analyse([event('started', '2026-12-01T09:15:00Z'), end])['actions'][0]['duration_seconds'] is None


@pytest.mark.parametrize('changes', [dict(source_check='changed'), dict(source_check='missing'),
                                    dict(confirmed=False), dict(timestamp=None)])
def test_stale_unconfirmed_or_undated_blocks_duration(changes):
    start = event('started', '2026-12-01T09:11:00Z')
    end = event('completed', '2026-12-01T09:13:00Z')
    extra = dict(end, id='extra', **changes)
    assert analyse([start, end, extra])['actions'][0]['duration_seconds'] is None


def test_timestamp_requires_timezone_and_normalises_offsets():
    assert utc_timestamp('2026-12-01T10:00:00+01:00') == '2026-12-01T09:00:00Z'
    with pytest.raises(ValueError):
        utc_timestamp('2026-12-01T09:00:00')


def test_timeline_orders_fractional_seconds_chronologically():
    early = event('observation', '2026-12-01T09:00:00Z')
    later = event('observation', '2026-12-01T09:00:00.500000Z')
    assert analyse([later, early])['events'] == [early, later]


@pytest.fixture
def timeline_case():
    with TestClient(app) as client:
        eid = store.create_engagement('Timeline', store._now())['id']
        text = 'Revocation started at 2026-12-01T09:11:00Z. Awaiting completion.'
        vectorstore.add_user_document_chunks(eid, 'ticket.txt', [text])
        source = client.get(f'/reviews/{eid}/context').json()['sources'][0]
        payload = dict(action_key='IR-04 revocation', phase='started',
                       timestamp='2026-12-01T09:11:00Z', timestamp_text='2026-12-01T09:11:00Z',
                       source_id=source['id'], fingerprint=source['fingerprint'], excerpt=text,
                       confirmed=True, note='Analyst linked this execution start to IR-04.')
        yield client, eid, payload


def test_save_restart_integrity_and_scoped_deletion(timeline_case):
    client, eid, payload = timeline_case
    response = client.post(f'/timeline/{eid}', json=payload)
    assert response.status_code == 200
    saved = response.json()
    store.init_db()
    assert client.get(f'/timeline/{eid}').json()['events'][0]['source_check'] == 'matched'
    other = store.create_engagement('Other timeline', store._now())['id']
    assert client.post(f'/timeline/{other}', json=payload).status_code == 400
    assert client.delete(f"/timeline/{other}/{saved['id']}").status_code == 404
    vectorstore._user_docs.update(ids=[payload['source_id']], documents=['Replaced'])
    assert client.get(f'/timeline/{eid}').json()['events'][0]['source_check'] == 'changed'
    vectorstore.clear_engagement(eid)
    assert client.get(f'/timeline/{eid}').json()['events'][0]['source_check'] == 'missing'
    store.delete_engagement(eid)
    with store._conn() as conn:
        assert conn.execute('SELECT count(*) FROM timeline_events WHERE engagement_id=?', (eid,)).fetchone()[0] == 0


@pytest.mark.parametrize('changes,code', [
    ({'excerpt': 'invented'}, 400), ({'fingerprint': '0' * 64}, 409),
    ({'timestamp': '2026-12-01T09:12:00Z'}, 400), ({'timestamp_text': ''}, 400),
    ({'note': ' '}, 400), ({'action_key': ' '}, 400), ({'phase': 'success'}, 422),
])
def test_reject_invalid_events(timeline_case, changes, code):
    client, eid, payload = timeline_case
    assert client.post(f'/timeline/{eid}', json=dict(payload, **changes)).status_code == code


def test_unknown_time_is_preserved_and_event_can_be_deleted(timeline_case):
    client, eid, payload = timeline_case
    saved = client.post(f'/timeline/{eid}', json=dict(payload, timestamp='', timestamp_text='')).json()
    assert saved['timestamp'] is None
    assert client.delete(f"/timeline/{eid}/{saved['id']}").status_code == 200
    assert client.get(f'/timeline/{eid}').json()['events'] == []


def test_candidates_are_unconfirmed_and_ambiguous_lines_undated(timeline_case):
    client, eid, payload = timeline_case
    context = client.get(f'/timeline/{eid}/context').json()
    assert context['candidates'][0]['timestamp'] == payload['timestamp']
    assert not context['candidates'][0]['confirmed']
    source = dict(context['sources'][0], text='Requested at 2026-12-01T09:10:00Z; completed at 2026-12-01T09:12:00Z')
    items, truncated = candidates([source])
    assert items[0]['phase'] == 'observation' and items[0]['timestamp'] is None
    assert not truncated


def test_timeline_and_combined_exports_keep_provenance(timeline_case):
    client, eid, payload = timeline_case
    assert client.post(f'/timeline/{eid}', json=payload).status_code == 200
    exported = client.get(f'/timeline/{eid}/export/json').json()
    assert exported['events'][0]['excerpt'] == payload['excerpt']
    assert exported['actions'][0]['duration_seconds'] is None
    assert payload['fingerprint'] in client.get(f'/timeline/{eid}/export/md').text
    assert 'Incident timeline' in client.get(f'/reviews/{eid}/export/md').text
    assert client.get(f'/reviews/{eid}/export/json').json()['timeline']['events'] == exported['events']
    assert client.get(f'/timeline/{eid}/export/html').status_code == 400


def test_manual_tags(timeline_case):
    client, eid, payload = timeline_case
    url = f'/timeline/{eid}'
    catalogue = client.get(url + '/context').json()['techniques']
    assert catalogue['T1566']['tactic'] == 'Initial Access' and 'TA0001' not in catalogue
    tag = dict(id='T1566', justification='Analyst assessment', reviewed=True)
    for tags in [[tag, tag], [dict(tag, id='TA0001')], [dict(tag, justification=' ')]]:
        assert client.post(url, json=dict(payload, tags=tags)).status_code == 400
    event = client.post(url, json=dict(payload, tags=[tag])).json()
    path = f"/{event['id']}/tags"
    other = store.create_engagement('Other tags', store._now())['id']
    assert client.post(f'/timeline/{other}' + path, json={'tags': []}).status_code == 404
    def read():
        return client.get(url).json()['events'][0]['tags']
    assert read()[0]['status'] == 'reviewed'
    assert client.post(url + path, json={'tags': []}).status_code == 200 and not read()
    edits = {'tags': [tag, dict(tag, id='T1078', reviewed=False)]}
    assert client.post(url + path, json=edits).json()['excerpt'] == payload['excerpt']
    assert [t['status'] for t in read()] == ['reviewed', 'pending']
    vectorstore._user_docs.update(ids=[payload['source_id']], documents=['Replaced'])
    assert read()[0]['status'] == 'changed'
    assert client.post(url + path, json=edits).status_code == 409
    vectorstore.clear_engagement(eid)
    assert read()[0]['status'] == 'missing'
    assert client.post(url + path, json=edits).status_code == 409


def test_suggestion_review_and_reports(timeline_case):
    client, eid, payload = timeline_case
    url = '/timeline/' + eid
    text = 'Employee reported a phishing email.'
    vectorstore.add_user_document_chunks(eid, 'mail.txt', [text])
    source = next(s for s in client.get(url + '/context').json()['sources'] if s['filename'] == 'mail.txt')
    request = dict(source_id=source['id'], fingerprint=source['fingerprint'], excerpt=text)
    response = client.post(url + '/suggest', json=request).json()
    assert response['suggestions'] == [dict(id='T1566', method='catalogue', evidence=text)]
    assert not client.get(url).json()['events']
    assert client.post(url + '/suggest', json=dict(request, excerpt='invented')).status_code == 400
    assert client.post(url + '/suggest', json=dict(request, fingerprint='0'*64)).status_code == 409
    tag = dict(id='T1566', method='catalogue', justification='Reported email')
    event = dict(payload, **request, timestamp='', timestamp_text='', tags=[tag])
    assert client.post(url, json=event).status_code == 200
    for endpoint in [url, '/reviews/' + eid]:
        data = client.get(endpoint + '/export/json').json()
        data = data.get('timeline', data)
        assert data['attack_summary']['needs_review'] == 1
        assert data['events'][0]['tags'][0]['technique'] == 'Phishing'
        md = client.get(endpoint + '/export/md').text
        assert all(x in md for x in ['T1566', 'Initial Access', 'Reported email', 'pending', 'catalogue'])


def test_semantic_review_abstains_and_falls_back(monkeypatch):
    from core import timeline_suggestions as ts
    entries = {'T1566': dict(id='T1566', title='Phishing', text='Email report')}
    monkeypatch.setattr(ts.embeddings, '_BACKEND', 'sentence-transformers')
    monkeypatch.setattr(ts, '_vectors', lambda _: [[1, 0]])
    monkeypatch.setattr(ts.embeddings, 'embed_texts', lambda _: [[1, 0]])
    assert ts.suggest('Employee reported suspicious email.', entries)['suggestions'][0]['method'] == 'semantic'
    assert not ts.suggest('No phishing was observed.', entries)['suggestions']
    monkeypatch.setattr(ts.embeddings, 'embed_texts', lambda _: [[0, 1]])
    assert not ts.suggest('Routine meeting today.', entries)['suggestions']
    def unavailable(_):
        raise RuntimeError('Model not installed')
    monkeypatch.setattr(ts, '_vectors', unavailable)
    assert ts.suggest('Reported phishing email.', entries)['suggestions'][0]['method'] == 'catalogue'


def test_synthetic_timeline_rule_dataset():
    from evaluation.evaluate_timeline import evaluate
    result = evaluate()
    assert result['passed'] == result['total'] == 8
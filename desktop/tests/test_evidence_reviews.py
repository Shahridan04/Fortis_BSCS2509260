import pytest
from fastapi.testclient import TestClient

from core import store, vectorstore
from core.main import app
from core.routers import reviews


@pytest.fixture
def review_case():
    with TestClient(app) as client:
        eng = store.create_engagement('Review tests', store._now())['id']
        mid = store.append_chat_message(eng, 'assistant', 'Containment failed. More details.')
        vectorstore.add_user_document_chunks(eng, 'ticket.txt', ['Revocation requested. Awaiting confirmation.'])
        source = client.get(f'/reviews/{eng}/context').json()['sources'][0]
        payload = dict(message_id=mid, claim='Containment failed.', status='evidence_needed',
                       source_id=source['id'], fingerprint=source['fingerprint'],
                       excerpt='Awaiting confirmation.', note='Outcome unconfirmed; obtain completion log.')
        yield client, eng, payload


def test_save_restore_and_exports(review_case):
    client, eng, payload = review_case
    assert client.post(f'/reviews/{eng}', json=payload).status_code == 200
    store.init_db()  # repeated startup must preserve reviews
    saved = client.get(f'/reviews/{eng}').json()['reviews'][0]
    assert saved['source_check'] == 'matched'
    assert saved['original_answer'] == 'Containment failed. More details.'
    assert saved['message_check'] == 'matched'
    assert saved['note'] == payload['note']
    exported = client.get(f'/reviews/{eng}/export/json')
    assert exported.json()['reviews'][0]['claim'] == payload['claim']
    md = client.get(f'/reviews/{eng}/export/md')
    assert 'Analyst assessed' in md.text and 'Outcome unconfirmed' in md.text
    assert 'attachment;' in md.headers['content-disposition']


@pytest.mark.parametrize('changes,code', [
    ({'claim':'Invented claim'},400), ({'status':'verified'},400),
    ({'excerpt':'Invented evidence'},400), ({'fingerprint':'bad'},409),
    ({'note':'   '},400), ({'source_id':'another-engagement'},400),
    ({'message_id':999999},400),
    ({'status':'supported','source_id':'','fingerprint':'','excerpt':''},400),
])
def test_reject_invalid_links(review_case, changes, code):
    client, eng, payload = review_case
    payload.update(changes)
    assert client.post(f'/reviews/{eng}',json=payload).status_code == code


def test_status_needs_source_only_for_supported(review_case):
    client, eng, payload = review_case
    payload.update(source_id='',fingerprint='',excerpt='',status='inference')
    assert client.post(f'/reviews/{eng}',json=payload).status_code == 200
    assert client.get(f'/reviews/{eng}').json()['reviews'][0]['source_check'] == 'not_attached'


def test_stale_missing_and_message_retention(review_case):
    client, eng, payload = review_case
    client.post(f'/reviews/{eng}',json=payload)
    vectorstore._user_docs.update(ids=[payload['source_id']], documents=['Changed ticket'])
    assert client.get(f'/reviews/{eng}').json()['reviews'][0]['source_check'] == 'changed'
    vectorstore.clear_engagement(eng)
    store.clear_chat_history(eng)
    review = client.get(f'/reviews/{eng}/export/json').json()['reviews'][0]
    assert review['source_check'] == 'missing'
    assert review['message_check'] == 'missing_or_changed'
    assert review['review_needed']
    assert review['original_answer'] == 'Containment failed. More details.'


def test_review_outlives_recent_answer_window(review_case):
    client, eng, payload = review_case
    assert client.post(f'/reviews/{eng}', json=payload).status_code == 200
    with store._conn() as conn:
        conn.executemany(
            'INSERT INTO chat_messages (engagement_id, role, content, created_at) VALUES (?,?,?,?)',
            [(eng, 'assistant', 'Later answer', store._now())] * 500)
    saved = client.get(f'/reviews/{eng}/export/json').json()['reviews'][0]
    assert saved['message_check'] == 'matched'
    assert not saved['review_needed']
    with store._conn() as conn:
        conn.execute('UPDATE chat_messages SET content=? WHERE id=?', ('Edited', payload['message_id']))
    assert client.get(f'/reviews/{eng}').json()['reviews'][0]['message_check'] == 'missing_or_changed'


def test_cross_engagement_and_deletion(review_case):
    client, eng, payload = review_case
    other = store.create_engagement('Other',store._now())['id']
    other_mid = store.append_chat_message(other, 'assistant', payload['claim'])
    rejected = client.post(f'/reviews/{other}', json=dict(payload, message_id=other_mid))
    assert rejected.status_code == 400 and 'Source' in rejected.json()['detail']
    created = client.post(f'/reviews/{eng}',json=payload).json()
    assert client.post(f'/reviews/{other}',json=payload).status_code == 400
    assert client.delete(f"/reviews/{other}/{created['id']}").status_code == 404
    store.delete_engagement(eng)
    with store._conn() as conn:
        assert conn.execute('SELECT count(*) FROM evidence_reviews WHERE engagement_id=?',(eng,)).fetchone()[0] == 0


def test_supported_and_safe_markdown(review_case):
    client, eng, payload = review_case
    payload.update(status='supported',note='<script>alert(1)</script> [link](https://example.com)')
    assert client.post(f'/reviews/{eng}',json=payload).status_code == 200
    md = client.get(f'/reviews/{eng}/export/md').text
    assert '    <script>alert(1)</script> [link](https://example.com)' in md
    assert client.get(f'/reviews/{eng}/export/pdf').status_code == 400
    assert client.get('/reviews/missing/context').status_code == 404


def test_contradiction_requires_source_and_export_preserves_gap(review_case):
    client, eng, payload = review_case
    without_source = dict(payload, status='contradicted', source_id='', fingerprint='', excerpt='')
    assert client.post(f'/reviews/{eng}', json=without_source).status_code == 400
    assert client.post(f'/reviews/{eng}', json=dict(payload, status='contradicted')).status_code == 200
    gap = 'Obtain the ticket completion time and post-containment logs.'
    assert client.post(f'/reviews/{eng}', json=dict(without_source, status='evidence_needed', evidence_gap=gap)).status_code == 200
    exported = client.get(f'/reviews/{eng}/export/json').json()
    assert exported['schema_version'] == 3
    assert exported['summary']['contradicted'] == 1
    assert exported['reviews'][1]['evidence_gap'] == gap
    md = client.get(f'/reviews/{eng}/export/md').text
    assert gap in md
    assert md.count(f"### Answer #{payload['message_id']}") == 1
    assert '    Containment failed. More details.' in md
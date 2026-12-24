import json

import httpx
from fastapi.testclient import TestClient

from biogen import llm_review, store
from biogen.app import app


client = TestClient(app)


def saved_case():
    case = store.create(dict(
        title='Private title', researcher='Private researcher', collection_notes='Private notes',
        target_disease='Private indication', image='private-image.jpg',
        confirmed=True, scientific_name='Ocimum tenuiflorum', plant_part='leaves',
        source_url='https://doi.org/10.17632/example?private-token=secret',
    ))
    return store.update(case['id'], case['revision'], {'stage': 'C1'}, 'Profile saved')


def provider_response(citation='E1'):
    draft = {
        name: [{'text': text, 'evidence_ids': [citation]}] for name, text in [
            ('findings', 'The case includes a saved plant profile.'),
            ('uncertainties', 'Independent specimen authentication is missing.'),
            ('expert_questions', 'What evidence would verify the specimen identity?'),
        ]
    }
    return httpx.Response(200, json={'status': 'completed', 'output': [
        {'type': 'reasoning'},
        {'type': 'message', 'content': [{'type': 'output_text', 'text': json.dumps(draft)}]},
    ]}, request=httpx.Request('POST', llm_review.RESPONSES_URL))


def post_draft(case):
    return client.post(f'/api/cases/{case["id"]}/evidence-draft', json={'revision': case['revision']})


def test_openai_draft_uses_saved_revision_and_excludes_private_fields(monkeypatch):
    monkeypatch.setenv('OPENAI_API_KEY', 'test-key')
    monkeypatch.setenv('BIOGEN_OPENAI_MODEL', 'test-model')
    case = saved_case()

    def post(url, *, headers, json, timeout):
        assert url == llm_review.RESPONSES_URL
        assert headers['Authorization'] == 'Bearer test-key' and timeout > 0
        assert json['model'] == 'test-model' and json['store'] is False
        assert json['text']['format']['strict'] is True
        assert 'tools' not in json
        for excluded in ('Private', 'private-image', 'private-token', case['id'], 'test-key'):
            assert excluded not in json['input']
        assert 'Ocimum tenuiflorum' in json['input']
        return provider_response()

    monkeypatch.setattr(llm_review.httpx, 'post', post)
    response = post_draft(case)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result['revision'] == case['revision'] and result['stage'] == 'C1'
    assert result['draft']['findings'][0]['evidence_ids'] == ['E1']
    assert result['evidence'][0]['url'] == 'https://doi.org/10.17632/example'
    assert store.get(case['id']) == case


def test_missing_key_and_stale_request_do_not_call_openai(monkeypatch):
    monkeypatch.delenv('OPENAI_API_KEY', raising=False)
    case = saved_case()

    def unexpected(*args, **kwargs):
        raise AssertionError('OpenAI must not be called')

    monkeypatch.setattr(llm_review.httpx, 'post', unexpected)
    assert post_draft(case).status_code == 503
    assert post_draft(dict(case, revision=0)).status_code == 409


def test_invalid_citation_is_rejected(monkeypatch):
    monkeypatch.setenv('OPENAI_API_KEY', 'test-key')
    monkeypatch.setattr(llm_review.httpx, 'post', lambda *a, **kw: provider_response('E999'))
    case = saved_case()
    response = post_draft(case)
    assert response.status_code == 502 and 'unknown case record' in response.json()['detail']
    assert store.get(case['id']) == case


def test_draft_is_discarded_after_concurrent_edit(monkeypatch):
    monkeypatch.setenv('OPENAI_API_KEY', 'test-key')
    case = saved_case()

    def post(*args, **kwargs):
        store.update(case['id'], case['revision'], {}, 'Concurrent review')
        return provider_response()

    monkeypatch.setattr(llm_review.httpx, 'post', post)
    assert post_draft(case).status_code == 409

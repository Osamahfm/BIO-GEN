import json

import httpx
import pytest
from fastapi.testclient import TestClient

from biogen import llm_review, store
from biogen.app import app


client = TestClient(app)


@pytest.fixture(autouse=True)
def isolate_provider_environment(monkeypatch):
    for name in ('BIOGEN_LLM_PROVIDER', 'OPENAI_API_KEY', 'GROQ_API_KEY', 'BIOGEN_GROQ_MODEL', 'BIOGEN_OPENAI_MODEL'):
        monkeypatch.delenv(name, raising=False)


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


@pytest.mark.parametrize(('provider_error', 'expected', 'retry_after'), [
    ({'code': 'credit_balance_exhausted', 'type': 'insufficient_quota'}, 'balance is depleted', None),
    ({'code': 'project_spend_limit_exceeded', 'type': 'insufficient_quota'}, 'project reached its spend limit', None),
    ({'type': 'insufficient_quota'}, 'insufficient quota', None),
    ({'code': 'rate_limit_exceeded'}, 'Retry in 30 seconds', '30'),
    (None, 'OpenAI limited this request', None),
])
def test_openai_429_reports_the_limit_without_exposing_provider_text(monkeypatch, provider_error, expected, retry_after):
    monkeypatch.setenv('OPENAI_API_KEY', 'test-key')
    request = httpx.Request('POST', llm_review.RESPONSES_URL)
    if provider_error is None:
        upstream = httpx.Response(429, text='Private provider error', request=request)
    else:
        upstream = httpx.Response(429, json={'error': {**provider_error, 'message': 'Private provider error'}},
                                  headers={'Retry-After': '30'}, request=request)
    monkeypatch.setattr(llm_review.httpx, 'post', lambda *a, **kw: upstream)
    case = saved_case()
    response = post_draft(case)
    assert response.status_code == 429 and expected in response.json()['detail']
    assert response.headers.get('Retry-After') == retry_after
    assert 'Private provider error' not in response.text
    assert store.get(case['id']) == case


@pytest.mark.parametrize('citation, status', [('E1', 200), ('E999', 502)])
def test_groq_uses_its_own_key_and_validates_citations(monkeypatch, citation, status):
    monkeypatch.setenv('OPENAI_API_KEY', 'openai-fixture')
    monkeypatch.setenv('GROQ_API_KEY', 'groq-fixture')
    monkeypatch.setenv('BIOGEN_LLM_PROVIDER', 'groq')
    case = saved_case()
    structured = provider_response(citation).json()['output'][1]['content'][0]['text']

    def post(url, *, headers, json, timeout):
        assert url == llm_review.GROQ_URL and headers['Authorization'] == 'Bearer groq-fixture'
        assert json['model'] == 'openai/gpt-oss-20b'
        assert json['response_format']['json_schema']['strict'] is True
        assert 'store' not in json and 'tools' not in json
        snapshot = json['messages'][1]['content']
        assert 'Ocimum tenuiflorum' in snapshot and 'Private' not in snapshot and case['id'] not in snapshot
        return httpx.Response(200, json={'choices': [
            {'finish_reason': 'stop', 'message': {'content': structured}},
        ]}, request=httpx.Request('POST', url))

    monkeypatch.setattr(llm_review.httpx, 'post', post)
    response = post_draft(case)
    assert response.status_code == status, response.text
    if status == 200:
        assert response.json()['provider'] == 'Groq'
    assert store.get(case['id']) == case


def test_provider_status_selects_groq_when_it_is_the_only_key(monkeypatch):
    monkeypatch.setenv('GROQ_API_KEY', 'groq-fixture')
    assert llm_review.provider_status() == dict(enabled=True, provider='Groq', model='openai/gpt-oss-20b')


def test_missing_selected_provider_key_does_not_fall_back(monkeypatch):
    monkeypatch.setenv('OPENAI_API_KEY', 'openai-fixture')
    monkeypatch.setenv('BIOGEN_LLM_PROVIDER', 'groq')
    response = post_draft(saved_case())
    assert response.status_code == 503 and 'GROQ_API_KEY' in response.json()['detail']

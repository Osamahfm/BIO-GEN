import pytest
from biogen import molecular_evidence, safety_evidence

from test_workflow import client, confirm, make_case, upload


def test_molecular_uses_saved_case_structure_and_real_chembl_model(monkeypatch):
    case = confirm(upload(make_case()))
    url = f'/api/cases/{case["id"]}'
    assert client.post(url + '/molecular', json={'revision': case['revision'], 'compound_index': 0}).status_code == 422
    c2 = client.post(url + '/quality', json={'revision': case['revision']}).json()
    c3 = client.post(url + '/discovery', json={'revision': c2['revision']}).json()
    c4r = client.post(url + '/production', json={'revision': c3['revision'], 'automatic': True, 'what_if': {
        'name': 'Automatic search', 'low_supply': 4, 'nominal_supply': 10,
        'high_supply': 12, 'reaction_capacity': 6}})
    assert c4r.status_code == 200, c4r.text
    c4 = c4r.json()
    compounds = c4['discovery']['compounds']
    index = next(i for i, row in enumerate(compounds) if row['name'] == 'Eugenol')
    request = {'revision': c4['revision'], 'compound_index': index}
    assert client.post(url + '/molecular', json={**request, 'compound_index': len(compounds)}).status_code == 422
    response = client.post(url + '/molecular', json={**request, 'human_only': False})
    assert response.status_code == 200, response.text
    c5 = response.json()
    result = c5['molecular_prediction']
    assert c5['stage'] == 'C5'
    assert result['input_revision'] == c4['revision']
    assert result['compound']['smiles'] == compounds[index]['smiles']
    assert result['ranked_target_count'] == result['model_target_count'] == 786
    assert result['targets'][0]['id'] == 'CHEMBL1944'
    assert result['targets'][0]['score'] == pytest.approx(.9435, abs=.0002)
    assert result['properties']['mw'] == compounds[index]['descriptors']['mw']
    assert client.post(url + '/molecular', json=request).status_code == 409
    updated = client.post(url + '/molecular', json={**request, 'revision': c5['revision']}).json()
    human = updated['molecular_prediction']
    assert human['ranked_target_count'] == 631
    assert all(target['organism'] == 'Homo sapiens' for target in human['targets'])
    assert human['targets'] == sorted(human['targets'], key=lambda target: -target['score'])
    assert 'ChEMBL 36 multitask neural network' in client.get(url + '/report').text
    assert client.get(url).json()['molecular_prediction'] == human
    chosen = human['targets'][0]
    revision = updated['revision']
    assert client.post(url + '/molecular-evidence', json={'revision': revision, 'target_id': 'CHEMBL999999'}).status_code == 422
    assert client.post(url + '/safety-shortlist', json={'revision': revision, 'target_ids': ['CHEMBL999999']}).status_code == 422
    monkeypatch.setattr(molecular_evidence, 'lookup', lambda _result, _target: {
        'activity': {'status': 'no_activity'}, 'disease': {'status': 'found', 'rows': []},
        'similarity': {'status': 'no_reference'},
    })
    lookup = client.post(url + '/molecular-evidence', json={'revision': revision, 'target_id': chosen['id']})
    assert lookup.status_code == 200, lookup.text
    enriched = lookup.json()
    saved = client.post(url + '/safety-shortlist', json={'revision': enriched['revision'], 'target_ids': [chosen['id']]})
    assert saved.status_code == 200, saved.text
    case = saved.json()
    entry = case['safety_shortlist'][result['compound']['smiles']]
    assert entry['targets'][0]['evidence']['activity']['status'] == 'no_activity'
    assert len(entry['unresolved_questions']) == 2
    assert 'Process 6 shortlist' in client.get(url + '/report').text
    request = {'revision': case['revision'], 'compound_smiles': result['compound']['smiles']}
    assert client.post(url + '/admet', json={**request, 'compound_smiles': 'O'}).status_code == 422
    response = client.post(url + '/admet', json=request)
    assert response.status_code == 200, response.text
    case = response.json()
    safety = case['admet_runs'][request['compound_smiles']]
    assert case['stage'] == 'C6'
    assert safety['input_revision'] == request['revision']
    assert safety['shortlisted_targets'] == entry['targets']
    endpoints = {row['id']: row for row in safety['endpoints']}
    assert len(endpoints) == 41
    assert endpoints['hERG']['value'] == pytest.approx(.17788, abs=.0005)
    assert endpoints['Half_Life_Obach']['status'] == 'outside_endpoint_range'
    assert endpoints['Half_Life_Obach']['value'] is None
    assert endpoints['Half_Life_Obach']['raw_value'] < 0
    assert next(row for row in safety['signals'] if row['name'] == 'Kidney injury')['endpoint'] is None
    assert 'ADMET &amp; Organ-Risk Prediction' in client.get(url + '/report').text
    assert client.post(url + '/admet', json=request).status_code == 409
    assert client.get(url).json()['admet_runs'][request['compound_smiles']] == safety
    other_index = next(i for i, row in enumerate(compounds) if row['name'].casefold() == 'rosmarinic acid')
    other = client.post(url + '/molecular', json={'revision': case['revision'], 'compound_index': other_index}).json()
    target = other['molecular_prediction']['targets'][0]['id']
    shortlisted = client.post(url + '/safety-shortlist', json={'revision': other['revision'], 'target_ids': [target]})
    assert shortlisted.status_code == 200, shortlisted.text
    response = client.post(url + '/admet-batch', json={'revision': shortlisted.json()['revision']})
    assert response.status_code == 200, response.text
    case = response.json()
    key = request['compound_smiles']
    second = compounds[other_index]['smiles']
    assert len(case['admet_runs']) == 2
    herg = lambda run: next(row['value'] for row in run['endpoints'] if row['id'] == 'hERG')
    assert herg(case['admet_runs'][key]) != herg(case['admet_runs'][second])
    assert any(flag['endpoint'] == 'Half_Life_Obach' for flag in case['admet_runs'][key]['flags'])
    monkeypatch.setattr(safety_evidence, 'lookup', lambda compound, endpoint: {
        'literature': {'status': 'no_hits', 'rows': [], 'hit_count': 0},
        'measurements': {'status': 'no_measurements', 'rows': []},
    })
    request = {'revision': case['revision'], 'compound_smiles': key, 'endpoint': 'hERG'}
    assert client.post(url + '/admet-evidence', json={**request, 'endpoint': 'unknown'}).status_code == 422
    lookup = client.post(url + '/admet-evidence', json=request)
    assert lookup.status_code == 200, lookup.text
    case = lookup.json()
    assert case['admet_runs'][key]['endpoint_evidence']['hERG']['lookup']['literature']['status'] == 'no_hits'
    handoff = client.post(url + '/formulation-input', json={**request, 'revision': case['revision']})
    assert handoff.status_code == 200, handoff.text
    case = handoff.json()
    assert {row['id'] for row in case['formulation_input']['estimates']} == {
        'HIA_Hou', 'Solubility_AqSolDB', 'Caco2_Wang'}
    review_payload = {**request, 'revision': case['revision'], 'reviewer': 'Team reviewer',
                      'outcome': 'conflicting', 'notes': 'Conflicting assay conditions need review.'}
    assert client.post(url + '/admet-evidence-review', json=review_payload).status_code == 422
    review = client.post(url + '/admet-evidence-review', json={**review_payload, 'citation_url': 'https://example.org/test'})
    assert review.status_code == 200, review.text
    case = review.json()
    assert case['formulation_input']['endpoint_evidence']['hERG']['review']['outcome'] == 'conflicting'
    assert 'Formulation intake' in client.get(url + '/report').text
    comparison_request = {'revision': case['revision'], 'target_id': chosen['id'], 'evidence_objective': True}
    response = client.post(url + '/candidate-comparison', json=comparison_request)
    assert response.status_code == 200, response.text
    case = response.json()
    comparison = case['candidate_comparison']
    assert len(comparison['candidates']) == 2
    assert comparison['target']['id'] == chosen['id']
    assert {row['key'] for row in comparison['objectives']} == {'target_score', 'hERG', 'DILI', 'AMES', 'evidence'}
    assert all(row['production']['status'] == 'modeled' for row in comparison['candidates'])
    assert comparison['candidates'][0]['objectives']['target_score'] != comparison['candidates'][1]['objectives']['target_score']
    assert client.get(url + '/candidate-comparison').json()['current']
    assert client.post(url + '/candidate-comparison', json=comparison_request).status_code == 409
    best = next(row for row in comparison['candidates'] if row['frontier'])
    selection_request = {'revision': case['revision'], 'compound_smiles': best['compound']['smiles'],
                         'comparison_revision': comparison['input_revision'], 'reason': 'Review the displayed trade-offs.'}
    response = client.post(url + '/candidate-selection', json=selection_request)
    assert response.status_code == 200, response.text
    case = response.json()
    assert case['candidate_selection']['compound'] == best['compound']
    assert case['formulation_input']['production_context'] == best['production']
    assert client.get(url + '/candidate-comparison').json()['selection']['compound'] == best['compound']
    assert 'Connected candidate comparison' in client.get(url + '/report').text
    changed_review = client.post(url + '/admet-evidence-review', json={
        'revision':case['revision'], 'compound_smiles':key, 'endpoint':'hERG', 'reviewer':'Test researcher',
        'outcome':'insufficient', 'notes':'Further exact-compound evidence is required.'})
    assert changed_review.status_code == 200, changed_review.text
    case = changed_review.json()
    assert client.get(url + '/candidate-comparison').json()['current'] is False
    assert client.get(url + '/candidate-comparison').json()['selection'] is None
    assert client.post(url + '/candidate-selection', json={**selection_request, 'revision':case['revision']}).status_code == 409
    changed = confirm(case, part='root')
    assert changed['molecular_prediction'] is None
    assert changed['safety_shortlist'] == {}
    assert changed['admet_runs'] == {}
    assert changed['formulation_input'] is None
    assert changed['candidate_comparison'] is None
    assert changed['candidate_selection'] is None

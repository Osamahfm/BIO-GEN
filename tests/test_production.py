from test_workflow import client, confirm, make_case, upload


def test_production_uses_c3_and_invalidates_when_inputs_change():
    case = make_case()
    url = f'/api/cases/{case["id"]}'
    assert client.post(url + '/production', json={'revision': 0}).status_code == 422
    case = confirm(upload(case))
    quality = client.post(url + '/quality', json={'revision': case['revision']})
    assert quality.status_code == 200, quality.text
    discovery = client.post(url + '/discovery', json={'revision': quality.json()['revision']})
    assert discovery.status_code == 200, discovery.text
    c3 = discovery.json()
    config = client.get(url + '/production').json()
    assert config['available'], config['reason']
    assert config['target']['name'].casefold() == 'eugenol'
    assert config['target']['part_status'] == 'reported_for_selected_part'
    assert set(config['models']) == {'eugenol', 'rosmarinic-acid', 'ursolic-acid', 'apigenin', 'linalool'}
    assert all(model['available'] for model in config['models'].values())
    result = client.post(url + '/production', json={'revision': c3['revision']})
    assert result.status_code == 200, result.text
    c4 = result.json()
    assert c4['stage'] == 'C4'
    assert c4['discovery'] == c3['discovery']
    simulation = c4['production']
    assert simulation['input_revision'] == c3['revision']
    assert [row['flux'] for row in simulation['scenarios']] == [6, 3, 0, 10]
    assert [row['low_supply_flux'] for row in simulation['scenarios']] == [4, 3, 0, 4]
    handoff = simulation['downstream_handoff']
    assert handoff['compound_smiles'] == c4['production']['target']['smiles']
    assert handoff['availability_status'] == 'unverified'
    assert handoff['molecular_prediction_input'] == 'compound_structure'
    assert [(p['assumed_supply'], p['baseline_flux'], p['increased_capacity_flux'], p['gain'])
            for p in handoff['paired_supply_scenarios']] == [(4, 4, 4, 0), (10, 6, 10, 4), (12, 6, 12, 6)]
    assert 'Downstream handoff' in client.get(url + '/report').text
    assert simulation['recommendations_held']
    assert 'EGS1 knockout' in client.get(url + '/report').text
    assert client.post(url + '/production', json={'revision': c3['revision']}).status_code == 409
    for compound in ('rosmarinic-acid', 'ursolic-acid', 'apigenin', 'linalool'):
        result = client.post(url + '/production', json={'revision': c4['revision'], 'compound': compound})
        assert result.status_code == 200, result.text
        c4 = result.json()
        run = c4['production_runs'][compound]
        assert run['target']['smiles'] == config['models'][compound]['target']['smiles']
        assert run['gene'] is None
        assert run['scenarios'][2]['name'] == 'Reaction blocked'
        assert run['scenarios'][2]['flux'] == 0
        assert run['recommendations_held']
    assert c4['production_runs']['eugenol'] == simulation
    assert len(c4['production_runs']) == 5
    assert len(c4['production_runs']['rosmarinic-acid']['precursors']) == 2
    report = client.get(url + '/report').text
    assert 'EGS1 knockout' in report and 'Linalool synthase' in report
    outputs = {tuple(row['flux'] for row in run['scenarios']) for run in c4['production_runs'].values()}
    assert len(outputs) == 5
    inputs = {'name': 'Limited supply', 'low_supply': 2, 'nominal_supply': 4, 'high_supply': 8, 'reaction_capacity': 9}
    rejected = client.post(url + '/production', json={'revision': c4['revision'],
                           'what_if': {**inputs, 'low_supply': 5}})
    assert rejected.status_code == 422
    scenario = client.post(url + '/production', json={'revision': c4['revision'], 'what_if': inputs})
    assert scenario.status_code == 200, scenario.text
    branched = scenario.json()
    assert branched['production_runs'] == c4['production_runs']
    branch, = branched['production_branches']
    assert branch['parent_revision'] == c4['revision']
    assert [row['delta'] for row in branch['nominal_comparison']] == [-2, 1, 0, -6]
    assert branch['result']['downstream_handoff']['availability_status'] == 'unverified'
    assert 'Limited supply' in client.get(url + '/report').text
    assert client.get(url).json()['production_branches'] == [branch]
    search_response = client.post(url + '/production', json={'revision': branched['revision'],
                                  'automatic': True, 'what_if': {**inputs, 'reaction_capacity': 2}})
    assert search_response.status_code == 200, search_response.text
    searched = search_response.json()
    search = searched['production_searches']['eugenol']
    assert len(search['candidates']) == 48
    assert len({(row['scenario'], row['supply']) for row in search['candidates']}) == 48
    assert search['best'] == {'scenario': 'EGS1 overexpression proxy', 'supply': 4, 'flux': 4, 'reaction_capacity': 4}
    assert search['best']['flux'] == max(row['flux'] for row in search['candidates'])
    assert search['best_worst_case']['scenario'] == 'Baseline'
    assert search['best_worst_case']['worst'] == 2
    assert search['bottleneck'] == 'both'
    assert search['formulation_handoff']['input_provenance']['supply'] == 'illustrative_assumption'
    assert searched['production_runs'] == branched['production_runs']
    assert 'Automatic production searches' in client.get(url + '/report').text
    multiple = client.post(url + '/production', json={'revision': searched['revision'], 'compound': 'rosmarinic-acid',
                           'automatic': True, 'what_if': inputs})
    assert multiple.status_code == 200, multiple.text
    updated = multiple.json()
    grid = updated['production_searches']['rosmarinic-acid']['precursor_grid']
    assert len(grid['rows']) == 36
    from_first = next(row for row in grid['rows'] if row['scenario'] == 'Baseline' and row['supplies'] == [2, 8])
    from_second = next(row for row in grid['rows'] if row['scenario'] == 'Baseline' and row['supplies'] == [8, 2])
    assert from_first['flux'] == from_second['flux'] == 2
    assert from_first['limiting_precursors'] == [grid['names'][0]]
    assert from_second['limiting_precursors'] == [grid['names'][1]]
    changed = confirm(updated, part='root')
    assert changed['stage'] == 'C1'
    assert changed['production'] is None
    assert changed['production_runs'] == {}
    assert changed['production_branches'] == []
    assert changed['production_searches'] == {}
    prior = client.get(url + '/export.json').json()['history'][-2]
    assert prior['production_runs']['eugenol'] == simulation
    assert prior['production_branches'] == [branch]
    assert prior['production_searches']['eugenol'] == search

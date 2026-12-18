"""Regression checks for finite, complete and comparable Pareto objectives."""

from biogen import candidates


def test_exact_pareto_keeps_tradeoffs_ties_and_excludes_missing():
    def row(name, activity, toxicity):
        return {'compound': {'name':name, 'smiles':name},
                'objectives': {'activity':activity, 'toxicity':toxicity},
                'missing': ['toxicity'] if toxicity is None else []}
    rows = candidates.pareto([row('a', .8, .2), row('b', .6, .4), row('c', .9, .5),
                              row('tie', .8, .2), row('missing', 1, None)],
                             {'activity':'maximize', 'toxicity':'minimize'})
    assert {item['compound']['name'] for item in rows if item['frontier']} == {'a','c','tie'}
    assert set(rows[1]['dominated_by']) == {'a','tie'}
    assert rows[-1]['frontier'] is False


def test_signature_ignores_selection_and_detects_changed_source():
    case = {'revision':1, 'profile':{'plant_part':'leaves'}, 'admet_runs':{'x':{'value':.2}}}
    initial = candidates.signature(case)
    assert candidates.signature({**case,'revision':2,'candidate_selection':{'chosen':'x'}}) == initial
    assert candidates.signature({**case,'admet_runs':{'x':{'value':.3}}}) != initial


def test_review_coverage_requires_measured_citation_and_preserves_conflicts():
    result = candidates.reviewed_coverage({'endpoint_evidence': {
        'hERG': {'review': {'outcome':'measured','citation_url':'https://example.org/assay'}},
        'DILI': {'review': {'outcome':'measured','citation_url':''}},
        'AMES': {'review': {'outcome':'conflicting','citation_url':'https://example.org/study'}}}})
    assert result['reviewed'] == ['hERG']
    assert result['conflicting'] == ['AMES']
    assert result['total'] == 3


def test_legacy_production_search_retains_values_without_optional_fields():
    old = dict(compound_smiles='CO', unit='arbitrary flux units', model_id='legacy',
               assumptions={}, input_revision=3, candidates=[{}], best={'flux':4})
    result = candidates.production_context({'production_searches': {'legacy':old}}, 'CO')
    assert result['status'] == 'modeled'
    assert result['best']['flux'] == 4
    assert result['sources'] == []
    assert result['measure_next']

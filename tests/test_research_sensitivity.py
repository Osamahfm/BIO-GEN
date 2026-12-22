from copy import deepcopy
import pytest
from biogen import disease_context, blend_search, studies, store
from test_blend_search import fixture
from test_studies import trial


def test_weighted_paths_and_sensitivity():
    case = fixture([.8,.4])
    d = case['combination']['diseases'][0]
    d['scores']['B'] = .2
    d['targets']['B'] = 'gene'
    for run in case['admet_runs'].values():
        run['shortlisted_targets'][0]['score'] = .75
    case['admet_runs']['0']['shortlisted_targets'].append(dict(name='extra',id='B',score=.25))
    before=deepcopy(case)
    r = disease_context.preview(case)[0]
    assert r['score'] == pytest.approx((.65*.4)**.5)
    assert r['low'] < r['score'] < r['peak']
    result = blend_search.optimize(case,'example',[50,50])
    assert result['balanced']['harmonic'] <= result['balanced']['score']
    assert result['verification']['count']==99
    assert case==before


def test_matched_reference_is_scoped_and_independent():
    body=studies.Trial(revision=1,**trial)
    assert studies.reference_scenarios({'disease_id':'other'},body) is None
    ref=studies.reference_scenarios({'disease_id':studies.FIBROMYALGIA},body)
    assert [s['rate'] for s in ref['scenarios']]==[29.4,30.8,32.3]
    assert all(s['low']<0<s['high'] for s in ref['scenarios'])
    assert body.response==100


def test_summary_reads_latest_case_once():
    case=store.create({'title':'A'})
    store.update(case['id'],0,dict(profile={'title':'B'}),'Rename')
    rows=store.case_summaries()
    assert len(rows)==store.case_count()
    assert rows[0]['profile']['title']=='B'
    assert [r['revision'] for r in rows if r['id']==case['id']]==[1]

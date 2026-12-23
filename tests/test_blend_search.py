from copy import deepcopy

import numpy as np
import pytest

from biogen import blend_search, store
from test_studies import post, setup_case


def fixture(scores):
    keys = [str(i) for i in range(len(scores))]
    runs = {k:dict(compound=dict(name=k),shortlisted_targets=[dict(id=k,name=k)]) for k in keys}
    d = dict(id='example', name='Test', linked=keys, scores=dict(zip(keys,scores)),
             sites=[], activity=[], targets={k:k for k in keys})
    return dict(revision=3, combination=dict(keys=keys, diseases=[d], stats={}), admet_runs=runs)


def test_exact_verification_and_reproducibility():
    c = fixture([.47,.26])
    before = deepcopy(c)
    x = blend_search.optimize(c,'example',[50,50])
    assert x == blend_search.optimize(c,'example',[50,50])
    assert x['verification']['count']==99 and x['verification']['matched']
    assert len(x['front'])==50
    assert x['front'][0]['weights']==[50,50]
    assert x['front'][-1]['weights']==[99,1]
    assert x['balanced']['weights']==[75,25]
    assert c == before


def test_multiple_ingredients_and_constraints():
    result = blend_search.optimize(fixture([.8,.3,.1]),'example',[20,30,50])
    assert not result['verification']
    assert result['front'][0]['largest']==34
    assert result['front'][-1]['weights']==[98,1,1]
    for row in result['front']:
        assert sum(row['weights'])==100 and min(row['weights'])>=1
    assert np.all(np.diff([r['score'] for r in result['front']])>0)


def test_missing_or_uninformative():
    for scores in [[.2,None],[0,.4],[.5,.5]]:
        with pytest.raises(ValueError):
            blend_search.optimize(fixture(scores),'example',[50,50])


def test_read_only_api():
    c=setup_case()
    data=dict(weights=[50,50],disease_id='example')
    post(c,'blend-search',data,422)
    post(dict(c,revision=0),'blend-search',data,409)
    example=fixture([.47,.26])
    c=store.update(c['id'],c['revision'],dict(combination=example['combination'],admet_runs=example['admet_runs'],batch=None,stage='C6'),'test')
    assert post(c,'blend-search',data)['balanced']['weights']==[75,25]
    assert store.get(c['id'])==c


def test_association_search_agrees_with_single_and_handles_partial():
    c=setup_case()
    example=fixture([.47,.26])
    disease=example['combination']['diseases'][0]
    example['combination']['diseases'].extend([
        dict(disease,id='reverse',scores={'0':.26,'1':.47}),
        dict(disease,id='partial',linked=['0']),
        dict(disease,id='flat',scores={'0':.45,'1':.45})])
    c=store.update(c['id'],c['revision'],dict(combination=example['combination'],admet_runs=example['admet_runs'],batch=None,stage='C6'),'test')
    data=dict(disease_ids=['example','reverse','partial','flat'],weights=[50,50])
    result=post(c,'association-search',data)
    assert result['example']['weights']==[75,25]
    assert result['reverse']['weights']==[25,75]
    assert result['example']['optimized']==blend_search.optimize(c,'example',[50,50])['balanced']['score']
    assert result['example']['verification']['count']==99
    assert 'reason' in result['partial'] and result['flat']['tied']
    assert result['flat']['optimized']==result['flat']['current'] and result['flat']['weights'] is None
    newer=post(c,'association-search',dict(data,weights=[90,10]))
    assert newer['example']['difference']<0
    assert newer['example']['optimized']==result['example']['optimized']
    post(c,'association-search',dict(data,weights=[70,20]),422)
    post(dict(c,revision=0),'association-search',data,409)
    assert store.get(c['id'])==c

"""Synthetic scenario fixtures verify math and transitions, not biological accuracy."""
import math
import pytest
from fastapi.testclient import TestClient
from biogen.app import app
from biogen import store
from biogen.development import exposure_fraction

client = TestClient(app)

BATCH = dict(input_mass_g=100, recovery_low=.5, recovery_nominal=.75, recovery_high=.9,
             active_fraction=.5, release_half_time_h=2, basis='assumed', notes='Synthetic test only')
VIRTUAL = dict(transfer_fraction_low=.2, transfer_fraction_nominal=.5, transfer_fraction_high=.8,
               elimination_half_time_h=2, duration_h=12, basis='assumed', notes='Synthetic test only')


def test_c7_c8_workflow_and_invalidation():
    case = store.create({'title':'Synthetic scenario test'})
    cid = case['id']
    url = f'/api/cases/{cid}'
    assert client.post(url+'/formulation', json={'revision':0,'inputs':BATCH}).status_code == 422
    assert client.post(url+'/nonclinical', json={'revision':0,'inputs':VIRTUAL}).status_code == 422
    compound = dict(name='Fixture', smiles='CCO')
    handoff = dict(compound=compound, model='Fixture', model_version='test', input_revision=0,
                   estimates=[], flags=[{'title':'Fixture flag','reason':'Unresolved'}], uncertainty=['Synthetic fixture'])
    case = store.update(cid,0,{'stage':'C6','formulation_input':handoff,'admet_runs':{'CCO':{'compound':compound}}},'Fixture C6')
    revision = case['revision']
    assert client.post(url+'/formulation',json={'revision':revision,'inputs':dict(BATCH,recovery_low=.95)}).status_code == 422
    response = client.post(url+'/formulation',json={'revision':revision,'inputs':BATCH})
    assert response.status_code == 200, response.text
    c7 = response.json()
    assert c7['stage']=='C7'
    result = c7['formulation']
    nominal = result['batches'][1]
    assert nominal['recovered_active_g']==75
    assert nominal['active_lost_g']==25
    assert nominal['formulated_product_g']==150
    assert nominal['other_material_g']==75
    assert result['release_curve'][20]['released_fraction']==pytest.approx(.5)
    assert result['progression_held']
    stale = client.post(url+'/nonclinical',json={'revision':revision,'inputs':VIRTUAL})
    assert stale.status_code==409
    response = client.post(url+'/nonclinical',json={'revision':c7['revision'],'inputs':VIRTUAL})
    assert response.status_code==200,response.text
    c8=response.json()
    assert c8['stage']=='C8'
    assert c8['formulation']==result
    assert c8['nonclinical']['metrics'][1]['peak_fraction']==pytest.approx(.5/math.e)
    assert c8['nonclinical']['metrics'][1]['peak_time_h']==pytest.approx(2/math.log(2))
    assert c8['nonclinical']['progression_held']
    assert c8['nonclinical']['flags']==handoff['flags']
    assert all(0<=row['low']<=row['nominal']<=row['high']<=.8 for row in c8['nonclinical']['curve'])
    rerun=client.post(url+'/formulation',json={'revision':c8['revision'],'inputs':BATCH}).json()
    assert rerun['stage']=='C7' and rerun['nonclinical'] is None
    changed=store.update(cid,rerun['revision'],{'formulation_input':None},'C6 source changed')
    assert changed['stage']=='C6' and changed['formulation'] is None and changed['nonclinical'] is None
    assert store.get(cid,c8['revision'])==c8


@pytest.mark.parametrize('ka,ke',[(.1,.1),(.1,2),(2,.1),(.1,.10000000001)])
def test_exposure_bounds(ka,ke):
    assert exposure_fraction(0,.5,ka,ke)==pytest.approx(0)
    assert all(0<=exposure_fraction(t,.5,ka,ke)<=.5 for t in range(100))
    assert exposure_fraction(10000,.5,ka,ke)==pytest.approx(0)

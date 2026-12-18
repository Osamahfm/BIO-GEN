"""Removed parts cannot be selected or processed; old cases stay exportable."""
import pytest
from biogen import part_profiles,part_species,production,store
from test_workflow import client,make_case,upload,confirm

REMOVED=['latex','resin','rhizome','whole plant','stem','stems','rhizomes','resins','plant latex','entire plant']
ACTIVE={'leaves','root','bark','seed','flower','fruit'}

def test_active_parts_match_across_registries_and_species_models():
    status=client.get('/api/status').json()
    assert set(status['plant_parts'])==ACTIVE
    assert set(status['vision']['supported_parts'])==ACTIVE
    assert set(status['vision']['dataset_coverage'])==ACTIVE
    assert set(status['species_models'])==ACTIVE
    assert set(client.get('/api/species-models').json())==ACTIVE
    assert set(client.get('/api/vision/evaluation').json()['part-species'])==ACTIVE
    assert set(part_profiles.PART_CHECKS)==ACTIVE
    assert all(r['part'] in ACTIVE for r in part_profiles.catalog())
    assert all(set(p.get('species_training_parts',[]))<=ACTIVE for p in client.get('/api/plant-options').json())
    source=client.get('/static/app.js').text
    assert "const supportedPlantParts=['leaves','root','bark','seed','flower','fruit']" in source

@pytest.mark.parametrize('part',REMOVED)
def test_removed_parts_rejected_without_changing_case(part):
    case=upload(make_case());url=f'/api/cases/{case["id"]}'
    body={'revision':case['revision'],'scientific_name':'Withania somnifera','plant_part':part,'target_disease':'Software test','researcher':'Test researcher'}
    assert client.post(url+'/profile',json=body).status_code==422
    assert client.post(url+'/identify',json={'revision':case['revision'],'plant_part':part}).status_code==422
    assert client.get('/api/plant-part-references',params={'plant_part':part}).status_code==422
    assert not part_species.ready(part)
    assert client.get(url).json()['revision']==case['revision']

def test_historical_case_can_be_read_exported_and_updated_but_cannot_run():
    case=confirm(upload(make_case()))
    case=store.update(case['id'],case['revision'],{'profile':dict(case['profile'],plant_part='rhizome')},'Historical removed-part fixture')
    url=f'/api/cases/{case["id"]}'
    for route in ['vision','quality','discovery','production','molecular','admet-batch','candidate-comparison']:
        assert client.post(url+'/'+route,json={'revision':case['revision']}).status_code==422
    assert client.get(url+'/export.json').json()['case']['profile']['plant_part']=='rhizome'
    assert client.get(url+'/report').status_code==200
    assert production.catalog(case)=={}
    updated=confirm(case,part='root')
    assert updated['profile']['plant_part']=='root'
    assert updated['quality'] is None and updated['production'] is None

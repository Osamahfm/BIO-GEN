"""Universal batch planning without fabricated species-specific pathways or yields."""
import pytest
from biogen import production,store,chemistry
from test_workflow import client,make_case,confirm,upload

COMPOUND={'name':'Controlled structure fixture','smiles':'CCO','part_status':'part_unverified','source_url':'https://pubchem.ncbi.nlm.nih.gov/compound/702','references':[]}
INPUTS=dict(biomass_g=100,concentration_mg_g=2,recovery_low=.2,recovery_nominal=.5,recovery_high=.8,processing_capacity_mg=80,concentration_basis='assumed',reference_url='')

@pytest.mark.parametrize('species',['Withania somnifera','Azadirachta indica','Curcuma longa','Ocimum tenuiflorum'])
@pytest.mark.parametrize('part',['leaves','root','bark','seed','flower','fruit'])
def test_catalog_accepts_any_species_and_part_with_c3_structure(species,part):
    case={'profile':{'scientific_name':species,'plant_part':part,'species_confirmed':True},'discovery':{'compounds':[COMPOUND]}}
    models=production.catalog(case)
    model=next(m for m in models.values() if m['kind']=='material_balance')
    assert model['available'] and model['species']==species and model['plant_part']==part
    assert model['gene'] is None and model['target']['smiles']=='CCO'
    assert model['requires_planning_inputs']


def test_batch_plan_runs_through_api_records_sources_and_invalidates():
    case=confirm(upload(make_case()),name='Withania somnifera',part='root')
    # Controlled C3 structure fixture; no assertion of occurrence in this species or part.
    case=store.update(case['id'],case['revision'],{'discovery':dict(chemistry.analyse_compounds([COMPOUND]),recommendations_held=True,evidence_gaps=[],filters={'applied':False}),'stage':'C3'},'Controlled C3 structure fixture')
    url=f'/api/cases/{case["id"]}'
    options=client.get(url+'/production').json();model=options['models'][options['compound']]
    assert options['available'] and model['kind']=='material_balance'
    base={'revision':case['revision'],'compound':model['compound'],'automatic':True}
    assert client.post(url+'/production',json=base).status_code==422
    assert client.post(url+'/production',json={**base,'planning':{**INPUTS,'concentration_basis':'literature'}}).status_code==422
    assert client.post(url+'/production',json={**base,'planning':{**INPUTS,'recovery_low':.9}}).status_code==422
    response=client.post(url+'/production',json={**base,'planning':INPUTS})
    assert response.status_code==200,response.text
    case=response.json();search=case['production_searches'][model['compound']]
    assert case['stage']=='C4'
    assert search['kind']=='material_balance' and search['unit']=='mg per batch (scenario estimate)'
    assert search['best']['flux']==160
    assert search['best']['scenario']=='Increased processing capacity'
    assert all(0<=r['flux']<=200 for r in search['candidates'])
    assert search['planning_inputs']['theoretical_compound_mass_mg']==200
    assert search['input_provenance']['supply']=='declared_batch_inputs'
    assert search['formulation_handoff']['availability_status']=='unverified'
    assert search['compound_smiles']=='CCO'
    report=client.get(url+'/report').text
    assert 'Declared batch planning inputs' in report and 'mg per batch' in report
    assert client.get(url+'/export.json').json()['history'][-1]['production_searches'][model['compound']]==search
    changed=confirm(case,name='Azadirachta indica',part='bark')
    assert changed['production_searches']=={} and changed['stage']=='C1'


def test_declared_inputs_change_output_and_large_batches_are_not_capped_at_1000():
    case={'revision':0,'profile':{'scientific_name':'Curcuma longa','plant_part':'root'},'discovery':{'compounds':[COMPOUND]}}
    model=next(iter(production.catalog(case).values()))
    config=production.planning_configuration(case,model,{**INPUTS,'processing_capacity_mg':None})
    search=production.automatic_search(case,config,config['assumptions'])
    config2=production.planning_configuration(case,model,{**INPUTS,'biomass_g':10000,'processing_capacity_mg':None})
    search2=production.automatic_search(case,config2,config2['assumptions'])
    assert search2['best']['flux']==search['best']['flux']*100
    assert search2['best']['flux']>1000
    assert config2['planning_inputs']['capacity_derived']
    assert search2['planning_inputs']['concentration_basis']=='assumed'

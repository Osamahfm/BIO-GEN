"""Photo-first identification, strict species/part coverage and unknown-input handling."""
import io,json
from PIL import Image
import pytest
from biogen import photo_identity,image_guard,condition_screening
from biogen.settings import ROOT
from test_workflow import client,make_case

def photo_case(path):
    case=make_case()
    with open(path,'rb') as image:
        r=client.post(f'/api/cases/{case["id"]}/image',data={'revision':case['revision']},files={'file':('specimen.jpg',image,'image/jpeg')})
    assert r.status_code==200,r.text
    case=r.json();r=client.post(f'/api/cases/{case["id"]}/identify',json={'revision':case['revision'],'photo_first':True})
    assert r.status_code==200,r.text
    return r.json()

def test_photo_first_model_has_over_100_exact_species_and_grouped_holdout():
    info=photo_identity.metadata();status=photo_identity.status()
    assert status['ready'] and status['species_count']>=100
    assert status['trained_label_count']==len(set(info['labels'])) and status['species_count']==len(photo_identity.coverage())
    assert info['test_accuracy']>=.8 and info['group_overlap']==0
    assert all(set(parts)<={'leaves','root','bark','seed','flower','fruit'} for parts in photo_identity.coverage().values())
    rows=json.loads((photo_identity.DIRECTORY/'splits.json').read_text())
    groups={s:{r['group'] for r in rows if r['split']==s} for s in ['train','validation','test']}
    assert not groups['train']&groups['test'] and not groups['validation']&groups['test'] and not groups['train']&groups['validation']

def test_photo_is_identified_without_a_plant_part_then_only_supported_pair_can_save():
    rows=json.loads((photo_identity.DIRECTORY/'splits.json').read_text());row=next(r for r in rows if r['split']=='test' and r['species']=='Murraya koenigii')
    case=photo_case(row['path']);result=case['prediction'];url=f'/api/cases/{case["id"]}'
    assert result['photo_first'] and result['plant_part'] is None
    assert not case['profile'].get('confirmed')
    assert result['predictions'][0]['scientific_name']=='Murraya koenigii'
    assert photo_identity.supported_parts('Murraya koenigii')==['leaves']
    body=dict(revision=case['revision'],scientific_name='Murraya koenigii',plant_part='root',target_disease='Software test',researcher='Test researcher')
    assert client.post(url+'/profile',json=body).status_code==422
    saved=client.post(url+'/profile',json={**body,'plant_part':'leaves'}).json()
    assert saved['profile']['confirmed'] and saved['prediction']['photo_first']
    q=client.post(url+'/quality',json={'revision':saved['revision']})
    assert q.status_code==200,q.text
    assert q.json()['quality']['condition_screening']['status']=='unknown'
    assert q.json()['prediction']==saved['prediction']

@pytest.mark.parametrize('colour',['white','black','green'])
def test_blank_or_flat_photo_cannot_receive_species_or_healthy_confirmation(tmp_path,colour):
    path=tmp_path/'photo.png';Image.new('RGB',(400,400),colour).save(path)
    case=photo_case(path)
    assert case['prediction']['primary_suggestion'] is None
    assert case['prediction']['predictions']==[]
    health=condition_screening.screen(path,'Azadirachta indica','leaves')
    assert health['status']=='unknown' and health['fully_healthy_confirmed'] is False

def test_unsupported_condition_species_and_parts_never_return_healthy():
    photo=ROOT/'static/demo-tulsi.jpg'
    for species,part in [('Pinus rigida','bark'),('Daucus carota','root'),('Murraya koenigii','leaves')]:
        result=condition_screening.screen(photo,species,part)
        assert result['status']=='unknown' and result['fully_healthy_confirmed'] is False

"""Exercise every part through the real local detector and researcher region workflow."""
import pytest
from PIL import Image
from biogen import part_profiles, vision, part_species
from biogen.settings import DATA
from test_workflow import client, confirm, make_case, upload

PARTS = list(part_profiles.PART_TERMS)
OUTLINE = [[.2,.1],[.8,.1],[.8,.9],[.2,.9]]

@pytest.mark.parametrize('part', PARTS)
def test_every_part_has_saved_measurements_and_condition_review(part):
    case = confirm(upload(make_case(), colour='#886640'), part=part)
    url = f'/api/cases/{case["id"]}'
    checks = part_profiles.PART_CHECKS[part]
    observations = {key:'clear' for key in checks}
    observations[checks[0]] = 'concern'
    response = client.post(url+'/quality',json={'revision':case['revision'],'outline':OUTLINE,'observations':observations})
    assert response.status_code == 200, response.text
    case = response.json()
    q=case['quality']
    assert case['stage']=='C2' and q['plant_part']==part
    assert q['overlay'] and (DATA/'images'/q['overlay']).is_file()
    assert q['metrics']['foreground_percent'] > 40
    assert q['observations']==observations
    assert any(f['code']=='researcher_concern' for f in q['flags'])
    assert q['outline']==OUTLINE
    if part!='leaves':
        assert 'yellow_brown_percent' not in q['metrics']
        assert q['metrics']['region_dark_percent']==0
    report=client.get(url+'/report').text
    assert checks[0] in report
    invalid=client.post(url+'/quality',json={'revision':case['revision'],'observations':{'invented':'clear'}})
    assert invalid.status_code==422
    saved=client.post(url+'/quality',json={'revision':case['revision'],'outline':OUTLINE}).json()
    assert saved['quality']['observations']==observations
    exported=client.get(url+'/export.json').json()
    assert exported['history'][-1]['quality']['observations']==observations

@pytest.mark.parametrize('part', PARTS[1:])
def test_real_open_vocabulary_inference_is_part_scoped_and_safe(part):
    # Synthetic photo tests executable routes and saved masks, not botanical accuracy.
    case=confirm(upload(make_case(),colour='brown'),part=part)
    url=f'/api/cases/{case["id"]}'
    response=client.post(url+'/vision',json={'revision':case['revision'],'threshold':.25})
    assert response.status_code==200,response.text
    case=response.json()
    assert case['vision']['plant_part']==part
    assert case['vision']['requires_confirmation'] is True
    assert (DATA/'images'/case['vision']['overlay']).is_file()
    result=client.post(url+'/quality',json={'revision':case['revision']})
    assert result.status_code==200,result.text
    assert result.json()['quality']['review_checks']
    guidance=client.post(url+'/identify',json={'revision':result.json()['revision'],'plant_part':part}).json()
    if part_species.ready(part):
        assert guidance['prediction']['part_model']['part']==part
        assert guidance['identity_guidance']['mode']=='part_species_model'
    else:
        assert guidance.get('prediction') is None
        assert guidance['identity_guidance']['mode']=='reference_review'
    changed=confirm(guidance,part='leaves')
    assert changed['vision'] is None and changed['quality'] is None


def test_aliases_and_reference_search_cover_new_parts():
    for alias,part in [('roots','root'),('leaves','leaves'),('seeds','seed'),('flowers','flower'),('fruits','fruit')]:
        assert part_profiles.normalize_part(alias)==part
        refs=part_profiles.references('Ocimum tenuiflorum',part)
        assert refs['review_checks'] and 'search' in refs


def test_nonleaf_mask_metrics_use_only_the_region(tmp_path):
    from biogen.quality import analyse
    photo=tmp_path/'photo.png';mask=tmp_path/'mask.png';out=tmp_path/'overlay.png'
    Image.new('RGB',(400,400),'white').save(photo)
    m=Image.new('L',(400,400),0)
    from PIL import ImageDraw
    ImageDraw.Draw(m).rectangle((100,100,299,299),fill=255)
    m.save(mask)
    result=analyse(photo,out,'seed',mask_path=mask,mask_metadata={'id':1,'count':1,'touches_frame':False})
    assert result['region_measured']
    assert result['metrics']['foreground_percent']==25
    assert result['metrics']['region_bright_percent']==100
    assert any(flag['code']=='region_glare' for flag in result['flags'])

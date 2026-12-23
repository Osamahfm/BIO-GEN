"""Segmentation geometry and confirmation safety; not botanical accuracy claims."""
import numpy as np
import pytest
from PIL import Image, ImageDraw
from biogen import specimen_foreground, vision
from biogen.part_profiles import PART_TERMS
from biogen.settings import DATA
from test_workflow import client, confirm, make_case
import io


def specimen():
    im = Image.new('RGB', (400, 300), 'white')
    d = ImageDraw.Draw(im)
    d.ellipse((60,40,180,250), fill='#76522f')
    d.ellipse((230,70,330,220), fill='#358448')
    return im


def test_plain_background_preserves_disconnected_material_and_gaps():
    im = specimen()
    rows, _ = specimen_foreground.propose(im)
    assert len(rows) == 1
    mask = rows[0][1] > 0
    truth = np.any(np.asarray(im) != 255, axis=2)
    assert (mask & truth).sum() / (mask | truth).sum() > .98
    assert not mask[150,200] and mask[150,100] and mask[150,280]


def test_uniform_and_busy_photos_abstain():
    assert not specimen_foreground.propose(Image.new('RGB',(400,300),'brown'))[0]
    noise = np.random.default_rng(4).integers(0,256,(300,400,3),dtype='uint8')
    assert not specimen_foreground.propose(Image.fromarray(noise))[0]


def test_guided_mask_excludes_objects_outside_rectangle():
    rows,_=specimen_foreground.guided(specimen(),[.1,.08,.5,.92])
    assert len(rows)==1
    assert rows[0][1][150,100] and not rows[0][1][150,280]
    with pytest.raises(ValueError):
        specimen_foreground.guided(specimen(),[.8,.1,.2,.9])


@pytest.mark.parametrize('part',list(PART_TERMS))
def test_every_part_gets_unverified_background_proposal_and_requires_confirmation(part,tmp_path):
    photo=tmp_path/'specimen.png';specimen().save(photo)
    result=vision.detect(photo,tmp_path,plant_part=part,method='background')
    assert result['requires_confirmation'] and len(result['leaves'])==1
    assert result['leaves'][0]['score_kind']=='not_applicable'
    result['selected_id']=1
    case={'profile':{'plant_part':part,'image':photo.name},'vision':result}
    assert vision.selected(case) is None
    result['confirmed_id']=1
    assert vision.selected(case)['id']==1


def test_leaf_background_api_requires_confirmation_before_metrics_and_clears_downstream():
    case=make_case(); buffer=io.BytesIO();specimen().save(buffer,format='PNG')
    url=f'/api/cases/{case["id"]}'
    case=client.post(url+'/image',data={'revision':case['revision']},files={'file':('specimen.png',buffer.getvalue(),'image/png')}).json()
    case=confirm(case)
    result=client.post(url+'/vision',json={'revision':case['revision'],'method':'guided'})
    assert result.status_code==422
    case=client.post(url+'/vision',json={'revision':case['revision'],'method':'background'}).json()
    case=client.post(url+'/quality',json={'revision':case['revision']}).json()
    assert case['quality']['metrics']['yellow_brown_percent'] is None
    assert case['vision']['selected_id'] is None
    case=client.post(url+'/vision-selection',json={'revision':case['revision'],'leaf_id':1,'confirm_region':True}).json()
    assert case['quality'] is None
    case=client.post(url+'/quality',json={'revision':case['revision']}).json()
    assert case['quality']['leaf_region']['id']==1
    assert case['quality']['metrics']['foreground_percent'] > 0

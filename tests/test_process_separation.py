"""Identity is owned by Process 1; region/condition checks are owned by Process 2."""
import io
from PIL import Image, ImageDraw
from biogen import profiling, identity as identity_pipeline
from biogen.settings import DATA
from test_workflow import client, confirm, make_case


def photo_case():
    case=make_case();image=Image.new('RGB',(400,300),'white')
    ImageDraw.Draw(image).ellipse((80,40,300,250),fill='green')
    buffer=io.BytesIO();image.save(buffer,format='PNG')
    response=client.post(f'/api/cases/{case["id"]}/image',data={'revision':case['revision']},files={'file':('leaf.png',buffer.getvalue(),'image/png')})
    assert response.status_code==200
    return response.json()


def test_process2_requires_saved_identity_and_uses_only_its_saved_part():
    case=photo_case();url=f'/api/cases/{case["id"]}'
    assert client.post(url+'/vision',json={'revision':case['revision'],'method':'background'}).status_code==422
    assert client.post(url+'/vision-selection',json={'revision':case['revision'],'leaf_id':1}).status_code==422
    case=confirm(case)
    assert client.post(url+'/vision',json={'revision':case['revision'],'plant_part':'root','method':'background'}).status_code==422
    assert client.post(url+'/vision',json={'revision':case['revision'],'method':'background'}).status_code==200


def test_identity_ignores_quality_masks_and_region_changes_preserve_identity(monkeypatch):
    case=confirm(photo_case());url=f'/api/cases/{case["id"]}'
    paths=[]
    def identify(path):
        paths.append(path)
        return {'predictions':[{'label':'Tulsi','scientific_name':'Ocimum tenuiflorum','score':.6}]}
    monkeypatch.setattr(profiling,'identify',identify)
    monkeypatch.setattr(identity_pipeline,'leaf_views',lambda path:([],{'status':'test_fixture'}))
    monkeypatch.setattr(profiling,'has_green_tissue',lambda path:True)
    case=client.post(url+'/identify',json={'revision':case['revision']}).json()
    identity=case['prediction'];profile=case['profile']
    case=client.post(url+'/vision',json={'revision':case['revision'],'method':'background'}).json()
    case=client.post(url+'/vision-selection',json={'revision':case['revision'],'leaf_id':1,'confirm_region':True}).json()
    assert case['prediction']==identity and case['profile']==profile
    case=client.post(url+'/quality',json={'revision':case['revision']}).json()
    assert case['quality']['leaf_region']['id']==1
    case=client.post(url+'/identify',json={'revision':case['revision'],'whole_image':False}).json()
    assert paths==[DATA/'images'/profile['image']]*2
    assert case['prediction']['selected_leaf_id'] is None
    assert 'region_predictions' not in case['prediction']
    case=client.post(url+'/vision-selection',json={'revision':case['revision'],'leaf_id':None}).json()
    assert case['prediction']==identity and case['profile']==profile
    assert case['quality'] is None

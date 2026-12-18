"""Verify grounded retrieval, identity abstention and separation from quality."""
from pathlib import Path
from PIL import Image
from biogen import identity,identity_evidence,profiling
from test_yolo import real_case
from test_workflow import client


def scores(first='Tulasi',ambiguous=False):
    return [{'label':first,'scientific_name':'Ocimum tenuiflorum','score':.86,'requires_scientific_confirmation':ambiguous},
            {'label':'Neem','scientific_name':'Azadirachta indica','score':.08,'requires_scientific_confirmation':False}]


def test_retrieval_matches_exact_species_and_selected_part_only():
    records=identity_evidence.retrieve('Ocimum tenuiflorum','leaves')
    assert any(r['kind']=='taxonomy' and r['family']=='Lamiaceae' for r in records)
    assert all(r['species']=='Ocimum tenuiflorum' and r['part'] in {None,'leaves'} for r in records)
    assert not any(r['kind']=='reference_image' for r in identity_evidence.retrieve('Ocimum tenuiflorum','root'))
    assert identity_evidence.retrieve('Unknown invented species','root')==[]
    assert identity_evidence.retrieve('Ocimum basilicum','leaves')==[]
    assert all(r.get('source_sha256') for r in records if r['kind']=='taxonomy')


def test_retrieval_never_inflates_or_reranks_visual_scores():
    predictions=scores();review=identity_evidence.review(predictions,'leaves')
    assert [c['visual_score'] for c in review['candidates']]==[.86,.08]
    assert review['candidates'][0]['scientific_name']=='Ocimum tenuiflorum'
    assert 'do not authenticate' in review['candidates'][0]['summary']
    assert identity_evidence.review(scores(ambiguous=True),'leaves')['candidates'][0]['evidence']==[]


def test_view_disagreement_missing_detector_and_ambiguous_names_abstain(monkeypatch,tmp_path):
    photo=tmp_path/'photo.png';Image.new('RGB',(100,100),'green').save(photo)
    monkeypatch.setattr(profiling,'identify',lambda path:{'predictions':scores()})
    monkeypatch.setattr(identity,'leaf_views',lambda path:([],{'status':'no_leaf_detection'}))
    result=identity.identify(photo)
    assert result['primary_suggestion'] is None and result['identity_status']=='review_required'
    disagree=[{'region_id':1,'predictions':[{'label':'Neem','score':.9}]}]
    monkeypatch.setattr(identity,'leaf_views',lambda path:(disagree,{'status':'detected'}))
    result=identity.identify(photo)
    assert result['primary_suggestion'] is None and not result['view_agreement']
    agree=[{'region_id':1,'predictions':scores()}]
    monkeypatch.setattr(identity,'leaf_views',lambda path:(agree,{'status':'detected'}))
    result=identity.identify(photo)
    assert result['identity_status']=='consistent_suggestion'
    assert result['verification_status']=='researcher_confirmation_required'
    monkeypatch.setattr(profiling,'identify',lambda path:{'predictions':scores(ambiguous=True)})
    assert identity.identify(photo)['primary_suggestion'] is None


def test_removed_part_never_claims_visual_species_recognition():
    case=real_case();url=f'/api/cases/{case["id"]}'
    response=client.post(url+'/identify',json={'revision':case['revision'],'plant_part':'latex','species_hint':'Withania somnifera'})
    assert response.status_code==422
    saved=client.get(url).json()
    assert saved['revision']==case['revision']
    assert saved['prediction']==case.get('prediction')


def test_yolo_identity_crops_are_transient_and_do_not_change_quality(tmp_path):
    from biogen.settings import ROOT
    photo=ROOT/'static/demo-tulsi.jpg'
    result=identity.identify(photo)
    assert result['localisation']['model'].startswith('GenYOLO')
    assert len(result['crop_views'])>0
    assert all('crop' not in view and 'mask' not in view for view in result['crop_views'])
    assert result['evidence_review']['candidates']
    assert result['selected_leaf_id'] is None
    assert len(result['input_image_sha256'])==64

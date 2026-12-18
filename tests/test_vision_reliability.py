"""Regress false-root acceptance and exercise the acquired supervised models."""
import json
import io
from pathlib import Path
import numpy as np
import pytest
from PIL import Image
from biogen import vision,quality,store,supervised_organs,organ_check,turmeric_quality
from biogen.settings import DATA,ROOT
from test_workflow import client,confirm,make_case,upload
from test_yolo import real_case


def test_nonleaf_proposals_are_not_measurement_masks_until_explicitly_confirmed():
    leaf_case=real_case()
    detected=vision.detect(DATA/'images'/leaf_case['profile']['image'],DATA/'images')
    assert detected['leaves']
    # Reproduce the old bug with an intentionally wrong organ label on a real leaf mask.
    case=confirm(leaf_case,part='root')
    proposal=dict(detected,plant_part='root',experimental=True,selected_id=None,confirmed_id=None,requires_confirmation=True)
    case=store.update(case['id'],case['revision'],{'vision':proposal},'False-root regression fixture')
    url=f'/api/cases/{case["id"]}'
    selected=client.post(url+'/vision-selection',json={'revision':case['revision'],'leaf_id':1}).json()
    assert vision.selected(selected) is None
    result=client.post(url+'/quality',json={'revision':selected['revision']})
    assert result.status_code==200,result.text
    case=result.json();q=case['quality']
    assert q['specimen_region'] is None
    assert 'foreground_percent' not in q['metrics']
    assert 'unverified' in q['vision_note'].lower()
    result=client.post(url+'/vision-selection',json={'revision':case['revision'],'leaf_id':1,'confirm_region':True})
    assert result.status_code==200,result.text
    confirmed=result.json()
    assert vision.selected(confirmed)['id']==1
    result=client.post(url+'/quality',json={'revision':confirmed['revision']})
    assert result.status_code==200,result.text
    assert result.json()['quality']['specimen_region']['confirmed'] is True
    assert client.post(url+'/vision-selection',json={'revision':result.json()['revision'],'leaf_id':None,'confirm_region':True}).status_code==422


def test_historical_unconfirmed_nonleaf_measurements_are_stale():
    old={'plant_part':'root','specimen_region':{'id':1},'metrics':{'foreground_percent':25}}
    assert not quality.current_for_part(old,'root')
    old['specimen_region']['confirmed']=True
    assert quality.current_for_part(old,'root')
    assert not quality.current_for_part(old,'seed')


def test_actual_supervised_model_on_labeled_source_mask():
    folder=ROOT/'data/training/plant-parts-v1/farmai-audit'
    manifest=json.loads((folder/'manifest.json').read_text())
    sample=manifest['samples'][0]
    im=Image.open(folder/sample['image']).convert('RGB')
    labels,probabilities=supervised_organs.segment(im)
    assert labels.shape==(512,512)
    assert probabilities.shape==(5,512,512)
    assert set(np.unique(labels))<=set(range(5))
    assert supervised_organs.regions(im,'fruit')
    report=json.loads((ROOT/'models/plant-organs/evaluation.json').read_text())
    assert report['images']==20
    assert report['scores']['supervised']['fruit']['iou']>report['scores']['prompt_baseline']['fruit']['iou']
    assert report['scores']['supervised']['flower']['positive_images']==0


def test_turmeric_model_is_scoped_and_uses_grouped_holdout():
    assert turmeric_quality.predict(ROOT/'static/demo-tulsi.jpg','Ocimum tenuiflorum','leaves') is None
    assert turmeric_quality.predict(ROOT/'static/demo-tulsi.jpg','Curcuma longa','root') is None
    info=json.loads((ROOT/'models/turmeric-quality/evaluation.json').read_text())
    assert info['total_images']==1063 and info['group_overlap']==0
    splits=json.loads((ROOT/'data/training/plant-parts-v1/turmeric-splits.json').read_text())
    groups={split:{r['group'] for r in splits if r['split']==split} for split in ['train','validation','test']}
    assert not groups['train']&groups['test'] and not groups['validation']&groups['test']
    import polars as pl
    row=next(r for r in splits if r['split']=='test' and 'Leaf' in r['label'])
    raw=pl.read_parquet(ROOT/'data/training/plant-parts-v1/turmeric-raw.parquet').row(row['index'],named=True)
    c=make_case()
    response=client.post(f'/api/cases/{c["id"]}/image',data={'revision':c['revision']},files={'file':('turmeric.jpg',raw['image']['bytes'],'image/jpeg')})
    c=confirm(response.json(),name='Curcuma longa',part='leaves')
    response=client.post(f'/api/cases/{c["id"]}/quality',json={'revision':c['revision'],'outline':[[.1,.1],[.9,.1],[.9,.9],[.1,.9]]})
    assert response.status_code==200,response.text
    pattern=response.json()['quality']['visual_pattern']
    assert pattern['dataset_images']==1063
    assert len(pattern['predictions'])==3
    assert 'whole-photo' in pattern['scope']


def test_organ_head_has_source_disjoint_groups_and_abstains_with_insufficient_evidence():
    report=json.loads((ROOT/'models/organ-check/evaluation.json').read_text())
    assert report['group_overlap']==0
    rows=json.loads((ROOT/'data/training/plant-parts-v1/organ-crop-splits.json').read_text())
    splits={split:{r['group'] for r in rows if r['split']==split} for split in ['train','validation','test']}
    assert not splits['train']&splits['test'] and not splits['validation']&splits['test']
    result=organ_check.check_images([Image.new('RGB',(224,224),'white')],'root')[0]
    assert result['status'] in {'uncertain','mismatch','match'}
    if result['status']!='uncertain':
        evidence=report['report'][result['suggested_part']]
        assert evidence['support']>=10 and evidence['f1-score']>=.75


def test_data_gaps_and_evaluations_are_reported_without_claimed_models():
    response=client.get('/api/status')
    coverage=response.json()['vision']['dataset_coverage']
    assert coverage['root']['datasets'][0]['available_locally']
    assert set(coverage)=={'leaves','root','bark','seed','flower','fruit'}
    report=client.get('/api/vision/evaluation').json()
    assert 'plant-organs' in report and 'turmeric-quality' in report

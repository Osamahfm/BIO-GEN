"""Part-specific species training, holdout provenance, and routing regressions."""
import json
import pytest
from pathlib import Path
from biogen import part_species,profiling
from biogen.settings import ROOT,DATA
from test_workflow import client,make_case,upload,confirm


def test_trained_models_are_species_heads_with_disjoint_training_groups():
    installed=part_species.status()
    assert installed['bark']['ready']
    assert 'latex' not in installed
    for part,status in installed.items():
        if not status['ready']:continue
        info=part_species.metadata(part)
        rows=json.loads((part_species.location(part)/'splits.json').read_text(encoding='utf-8'))
        assert info['task']=='plant_species_identification' and info['group_overlap']==0
        assert len(info['labels'])>=2 and info['sources']
        groups={s:{r['group'] for r in rows if r['split']==s} for s in ['train','validation','test']}
        assert not groups['train']&groups['test'] and not groups['validation']&groups['test'] and not groups['train']&groups['validation']
        assert sum(info['split_counts'].values())==len(rows)==info['total_images']
        assert set(info['labels'])=={r['species'] for r in rows}


def test_real_bark_species_prediction_uses_held_out_tree_image():
    rows=json.loads((part_species.location('bark')/'splits.json').read_text(encoding='utf-8'))
    row=next(r for r in rows if r['split']=='test')
    result=part_species.identify(Path(row['path']),'bark')
    assert result['predictions'][0]['scientific_name']==row['species']
    assert result['part_model']['part']=='bark'
    assert len(result['part_model']['sha256']['head.npz'])==64
    assert result['verification_status']=='researcher_confirmation_required'
    result=part_species.identify(Path(row['path']),'bark','Withania somnifera')
    assert result['primary_suggestion'] is None and result['identity_status']=='review_required'
    assert any('outside' in note for note in result['review_reasons'])


def test_nonleaf_species_routing_preserves_quality_state_and_prediction_on_confirmation(monkeypatch):
    case=confirm(upload(make_case(),colour='brown'),part='bark');url=f'/api/cases/{case["id"]}'
    profile=case['profile'];quality=case['quality'];vision=case.get('vision')
    def forbidden(*args,**kwargs):raise AssertionError('Non-leaf input reached the leaf classifier')
    monkeypatch.setattr(profiling,'identify',forbidden)
    response=client.post(url+'/identify',json={'revision':case['revision'],'plant_part':'bark'})
    assert response.status_code==200,response.text
    saved=response.json()
    assert saved['prediction']['part_model']['part']=='bark'
    assert saved['profile']==profile and saved['quality']==quality and saved.get('vision')==vision
    prediction=saved['prediction']
    saved=confirm(saved,part='bark')
    assert saved['prediction']==prediction
    assert client.get('/api/species-models').json()['bark']['species_count']==2
    assert client.get('/api/vision/evaluation').json()['part-species']['bark']['task']=='plant_species_identification'


def test_part_model_unsupported_and_path_traversal_never_use_a_leaf_head():
    assert not part_species.ready('latex')
    with pytest.raises(ValueError):part_species.location('../bark')

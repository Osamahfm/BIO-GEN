"""YOLO workflow tests using the bundled checkpoint and attributed specimen photo."""

from biogen.settings import DATA, ROOT
from test_workflow import client, confirm, make_case, upload


def real_case():
    case = make_case()
    with (ROOT / 'static/demo-tulsi.jpg').open('rb') as image:
        result = client.post(f'/api/cases/{case["id"]}/image', data={'revision':case['revision']},
                             files={'file':('tulsi.jpg',image,'image/jpeg')})
    assert result.status_code == 200, result.text
    return confirm(result.json())


def test_real_yolo_regions_crops_quality_and_identity():
    case = real_case()
    url = f'/api/cases/{case["id"]}'
    request = {'revision':case['revision'],'plant_part':'leaves','threshold':.25}
    response = client.post(url + '/vision', json=request)
    assert response.status_code == 200, response.text
    case = response.json()
    detected = case['vision']
    assert len(detected['leaves']) >= 2
    assert detected['selected_id'] is None
    assert client.post(url + '/vision', json=request).status_code == 409
    assert client.post(url + '/vision-selection', json={'revision':case['revision'],'leaf_id':50}).status_code == 422
    for region in detected['leaves']:
        assert region['pixel_area'] > 64
        assert 0 < region['score'] <= 1
        assert (DATA / 'images' / region['mask']).is_file()
        assert (DATA / 'images' / region['crop']).is_file()
    response = client.post(url + '/vision-selection', json={'revision':case['revision'],'leaf_id':2})
    assert response.status_code == 200, response.text
    case = response.json()
    repeated = client.post(url + '/vision-selection', json={'revision':case['revision'],'leaf_id':2})
    assert repeated.json()['revision'] == case['revision']
    response = client.post(url + '/identify', json={'revision':case['revision'],'plant_part':'leaves'})
    assert response.status_code == 200, response.text
    case = response.json()
    assert case['prediction']['selected_leaf_id'] is None
    assert case['prediction']['image_scope'] == 'Whole photograph'
    assert 'region_predictions' not in case['prediction']
    identity_prediction = case['prediction']
    assert len(case['prediction']['predictions']) == 3
    response = client.post(url + '/quality', json={'revision':case['revision']})
    assert response.status_code == 200, response.text
    case = response.json()
    quality = case['quality']
    assert 'YOLO' in quality['engine']
    assert quality['leaf_region']['id'] == 2
    assert quality['leaf_region']['count'] == len(detected['leaves'])
    assert 0 < quality['metrics']['foreground_percent'] < 100
    assert quality['metrics']['yellow_brown_percent'] is not None
    assert quality['metrics']['green_percent'] is not None
    assert 'YOLO leaf regions' in client.get(url + '/report').text
    response = client.post(url + '/vision-selection', json={'revision':case['revision'],'leaf_id':1})
    assert response.status_code == 200, response.text
    case = response.json()
    assert case['quality'] is None and case['discovery'] is None
    assert case['prediction'] == identity_prediction
    changed = upload(case)
    assert changed['vision'] is None
    assert changed['quality'] is None


def test_auto_quality_selects_largest_and_part_change_clears_regions():
    case = real_case()
    url = f'/api/cases/{case["id"]}'
    response = client.post(url + '/quality', json={'revision':case['revision']})
    assert response.status_code == 200, response.text
    case = response.json()
    assert case['vision']['selected_id'] == 1
    assert case['quality']['leaf_region']['selection_method'] == 'largest_detected_leaf'
    changed = confirm(case, part='root')
    assert changed['vision'] is None
    response = client.post(url + '/quality', json={'revision':changed['revision']})
    assert response.status_code == 200
    assert response.json()['quality']['plant_part'] == 'root'
    assert 'yellow_brown_percent' not in response.json()['quality']['metrics']


def test_empty_detections_and_artifact_cleanup():
    case = confirm(upload(make_case(), colour='white'))
    url = f'/api/cases/{case["id"]}'
    response = client.post(url + '/vision', json={'revision':case['revision'],'threshold':.25})
    assert response.status_code == 200, response.text
    case = response.json()
    assert case['vision']['leaves'] == []
    assert client.post(url + '/vision-selection', json={'revision':case['revision'],'leaf_id':1}).status_code == 422
    source = case['profile']['image']
    preview = case['vision']['overlay']
    response = client.delete(url, params={'revision':case['revision']})
    assert response.status_code == 200
    assert not (DATA / 'images' / source).exists()
    assert not (DATA / 'images' / preview).exists()


def test_manual_outline_overrides_yolo_mask():
    case = real_case()
    url = f'/api/cases/{case["id"]}'
    case = client.post(url + '/quality', json={'revision':case['revision']}).json()
    outline = [[.2,.2],[.7,.2],[.7,.7],[.2,.7]]
    response = client.post(url + '/quality', json={'revision':case['revision'],'outline':outline})
    assert response.status_code == 200, response.text
    quality = response.json()['quality']
    assert quality['outline'] == outline
    assert quality['leaf_region'] is None
    assert 'Researcher-drawn' in quality['method']

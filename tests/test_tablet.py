"""Process 7 synthetic tablet workflow in the isolated test database."""
import pytest
from fastapi.testclient import TestClient

from biogen import store, tablet, studies
from biogen.app import app

client = TestClient(app)


@pytest.mark.parametrize('mode', ['release','tradeoff'])
def test_tablet_workflow(mode):
    case = store.create(dict(title='Tablet test', plant_part='leaves'))
    runs = {k: dict(compound=dict(name=k, smiles=k), shortlisted_targets=[], endpoints=[]) for k in ['C','CC']}
    case = store.update(case['id'], 0, dict(stage='C6', molecular_prediction={'stub':True}, admet_runs=runs), 'fixture')
    url = '/api/cases/'+case['id']+'/'
    case = client.post(url+'combination',json=dict(revision=case['revision'],keys=list(runs))).json()
    revision = case['revision']
    response = client.post(url+'tablet-experiment',json=dict(revision=revision,mode=mode))
    assert response.status_code == 200, response.text[:200]
    result = response.json()
    assert store.get(case['id'])['revision']==revision
    assert len(result['rows'])==16
    assert len({tuple(row['excipients'].values()) for row in result['rows']})==16
    for row in result['rows']:
        assert abs(sum(row['excipients'].values())-70)<1e-6
        assert all(lo<=row['excipients'][name]<=hi for name,(lo,hi) in zip(tablet.NAMES,tablet.BOUNDS))
    best=result['rows'][result['recommended']]
    if mode=='release':
        assert best['q45']==max(row['q45'] for row in result['rows'])
    else:
        assert best['pareto']
    payload=dict(revision=revision, weights=[60,40], loss=10, units=100, form='Tablet', tablet_mode=mode)
    assert client.post(url+'batch',json=dict(payload,tablet_index=1000)).status_code==422
    assert client.post(url+'batch',json=dict(payload,tablet_index=2,form='Powder')).status_code==422
    saved=client.post(url+'batch-through-report',json=dict(payload,tablet_index=2))
    assert saved.status_code==200,saved.text[:240]
    assert saved.json()['batch']['tablet']['selected']==2
    assert saved.json()['stage']=='C10'
    assert 'Synthetic tablet' in studies.formulation_report(saved.json()['batch'])

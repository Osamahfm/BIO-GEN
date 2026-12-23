"""Exercise the ten connected processes with local models and isolated storage."""
from test_workflow import client, confirm
from test_photo_first import photo_case
from biogen.settings import ROOT
from biogen import store


def test_tulsi_to_report_and_upstream_revision():
    photo = photo_case(ROOT / 'static' / 'demo-tulsi.jpg')
    assert photo['prediction']['photo_first']
    case = confirm(photo)
    url = '/api/cases/' + case['id']

    def advance(action, stage, **fields):
        nonlocal case
        response = client.post(url + '/' + action, json=dict(revision=case['revision'], **fields))
        assert response.status_code == 200, response.text[:400]
        case = response.json()
        assert case['stage'] == stage

    assert case['stage'] == 'C1'
    advance('quality', 'C2')
    advance('discovery', 'C3')
    advance('production', 'C4')
    compounds = case['discovery']['compounds']
    for name in ('Eugenol', '(-)-Caryophyllene'):
        index = next(i for i, c in enumerate(compounds) if c['name'].lower() == name.lower())
        advance('molecular', 'C5', compound_index=index)
        target = case['molecular_prediction']['targets'][0]['id']
        advance('safety-shortlist', 'C5', target_ids=[target])
    advance('admet-batch', 'C6')
    keys = list(case['admet_runs'])
    assert len(keys) == 2
    advance('combination', 'C6', keys=keys, search=False)
    advance('batch-through-report', 'C10', weights=[60, 40], form='Capsule', units=100, loss=0)
    final = case
    for n in range(7, 11):
        saved = store.get(case['id'], case['revision'] + n - 10)
        assert saved['stage'] == f'C{n}'
        assert [item['share'] for item in saved['batch']['ingredients']] == [60, 40]
    report = client.get(url + '/report')
    assert report.status_code == 200
    assert all(name in report.text.lower() for name in ('eugenol', 'caryophyllene', '60%', '40%'))
    advance('quality', 'C2')
    for field in ('discovery', 'production', 'molecular_prediction', 'admet_runs', 'combination',
                  'batch', 'nonclinical', 'trial', 'readiness'):
        assert not case.get(field)
    assert store.get(case['id'], final['revision']) == final

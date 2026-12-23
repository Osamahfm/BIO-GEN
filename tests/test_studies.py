from fastapi.testclient import TestClient
import pytest
from biogen import store, studies
from biogen.app import app

client = TestClient(app)
study = dict(seed=42, signals=[10, -5], noise=4, interaction=2, replicates=20)
trial = dict(seed=2, event=0, control=0, response=100, dropout=0, threshold=5,
             n1=20, n2=60, n3=200, monthly=40, cost=100, budget=70000, design='Base')
audit = dict(events=1, observed=20, trigger=5, note='<script>alert(1)</script>')


def setup_case():
    c = store.create(dict(title='Synthetic', plant_part='leaves'))
    runs = {k: dict(compound=dict(name=k, smiles=k), shortlisted_targets=[], endpoints=[]) for k in ['A','B']}
    c = store.update(c['id'], 0, dict(stage='C6', molecular_prediction={'stub': True}, admet_runs=runs), 'fixture')
    c = post(c, 'combination', dict(keys=['A','B']))
    return post(c, 'batch', dict(weights=[60,40], loss=10, units=100, form='Tablet'))


def post(c, url, data, status=200):
    response = client.post('/api/cases/'+c['id']+'/'+url, json=dict(revision=c['revision'], **data))
    assert response.status_code == status, response.text[:400]
    return response.json()


def test_pipeline_and_archive():
    c7 = setup_case()
    post(c7, 'trial', trial, 422)
    post(c7, 'nonclinical', dict(study, signals=[1,2,3]), 422)
    c8 = post(c7, 'nonclinical', study)
    assert c8['nonclinical']['center'] == 4
    assert c8['stage'] == 'C8'
    post(c7, 'nonclinical', study, 409)
    post(c8, 'trial', dict(trial, budget=1), 422)
    c9 = post(c8, 'trial', trial)
    assert c9['stage'] == 'C9'
    designs = c9['trial']['designs']
    assert [d['pareto'] for d in designs] == [True, False, False]
    assert designs[1]['total'] == 540 and designs[1]['cost'] == 54000
    assert designs[1]['phases'][0]['any_event'] == 0
    assert designs[1]['phases'][2]['above'] == 100
    post(c9, 'readiness', dict(audit, events=21), 422)
    c10 = post(c9, 'readiness', audit)
    assert c10['stage'] == 'C10' and c10['readiness']['alerts']
    assert c10['readiness']['rate'] == 5
    report = ''.join(studies.report(c10))
    assert 'Synthetic trial designs' in report and '<script>' not in report
    assert 'Base · carried to C10' in report and 'central 95% range 100 to 100 pp' in report
    assert '&lt;script&gt;' in report
    exported = client.get('/api/cases/'+c10['id']+'/export.json').json()
    assert exported['case']['stage'] == 'C10'
    reviewed = post(c10, 'reviews', dict(reviewer='QA', role='test', note='Check assumptions', outcome='unresolved'))
    assert reviewed['stage'] == 'C9' and not reviewed['readiness']
    rerun = post(reviewed, 'nonclinical', study)
    assert not rerun['trial'] and not rerun['readiness']
    assert rerun['nonclinical']['scenarios'] == c8['nonclinical']['scenarios']
    changed = post(rerun, 'batch', dict(weights=[50,50], loss=0, units=200, form='Powder'))
    assert changed['stage'] == 'C7' and not changed['nonclinical']
    assert store.get(c10['id'], c10['revision']) == c10


def test_missing_monitoring_and_reset():
    c = post(post(setup_case(), 'nonclinical', study), 'trial', trial)
    c = post(c, 'readiness', dict(observed=0, events=0, trigger=10))
    assert c['readiness']['rate'] is None
    c = store.update(c['id'], c['revision'], dict(admet_runs={}, stage='C5'), 'reset')
    assert not any(c.get(k) for k in ['batch','combination','nonclinical','trial','readiness'])


def test_empty_arms_and_boundaries():
    rows = studies.trial_grid(studies.Trial(revision=1, **dict(trial, n2=2, n3=2, dropout=90)))
    assert 0 < rows[0]['phases'][1]['valid'] < studies.DRAWS
    with pytest.raises(ValueError):
        studies.Study(revision=1, **dict(study, noise=float('nan')))


def test_navigation():
    page = client.get('/').text
    for n in range(1,11):
        assert f'data-step="{n}"' in page
        assert f'id="step{n}State"' in page



def test_preview_is_read_only():
    c=setup_case()
    assert post(c,'ranking-preview',dict(weights=[40,60]))==[]
    post(c,'ranking-preview',dict(weights=[20,30]),422)
    post(dict(c,revision=0),'ranking-preview',{},409)
    assert store.get(c['id'])==c


def test_verified_split_propagates_to_all_studies():
    c=setup_case()
    runs=c['admet_runs']
    for key in runs:
        runs[key]['shortlisted_targets']=[dict(id=key,name=key,organism='Homo sapiens')]
        runs[key]['endpoints']=[dict(id='hERG',value=.8 if key=='B' else .2)]
    combo=c['combination']
    combo['stats']['hERG'].update(available=2,flagged=1)
    combo['diseases']=[dict(id='d',name='Example',linked=['A','B'],activity=[],targets={'A':'a','B':'b'},
                             sites=['Site'],scores={'A':.47,'B':.26})]
    c=store.update(c['id'],c['revision'],dict(combination=combo,admet_runs=runs,batch=None,stage='C6'),'fixture')
    data=dict(weights=[75,25],units=100,form='Tablet',loss=0,disease_id='d',optimized=True)
    post(c,'batch',dict(data,weights=[50,50]),422)
    c=post(c,'batch',data)
    assert c['batch']['optimization']['method']=='NSGA-II'
    c=post(c,'nonclinical',study)
    assert c['nonclinical']['center']==6.25
    c=post(c,'trial',trial)
    assert c['trial']['designs'][1]['phases'][2]['allocation']==[150,50]
    c=post(c,'readiness',audit)
    assert c['readiness']['flagged_ingredients']==[dict(name='B',share=25,endpoint='hERG',score=.8)]
    for k in ['nonclinical','trial','readiness']:
        assert c[k]['formulation']['disease_id']=='d'
        assert [i['share'] for i in c[k]['formulation']['ingredients']]==[75,25]
    html=studies.formulation_report(c['batch'])+''.join(studies.report(c))
    assert 'NSGA-II balanced shares' in html and html.count('A 75% + B 25%')==4
    assert 'B (25% of blend)' in html


def test_quick_run_is_atomic(monkeypatch):
    from fastapi import HTTPException
    c=setup_case()
    data=dict(weights=[35,65],units=100,form='Tablet',loss=0)
    def reject(*args):
        raise HTTPException(422,'Simulated last-stage failure')
    with monkeypatch.context() as m:
        m.setattr(studies,'readiness',reject)
        post(c,'batch-through-report',data,422)
    assert store.get(c['id'])==c
    result=post(c,'batch-through-report',data)
    assert result['revision']==c['revision']+4
    assert [x['stage'] for x in store.history(c['id'])[-4:]]==['C7','C8','C9','C10']
    assert result['readiness']['formulation']['ingredients'][0]['share']==35
    post(c,'batch-through-report',data,409)

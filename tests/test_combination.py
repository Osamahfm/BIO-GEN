import gc
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from biogen import combination, store


class TestCombination(unittest.TestCase):
    def setUp(self):
        self.case = dict(revision=2, admet_runs={
            k: dict(compound=dict(name=k), endpoints=[dict(id='DILI', value=v)],
                    shortlisted_targets=[dict(id='t', organism='Homo sapiens',
                                              evidence=dict(activity=dict(status=status)))])
            for k, v, status in [('A', .5, 'found'), ('B', None, 'unknown')]})

    def test_coverage(self):
        disease = dict(id='x', name='example', directLocations=[dict(name='site')])
        result = combination.summarize(self.case, ['A', 'B'], lambda t: ('gene', [dict(disease=disease)] * 2))
        self.assertEqual(result['shared'], 1)
        self.assertEqual(result['stats']['DILI'], dict(available=1, flagged=1, maximum=.5))
        row, = result['diseases']
        self.assertEqual(row['linked'], ['A', 'B'])
        self.assertEqual(row['activity'], ['A'])
        self.assertEqual(row['sites'], ['site'])

    def test_invalid_and_unavailable(self):
        for keys in [['A'], ['A', 'A'], ['B', 'C']]:
            with self.assertRaises(ValueError):
                combination.summarize(self.case, keys)
        result = combination.summarize(self.case, ['A', 'B'], lambda t: None)
        self.assertEqual(result['unavailable'], ['t'])

    def test_balance(self):
        self.case['combination'] = combination.summarize(self.case, ['A', 'B'])
        def run(weights):
            return combination.simulate(self.case, weights, 10, 200, 'Tablet', '', '')
        self.assertEqual([r['retained'] for r in run([40, 60])['ingredients']], [72, 108])
        for weights in [[100], [50, 49], [-1, 101], [float('nan'), 50]]:
            with self.assertRaises(ValueError):
                run(weights)

    def test_history(self):
        with TemporaryDirectory() as folder, patch.object(store, 'DATA', Path(folder)):
            key = store.create({})['id']
            store.update(key, 0, dict(stage='C7', combination={'keys': ['A', 'B']},
                                      batch={'units': 100}, admet_runs=self.case['admet_runs']), 'test')
            updated = store.update(key, 1, dict(admet_runs={}, stage='C5'), 'reset')
            self.assertIsNone(updated['batch'])
            self.assertIsNone(updated['combination'])
            self.assertEqual(store.get(key, 1)['batch']['units'], 100)
            gc.collect()  # Release transient SQLite handles before Windows cleanup.

def test_condition_anatomy_does_not_imply_activity():
    from biogen import disease_context
    case = dict(revision=1, admet_runs={
        k: dict(compound=dict(name=k), endpoints=[], shortlisted_targets=[
            dict(id=k, name='Target '+k, organism='Homo sapiens')]) for k in ('A','B')})
    case['combination'] = combination.summarize(case, ['A','B'])
    assert 'Online discovery was off' in disease_context.report(case)
    def lookup(tid):
        return tid, [dict(disease=dict(id='MONDO_0004975', name='Alzheimer disease')),
                     dict(disease=dict(id='category', name='Broad', isTherapeuticArea=True))]
    case['combination'] = combination.summarize(case, ['A','B'], lookup, lambda *args: {'status':'no_activity'})
    row, = case['combination']['diseases']
    assert row['sites'] == ['Brain'] and not row['activity'] and len(row['linked']) == 2
    report = disease_context.report(case)
    assert 'medlineplus.gov' in report and 'No treatment benefit' in report
    assert 'Target A' in report and 'Target B' in report


def test_weakest_link_ranking_and_missing_scores():
    from biogen import disease_context as dc
    keys = ['A','B']
    runs = {k: dict(compound=dict(name=k), shortlisted_targets=[dict(id=t,name=t) for t in ts])
            for k,ts in [('A',['a','b']),('B',['c'])]}
    def condition(name,scores):
        return dict(name=name, id=name, targets={s:s for s in 'abc'}, scores=scores,
                    linked=keys, sites=['site'], activity=[])
    rows=[condition('uneven',dict(a=.99,b=.4,c=.1)),condition('balanced',dict(a=.2,b=.5,c=.3)),
          condition('missing',dict(a=.9))]
    case=dict(admet_runs=runs,combination=dict(keys=keys,diseases=rows))
    ranked=dc.rank_associations(case)
    assert [r['floor'] for r in ranked]==[.3,.1]
    assert ranked[0]['links'][0][1]=='b'
    assert 'First for follow-up: balanced' in dc.ranking_report(case)


def test_anatomy_specificity_and_no_guessing():
    from biogen.anatomy_context import resolve, relevant
    row = dict(id='test',name='example',areas=['nervous system disorder'])
    assert resolve(row)['basis']=='System only'
    row['anatomical_ancestors']=relevant([{'name':'mouth disorder'}, {'name':'general disorder'}])
    assert resolve(row)==dict(label='Mouth',basis='Ontology class')
    row['indirect']=['Region']
    assert resolve(row)['basis']=='Indirect location'
    row['sites']=['Verified site']
    assert resolve(row)['label']=='Verified site'
    assert resolve(dict(id='test',name='unknown',areas=['phenotype']))['basis']=='Unknown'


def test_formulation_changes_ranking_not_evidence():
    from biogen.disease_context import preview
    import copy
    keys=['a','b']
    runs={k:dict(compound=dict(name=k),shortlisted_targets=[dict(id=k,name=k)]) for k in keys}
    def row(name,a,b):
        return dict(id=name,name=name,sites=[],linked=keys,activity=[],scores=dict(a=a,b=b),targets=dict(a='A',b='B'))
    case=dict(admet_runs=runs,combination=dict(keys=keys,diseases=[row('Left',.9,.1),row('Right',.1,.9),row('Zero',0,.9)]))
    before=copy.deepcopy(case)
    assert preview(case,[80,20])[0]['name']=='Left'
    assert preview(case,[20,80])[0]['name']=='Right'
    assert preview(case)[0]['equal']==preview(case)[0]['score']
    assert preview(case)[-1]['score']==0
    assert case==before
    case['batch']=dict(ingredients=[dict(smiles='b',share=80),dict(smiles='a',share=20)])
    assert preview(case)==preview(case,[20,80])
    for invalid in [[0,100],[20,40],[100],[float('nan'),15]]:
        with unittest.TestCase().assertRaises(ValueError):
            preview(case,invalid)

"""Exact Pareto comparison of saved plant-derived candidates and model scenarios."""

import hashlib
import json
from math import isfinite

from . import molecular, production, safety

OBJECTIVES = {
    'target_score': ('Target activity score', 'maximize'),
    'hERG': ('hERG blocking score', 'minimize'),
    'DILI': ('Liver injury score', 'minimize'),
    'AMES': ('Mutagenicity score', 'minimize'),
    'evidence': ('Reviewed safety endpoint coverage', 'maximize'),
}
SOURCE_FIELDS = ('profile', 'discovery', 'safety_shortlist', 'production_runs', 'production',
                 'production_searches', 'admet_runs')


def signature(case):
    payload = {key: case.get(key) for key in SOURCE_FIELDS}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(',', ':'),
                                     ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def target_options(case):
    targets = {row['id']: {'id': row['id'], 'name': row['name'], 'organism': row.get('organism')}
               for item in case.get('safety_shortlist', {}).values() for row in item['targets']}
    return sorted(targets.values(), key=lambda row: (row['name'], row['id']))


def status(case):
    result = case.get('candidate_comparison')
    fresh = bool(result and result['source_signature'] == signature(case))
    return dict(targets=target_options(case), shortlist_count=len(case.get('safety_shortlist', {})),
                comparison=result, current=fresh,
                selection=case.get('candidate_selection') if fresh else None)


def dominates(left, right, goals):
    # Inputs are complete finite values on the same endpoint definitions.
    a = [left[key] if direction == 'maximize' else -left[key] for key, direction in goals.items()]
    b = [right[key] if direction == 'maximize' else -right[key] for key, direction in goals.items()]
    return all(x >= y for x, y in zip(a, b)) and any(x > y for x, y in zip(a, b))


def pareto(rows, goals):
    eligible = [row for row in rows if not row['missing']]
    for row in rows:
        row['dominated_by'] = [other['compound']['smiles'] for other in eligible
                               if not row['missing'] and dominates(other['objectives'], row['objectives'], goals)]
        row['frontier'] = not row['missing'] and not row['dominated_by']
    return rows


def production_context(case, smiles):
    searches = case.get('production_searches', {})
    search = next((row for row in searches.values() if row.get('compound_smiles') == smiles), None)
    if search and all(key in search for key in ('best', 'unit', 'model_id', 'assumptions', 'input_revision', 'candidates')):
        return dict(status='modeled', best=search['best'], unit=search['unit'],
                    tested=len(search['candidates']) + len((search.get('precursor_grid') or {}).get('rows', [])),
                    model_id=search['model_id'], assumptions=search['assumptions'],
                    source_revision=search['input_revision'],
                    measure_next=search.get('measure_next', 'Measure precursor supply and reaction capacity to validate these production assumptions.'),
                    sources=search.get('input_provenance', {}).get('pathway_sources', []))
    return dict(status='unavailable', reason='No supported production scenario is saved for this species, part and structure.')


def reviewed_coverage(run):
    reviewed = []
    conflicting = []
    for endpoint in ('hERG', 'DILI', 'AMES'):
        review = run.get('endpoint_evidence', {}).get(endpoint, {}).get('review', {})
        if review.get('outcome') == 'measured' and review.get('citation_url', '').startswith('https://'):
            reviewed.append(endpoint)
        if review.get('outcome') == 'conflicting':
            conflicting.append(endpoint)
    return dict(reviewed=reviewed, conflicting=conflicting, total=3,
                note='Counts researcher-entered measured-evidence reviews with citations. Citation quality and clinical validity need independent assessment.')


def build(case, target_id, evidence_objective=False):
    candidates = list(case.get('safety_shortlist', {}).values())
    targets = {row['id']: row for row in target_options(case)}
    if not candidates or target_id not in targets:
        raise ValueError('Choose a target from the saved Process 5 shortlist.')
    searches = dict(case.get('production_searches', {}))
    configurations = production.catalog(case)
    for candidate in candidates:
        smiles = candidate['compound']['smiles']
        for key, configuration in configurations.items():
            if (configuration.get('kind')!='material_balance' and configuration['available'] and configuration['target']['smiles'] == smiles and key not in searches):
                searches[key] = production.automatic_search(case, configuration, configuration['assumptions'])
    runs = dict(case.get('admet_runs', {}))
    missing = [item for item in candidates if item['compound']['smiles'] not in runs]
    if missing:
        runs.update(safety.assess_many(case, missing))
    assembled = {**case, 'production_searches': searches, 'admet_runs': runs}
    objectives = {key: direction for key, (_label, direction) in OBJECTIVES.items()
                  if key != 'evidence' or evidence_objective}
    rows = []
    for item in candidates:
        compound = item['compound']
        smiles = compound['smiles']
        labels, _metadata, scores = molecular.score_panel(compound)
        if target_id not in labels:
            raise ValueError('The selected target is unavailable in the installed molecular model.')
        activity = round(float(scores[labels.index(target_id)]), 6)
        run = runs[smiles]
        endpoints = {row['id']: row for row in run['endpoints']}
        coverage = reviewed_coverage(run)
        values = {'target_score': activity}
        for key in ('hERG', 'DILI', 'AMES'):
            endpoint = endpoints.get(key, {})
            value = endpoint.get('value') if endpoint.get('status') == 'modeled' else None
            values[key] = value if isinstance(value, (float, int)) and isfinite(value) else None
        if evidence_objective:
            values['evidence'] = len(coverage['reviewed']) / coverage['total']
        target_evidence = next((row.get('evidence') for row in item['targets'] if row['id'] == target_id), None)
        rows.append(dict(compound=compound, objectives=values,
                         missing=[key for key, value in values.items() if value is None],
                         production=production_context(assembled, smiles), evidence=coverage,
                         target_evidence=target_evidence, flags=safety.follow_up(run),
                         source_revisions=dict(shortlist=item['input_revision'], admet=run['input_revision']),
                         research_indication=item['indication']))
    result = dict(input_revision=case['revision'], source_signature=signature(assembled),
                  target=targets[target_id], objectives=[dict(key=key, label=OBJECTIVES[key][0], direction=direction)
                                                      for key, direction in objectives.items()],
                  algorithm='Exact Pareto comparison of the finite shortlist',
                  candidates=pareto(rows, objectives),
                  assumptions=[
                      'Scores are compared for the same molecular target and the same ADMET endpoints.',
                      'Production flux uses compound-specific illustrative assumptions. It is shown as scenario context and excluded from cross-compound Pareto objectives.',
                      'A Pareto candidate has no tested competitor that is at least as good on every objective and better on at least one.',
                      'Target score is a model hypothesis. Clinical efficacy and dose require additional evidence.',
                      'Safety coverage counts cited reviews entered by researchers. It does not estimate confidence or clinical safety.',
                  ])
    return result, {'production_searches': searches, 'admet_runs': runs}

"""C6 evidence coverage and C7 batch scenarios."""
from math import isfinite
from concurrent.futures import ThreadPoolExecutor
from . import disease_context, anatomy_context


def summarize(case, keys, lookup=None, assay=None):
    runs = case.get('admet_runs') or {}
    if len(set(keys)) != len(keys) or len(keys) < 2 or any(k not in runs for k in keys):
        raise ValueError('Choose two or more distinct C6 compounds.')
    targets, diseases, missing = {}, {}, []

    def add(d, tid, gene):
        row = diseases.setdefault(d['id'], dict(id=d['id'], name=d['name'], areas=[], sites=[], indirect=[], targets={}))
        row['targets'][tid] = gene
        if d.get('resolvedAncestors') is not None:
            row['anatomical_ancestors'] = anatomy_context.relevant(d['resolvedAncestors'])
        if d.get('directLocations'):
            row['sites'] = [a['name'] for a in d['directLocations']]
        if d.get('indirectLocations'):
            row['indirect'] = [a['name'] for a in d['indirectLocations']]
        if d.get('therapeuticAreas'):
            row['areas'] = [a['name'] for a in d['therapeuticAreas']]

    for k in keys:
        for t in runs[k]['shortlisted_targets']:
            if t.get('organism') != 'Homo sapiens':
                continue
            tid = t['id']
            evidence = t.get('evidence') or {}
            targets.setdefault(tid, {})[k] = (evidence.get('activity') or {}).get('status') == 'found'
            d = evidence.get('disease') or {}
            if d.get('status') == 'found':
                add(d['disease'], tid, d['gene'])
    assays = []
    if lookup:
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = {tid: pool.submit(lookup, tid) for tid in targets}
            checks = {}
            if assay:
                for tid, members in targets.items():
                    for k, found in members.items():
                        if not found:
                            checks[k, tid] = pool.submit(assay, runs[k]['compound'].get('inchikey'), tid)
            for tid, future in results.items():
                result = future.result()
                if result is None:
                    missing.append(tid)
                    continue
                gene, rows = result
                for row in rows:
                    d = row['disease']
                    if d.get('isTherapeuticArea'):
                        continue
                    add(d, tid, gene)
                    diseases[d['id']].setdefault('scores', {})[tid] = row.get('score')
            for (k, tid), future in checks.items():
                record = future.result()
                targets[tid][k] = record['status'] == 'found'
                name = next(t['name'] for t in runs[k]['shortlisted_targets'] if t['id'] == tid)
                assays.append(dict(compound=runs[k]['compound']['name'], target=name, target_id=tid, **record))
    for d in diseases.values():
        disease_context.annotate(d)
        anatomy_context.enrich(d)
        pairs = [pair for tid in d['targets'] for pair in targets[tid].items()]
        d['linked'] = sorted({k for k, _ in pairs})
        d['activity'] = sorted({k for k, active in pairs if active})
    stats = {}
    for endpoint in ('hERG', 'DILI', 'AMES'):
        values = [r['value'] for k in keys for r in runs[k]['endpoints']
                  if r['id'] == endpoint and r.get('value') is not None]
        stats[endpoint] = dict(available=len(values), flagged=sum(v >= .5 for v in values),
                               maximum=max(values, default=None))
    return dict(keys=keys, input_revision=case['revision'], stats=stats,
                targets=len(targets), shared=sum(len(v) > 1 for v in targets.values()),
                searched=bool(lookup), unavailable=missing, assays=assays, search_limit=100 if lookup else None,
                diseases=sorted(diseases.values(), key=lambda d: (-len(d['linked']), -len(d['activity']), not bool(d['sites']), d['name'].casefold())))


def simulate(case, weights, loss, units, form, disease_id, site):
    combo = case.get('combination')
    if not combo or len(weights) != len(combo['keys']) or any(not isfinite(w) or w <= 0 for w in weights):
        raise ValueError('Enter a positive percentage for each saved ingredient.')
    if abs(sum(weights) - 100) > .000001 or not 0 <= loss < 100 or not 1 <= units <= 1000000:
        raise ValueError('Shares must total 100%. Check batch size and loss.')
    disease = next((d for d in combo['diseases'] if d['id'] == disease_id), None)
    if disease_id and not disease:
        raise ValueError('Select a saved association.')
    if form not in ('Capsule', 'Tablet', 'Powder'):
        raise ValueError('Unknown scenario.')
    retained = units * (100 - loss) / 100
    return dict(input_revision=case['revision'], form=form, units=units, loss=loss,
                retained=round(retained, 6), indication=disease and disease['name'], disease_id=disease_id,
                site=site.strip(), ingredients=[
                    dict(name=case['admet_runs'][k]['compound']['name'], smiles=k, share=w,
                         retained=round(retained * w / 100, 6))
                    for k, w in zip(combo['keys'], weights)])

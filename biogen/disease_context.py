"""Anatomical context for disease identifiers, independent of ingredient evidence."""
from html import escape
from . import anatomy_context
from math import exp, log, isfinite, fsum
from urllib.parse import quote

# Exact ontology IDs only. Never infer an organ from toxicity or general therapeutic areas.
REFERENCES = {
    'MONDO_0004975': ('Brain', 'alzheimersdisease'),
    'MONDO_0005180': ('Brain', 'parkinsonsdisease'),
    'MONDO_0043797': ('Spinal cord', 'spinalcordinjuries'),
    'MONDO_0005098': ('Brain', 'stroke'),
    'MONDO_0005002': ('Lungs', 'copd'),
    'MONDO_0005233': ('Lung', 'lungcancer'),
    'MONDO_0007254': ('Breast', 'breastcancer'),
    'MONDO_0008315': ('Prostate', 'prostatecancer'),
    'MONDO_0002268': ('Upper abdomen', 'indigestion'),
    'EFO_1000869': ('Bladder', 'interstitialcystitis'),
    'MONDO_0005045': ('Heart muscle', 'https://www.nhlbi.nih.gov/health/cardiomyopathy/types'),
}


def annotate(row):
    ref = REFERENCES.get(row['id'])
    if not row['sites'] and ref:
        label, source = ref
        row['sites'] = [label]
        row['site_reference'] = source if source.startswith('https:') else f'https://medlineplus.gov/{source}.html'


def report(case):
    combo = case['combination']
    keys = combo['keys']
    runs = case['admet_runs']
    rows = [dict(d) for d in combo['diseases']]
    for row in rows:
        anatomy_context.enrich(row)
    shared = [r for r in rows if len(r['linked']) == len(keys)]
    mapped = [r for r in shared if r['sites']]
    parts = ['<h2>Which conditions and body sites are linked to this blend?</h2>',
             '<p class="notice"><b>No treatment benefit or site of action established.</b> '
             'These are associations between predicted protein targets and conditions. '
             'The anatomical label describes the condition. Shared links cannot establish '
             'direction of effect, drug delivery, or synergy.</p>']
    if not combo['searched']:
        parts.append('<p>Online discovery was off. In Process 6, enable Explore additional diseases and save again.</p>')
    if combo['unavailable']:
        parts.append('<p>Incomplete target lookups: '+escape(', '.join(combo['unavailable']))+'</p>')
    if not rows:
        return ''.join(parts)+'<p>No condition links were retrieved. Body site unknown.</p>'
    if combo.get('search_limit'):
        parts.append(f'<p>Up to {combo["search_limit"]} direct Open Targets associations per mapped human target, '
                     'plus any saved C5 evidence. Broad therapeutic categories are excluded from the expanded search. '
                     'Conditions include symptoms and phenotypes. Counts depend on the search limit.</p>')
    parts.append(f'<p>{len(rows)} distinct conditions · {len(shared)} linked through every ingredient · '
                 f'{len(mapped)} shared with referenced or inherited anatomy · '
                 f'{sum(len(d["activity"]) == len(keys) for d in shared)} with activity records for every ingredient.</p>')
    if combo.get('assays'):
        parts.append('<h3>Exact compound checks · ChEMBL</h3><ul>')
        for a in combo['assays']:
            status = {'found':'Activity record retrieved (effect unverified)',
                      'no_activity':'No qualifying record in retrieved sample',
                      'no_exact_structure':'Exact structure unmapped'}.get(a['status'], 'Lookup incomplete')
            parts.append('<li>'+escape(a['compound']+' → '+a['target']+' · '+status)+'</li>')
        parts.append('</ul>')
    if not shared:
        parts.append('<p>No condition was linked through every ingredient in this search.</p>')

    def table(group):
        out = ['<table><tr><th>Condition</th><th>Disease anatomy</th><th>Ingredient → predicted target · Open Targets</th>'
               '<th>Ingredients with activity records</th></tr>']
        for d in group:
            site = escape(d['site_label'] + ' · ' + d['site_basis'])
            if d.get('site_reference'):
                site = f'<a href="{escape(d["site_reference"])}">{site}</a>'
            paths = []
            for k in d['linked']:
                for t in runs[k]['shortlisted_targets']:
                    gene = d['targets'].get(t['id'])
                    if gene:
                        url = 'https://platform.opentargets.org/evidence/'+quote(gene)+'/'+quote(d['id'])
                        label = escape(runs[k]['compound']['name']+' → '+t['name'])
                        paths.append(f'<a href="{url}">{label}</a>')
            out.append(f'<tr><td>{escape(d["name"])}</td><td>{site}</td><td>{"<br>".join(paths)}</td>'
                       f'<td>{len(d["activity"])} / {len(keys)}</td></tr>')
        return ''.join(out)+'</table>'
    if mapped:
        parts.append('<h3>Shared conditions with direct or inherited anatomy · alphabetical</h3>'+table(sorted(mapped,key=lambda r:r['name'].casefold())))
    for title, group in [('Shared conditions with system-only or unknown anatomy', [d for d in shared if not d['sites']]),
                         ('Partial ingredient links', [d for d in rows if len(d['linked']) < len(keys)])]:
        if group:
            parts.append(f'<details><summary>{title} ({len(group)})</summary>'+table(group)+'</details>')
    return ''.join(parts)


def shares(case, weights=None):
    keys = case['combination']['keys']
    if weights is None and case.get('batch'):
        by_key = {item['smiles']:item['share'] for item in case['batch']['ingredients']}
        weights = [by_key.get(k) for k in keys]
    if weights is None:
        weights = [100 / len(keys)] * len(keys)
    if (len(weights) != len(keys) or any(type(w) not in (float,int) or not isfinite(w)
                                         or not 0 < w <= 100 for w in weights)
            or abs(fsum(weights)-100) > 1e-6):
        raise ValueError('Supply one positive share per ingredient totalling 100%.')
    return weights


def rank_associations(case, weights=None):
    """Heuristic sensitivity analysis on target associations, never pharmacological activity."""
    weights = shares(case, weights)
    combo = case['combination']
    runs = case['admet_runs']
    ranked = []
    for d in combo['diseases']:
        if set(d['linked']) != set(combo['keys']):
            continue
        links = []
        evidence = []
        for k in combo['keys']:
            candidates = []
            for t in runs[k]['shortlisted_targets']:
                tid = t['id']
                score = d.get('scores', {}).get(tid)
                if (tid in d['targets'] and isinstance(score, (int, float))
                        and isfinite(score) and 0 <= score <= 1):
                    candidates.append((score, tid, t['name'], d['targets'][tid], t.get('score')))
            if not candidates:
                break
            best = max(candidates, key=lambda x: x[:4])
            links.append(best[:4])
            # Model outputs weight paths within one compound only. Missing model
            # data triggers uniform weighting, never an invented probability.
            known = all(isinstance(x[4], (int, float)) and 0 < x[4] <= 1 for x in candidates)
            factors = [x[4] if known else 1 for x in candidates]
            average = fsum(x[0]*v for x,v in zip(candidates,factors))/fsum(factors)
            evidence.append(dict(mean=average, low=min(x[0] for x in candidates),
                                 high=best[0], count=len(candidates), model=known,
                                 paths=candidates))
        else:
            def index(field, mix):
                vals = [x[field] for x in evidence]
                return exp(fsum(w*log(v) for w,v in zip(mix,vals))/fsum(mix)) if min(vals)>0 else 0.
            equal = index('mean', [1]*len(weights))
            weighted = equal if max(weights)==min(weights) else index('mean', weights)
            ranked.append(dict(disease=d, links=links, floor=min(x['mean'] for x in evidence),
                               anatomy=anatomy_context.resolve(d), evidence=evidence,
                               low=index('low', weights), peak=index('high', weights),
                               geometric=equal, weighted=weighted))
    for field in ('low','peak','geometric','weighted'):
        ranked.sort(key=lambda r: (-r[field], -r['floor'], r['disease']['name'].casefold(), r['disease']['id']))
        for position, r in enumerate(ranked,1):
            r[field+'_rank'] = position
    return ranked


def preview(case, weights=None):
    rows = rank_associations(case, weights)
    return [dict(id=r['disease']['id'], name=r['disease']['name'], **r['anatomy'],
                 score=r['weighted'], equal=r['geometric'], baseline=r['geometric_rank'],
                 low=r['low'], peak=r['peak'], peak_rank=r['peak_rank'], low_rank=r['low_rank'],
                 floor=r['floor'], activity=len(r['disease']['activity'])) for r in rows]


def ranking_report(case):
    rows = rank_associations(case)
    combo = case['combination']
    if not rows:
        return '<p>No shared condition has a saved association score for every ingredient. Review the Process 6 search.</p>'
    top = rows[0]
    weights = shares(case)
    name = escape(top['disease']['name'])
    labels = [escape(case['admet_runs'][k]['compound']['name']) for k in combo['keys']]
    baseline = next(r for r in rows if r['geometric_rank']==1)
    mix = ' + '.join(f'{n} {w:g}%' for n,w in zip(labels,weights))
    specific = sum(r['anatomy']['basis'] in ('Direct location','Reference') for r in rows)
    inherited = sum(r['anatomy']['basis'] in ('Indirect location','Ontology class') for r in rows)
    systems = sum(r['anatomy']['basis']=='System only' for r in rows)
    out = ['<h2>Research priorities · formulation sensitivity</h2>',
           f'<p><b>{mix}</b> · '+('saved C7 shares' if case.get('batch') else 'equal shares assumed until C7')+'</p>',
           f'<div class="notice"><b>First for follow-up: {name}</b> · {escape(top["anatomy"]["label"])} '
           f'({escape(top["anatomy"]["basis"])}) · {top["weighted"]:.4f}. '
           'Clinical benefit, site of action and synergy remain unknown. Anatomy describes disease context only.</div>',
           f'<p>Equal-share leader: {escape(baseline["disease"]["name"])}. '
           f'{sum(r["geometric_rank"] != r["weighted_rank"] for r in rows)} positions changed relative to equal shares.</p>',
           '<h3>Why the first condition ranks here</h3><ul>']
    for label, share, (score, tid, target, gene) in zip(labels,weights,top['links']):
        url = 'https://platform.opentargets.org/evidence/'+quote(gene)+'/'+quote(top['disease']['id'])
        out.append(f'<li>{label} ({share:g}%) → predicted target <a href="{url}">{escape(target)}</a> '
                   f'→ {name} · {score:.4f}</li>')
    out.append('</ul><p>These are the strongest individual links. The primary index uses all saved, scored '
               'targets per ingredient, averaged using relative prediction scores (equal weights if incomplete). '
               'These model weights are heuristic. The peak comparison uses each ingredient’s highest saved <a href="https://platform-docs.opentargets.org/associations">'
               'Open Targets association score</a> for this condition. For each scenario multiply each ingredient score raised to its fractional share. '
               'The equal-share column uses identical shares. The sensitivity range uses the weakest and strongest target per ingredient. It is not a confidence interval. A zero score gives zero. Missing links are excluded, never filled in. '
               'Ties use the higher minimum score, then alphabetical order.</p>')
    out.append('<p class="notice">This is a sensitivity analysis. Mass fractions weight the existing associations by assumption. '
               'They do not measure exposure, potency or dose response. Changing shares cannot add biological evidence. '
               'Predicted targets and evidence about other drugs may be unrelated to effects of this blend.</p>')
    out.append(f'<p>Conditions with qualifying exact activity records for every ingredient: '
               f'{sum(len(r["disease"]["activity"])==len(labels) for r in rows)} / {len(rows)}. '
               'Activity records alone do not establish a helpful effect.</p>')
    out.append(f'<h3>{len(rows)} ranked conditions</h3><p>{specific} direct or referenced · {inherited} inherited · '
               f'{systems} system only · {len(rows)-specific-inherited-systems} unmapped. '
               'Ontology classes are inherited from Open Targets disease categories. A system label does not identify a specific organ. '
               'The ranking includes all fully scored shared conditions regardless of anatomy coverage.</p>')
    out.append('<div style="overflow:auto"><table><thead><tr><th>Rank</th><th>Condition</th><th>Body context / basis</th>'+
               ''.join('<th>'+n+'</th>' for n in labels)+'<th>Weighted</th><th>Target range (low / peak ranks)</th><th>Equal (rank)</th><th>Weakest link</th></tr></thead><tbody>')
    for i,row in enumerate(rows,1):
        d,ctx = row['disease'],row['anatomy']
        site = escape(ctx['label'])
        ref = d.get('site_reference') or 'https://platform.opentargets.org/disease/'+quote(d['id'])
        cells = ''.join(f'<td><a title="{escape(label)}" href="https://platform.opentargets.org/evidence/{quote(gene)}/{quote(d["id"])}">{score:.4f}</a></td>'
                        for score, _, label, gene in row['links'])
        out.append(f'<tr><td>{i}</td><td>{escape(d["name"])}</td><td><a href="{escape(ref)}">{site}</a>'
                   f'<br>{escape(ctx["basis"])}</td>{cells}<td><b>{row["weighted"]:.4f}</b></td>'
                   f'<td>{row["low"]:.4f}–{row["peak"]:.4f} (#{row["low_rank"]} / #{row["peak_rank"]})</td>'
                   f'<td>{row["geometric"]:.4f} (#{row["geometric_rank"]})</td><td>{row["floor"]:.4f}</td></tr>')
    out.append('</tbody></table></div><p>Click a score to review target evidence. See section 06 for safety flags and partial matches.</p>')
    selected = next((r for r in rows if r['disease']['id']==(case.get('batch') or {}).get('disease_id')),top)
    out.append('<details><summary>Inspect target weights for '+escape(selected['disease']['name'])+'</summary>')
    for label, item in zip(labels,selected['evidence']):
        out.append(f'<p><b>{label}</b> · mean {item["mean"]:.4f}</p><ul>')
        for association, _, target, gene, model in item['paths']:
            url='https://platform.opentargets.org/evidence/'+quote(gene)+'/'+quote(selected['disease']['id'])
            weight=f'model score {model:.4f}' if item['model'] else 'equal weighting'
            out.append(f'<li><a href="{url}">{escape(target)}</a> · {association:.4f} · {weight}</li>')
        out.append('</ul>')
    out.append('</details>')
    return ''.join(out)

"""Exploratory simulations only. No inference from model scores to human outcomes."""
from math import ceil
from typing import Annotated, Literal

import numpy as np
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from . import store

router = APIRouter(prefix='/api/cases/{case_id}')
Percent = Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)]
DRAWS = 5000


class Request(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    revision: int = Field(ge=0, strict=True)


class Simulation(Request):
    seed: int = Field(ge=0, le=4294967295, strict=True)


class Study(Simulation):
    signals: list[Annotated[float, Field(ge=-100, le=100)]] = Field(min_length=2)
    noise: float = Field(gt=0, le=100)
    interaction: float = Field(ge=0, le=100)
    replicates: int = Field(ge=2, le=1000, strict=True)


class Trial(Simulation):
    event: Percent
    control: Percent
    response: Percent
    dropout: float = Field(ge=0, le=90)
    threshold: float = Field(gt=0, le=100)
    n1: int = Field(ge=2, le=10000, strict=True)
    n2: int = Field(ge=2, le=10000, strict=True)
    n3: int = Field(ge=2, le=10000, strict=True)
    monthly: int = Field(ge=1, le=10000, strict=True)
    cost: float = Field(gt=0, le=1000000)
    budget: float = Field(gt=0, le=1e12)
    design: Literal['Compact', 'Base', 'Expanded']


class Audit(Request):
    observed: int = Field(ge=0, le=1000000, strict=True)
    events: int = Field(ge=0, le=1000000, strict=True)
    trigger: Percent
    note: str = Field(max_length=1000, default='')


def require(case_id, body, key, number):
    case = store.get(case_id)
    if case['revision'] != body.revision:
        raise HTTPException(409, 'Case changed. Reopen it before saving.')
    if not case.get(key):
        raise HTTPException(422, f'Save Process {number} first.')
    return case


def summary(values):
    low, mid, high = np.percentile(values, [2.5, 50, 97.5])
    return dict(low=round(float(low), 4), median=round(float(mid), 4), high=round(float(high), 4))


def save(case, body, key, stage, **results):
    batch = case['batch']
    context = dict(batch_revision=batch.get('revision', batch['input_revision']+1),
                   disease_id=batch['disease_id'], indication=batch['indication'],
                   ingredients=[dict(name=i['name'], share=i['share']) for i in batch['ingredients']],
                   optimization=batch.get('optimization'))
    record = dict(input_revision=body.revision, formulation=context, assumptions=body.model_dump(exclude={'revision'}),
                  method_version=1, **results)
    return store.update(case['id'], body.revision, {key: record, 'stage': stage},
                        f'{stage} · {key.capitalize()} scenario saved')


@router.post('/nonclinical')
def nonclinical(case_id: str, body: Study):
    case = require(case_id, body, 'batch', 7)
    batch = case['batch']
    if len(body.signals) != len(batch['ingredients']):
        raise HTTPException(422, 'Provide one hypothetical signal per saved ingredient.')
    terms = [row['share'] * signal / 100 for row, signal in zip(batch['ingredients'], body.signals)]
    center = sum(terms)
    # Independent Gaussian noise in the means of two equally sized synthetic groups.
    errors = np.random.default_rng(body.seed).normal(0, body.noise * (2 / body.replicates)**.5, DRAWS)
    scenarios = []
    for shift in (-body.interaction, 0, body.interaction):
        contrast = center + shift + errors
        scenarios.append(dict(shift=shift, **summary(contrast),
                              positive=round(float(np.mean(contrast > 0) * 100), 2)))
    return save(case, body, 'nonclinical', 'C8', draws=DRAWS, contributions=terms,
                center=round(center, 5), scenarios=scenarios)


def trial_grid(body):
    rows = []
    for index, (name, scale) in enumerate([('Compact', .75), ('Base', 1), ('Expanded', 1.25)]):
        rng = np.random.default_rng([body.seed, index])
        phases = []
        total = months = 0
        for phase, size in enumerate([body.n1, body.n2, body.n3], 1):
            n = ceil(size * scale)
            enrolled = n if phase == 1 else 2*n
            total += enrolled
            months += ceil(enrolled / body.monthly)
            retained = rng.binomial(n, 1-body.dropout/100, DRAWS)
            if phase == 1:
                events = rng.binomial(retained, body.event/100)
                phases.append(dict(phase=1, enrolled=enrolled, **summary(events),
                                   any_event=round(float(np.mean(events > 0)*100), 2)))
            else:
                controls = rng.binomial(n, 1-body.dropout/100, DRAWS)
                valid = (retained > 0) & (controls > 0)
                a, b = retained[valid], controls[valid]
                delta = 100*(rng.binomial(a, body.response/100)/a - rng.binomial(b, body.control/100)/b)
                phases.append(dict(phase=phase, enrolled=enrolled, valid=len(delta),
                                   **(summary(delta) if len(delta) else {}),
                                   above=round(float(np.mean(delta >= body.threshold-1e-10)*100), 2)
                                   if len(delta) else None))
        rows.append(dict(name=name, phases=phases, total=total, months=months,
                         cost=round(total*body.cost, 2), feasible=total*body.cost <= body.budget,
                         width=round(phases[-1]['high']-phases[-1]['low'], 4) if phases[-1]['valid'] else None))
    def objectives(row):
        return (row['width'], row['total'], row['months'], row['cost'])
    eligible = [r for r in rows if r['feasible'] and r['width'] is not None]
    for row in rows:
        row['pareto'] = row in eligible and not any(
            all(x <= y for x, y in zip(objectives(other), objectives(row)))
            and objectives(other) != objectives(row) for other in eligible)
    return rows


FIBROMYALGIA = 'MONDO_0005546'


def reference_scenarios(batch, body):
    """Pooled placebo uncertainty, held equal in both arms to avoid an efficacy prior."""
    if batch.get('disease_id') != FIBROMYALGIA:
        return None
    scenarios = []
    for rate in (29.4, 30.8, 32.3):
        params = body.model_copy(update=dict(control=rate, response=rate))
        design = next(d for d in trial_grid(params) if d['name']==body.design)
        phase = design['phases'][-1]
        scenarios.append(dict(rate=rate, above=phase['above'], valid=phase['valid'],
                              low=phase.get('low'), high=phase.get('high')))
    return dict(source='https://pubmed.ncbi.nlm.nih.gov/22120916/', scenarios=scenarios)


@router.post('/trial')
def trial(case_id: str, body: Trial):
    case = require(case_id, body, 'nonclinical', 8)
    rows = trial_grid(body)
    # Abstract allocation only. Control arms receive no simulated blend.
    for design in rows:
        for phase in design['phases']:
            slots = phase['enrolled'] if phase['phase']==1 else phase['enrolled']//2
            phase['blend_slots'] = slots
            phase['allocation'] = [round(slots*i['share']/100, 6) for i in case['batch']['ingredients']]
    if not any(r['feasible'] and r['name'] == body.design for r in rows):
        raise HTTPException(422, 'Selected design exceeds the assumed budget. Reduce enrollment or revise the budget.')
    return save(case, body, 'trial', 'C9', draws=DRAWS, designs=rows,
                study_center=case['nonclinical']['center'], reference=reference_scenarios(case['batch'],body))


@router.post('/readiness')
def readiness(case_id: str, body: Audit):
    case = require(case_id, body, 'trial', 9)
    if body.events > body.observed:
        raise HTTPException(422, 'Affected records cannot exceed monitored records.')
    combo, batch = case['combination'], case['batch']
    chosen = next(r for r in case['trial']['designs'] if r['name'] == case['trial']['assumptions']['design'])
    gaps = ['Specimen chemistry and blend identity require verification.',
            'Mixture interactions, stability and biological safety remain unverified.',
            'Nonclinical and clinical outputs are synthetic. Independent studies are missing.',
            'Jurisdiction-specific review and authorization are outside this workspace.']
    disease = next((d for d in combo['diseases'] if d['id'] == batch['disease_id']), None)
    if not disease:
        gaps.append('No disease selected. Target associations remain exploratory.')
    elif len(disease['activity']) < len(combo['keys']):
        gaps.append('Incomplete ingredient activity records for the selected disease.')
    if combo['unavailable']:
        gaps.append('Some disease lookups failed.')
    if not batch['site']:
        gaps.append('No researcher body-site hypothesis recorded.')
    if any(p.get('valid', DRAWS) < DRAWS for p in chosen['phases']):
        gaps.append('Some trial draws had an empty arm and were excluded from response summaries.')
    unresolved = sum(r['outcome'] == 'unresolved' for r in case['reviews'])
    sources = sum(r['outcome'] == 'evidence_supported' and bool(r.get('source_url')) for r in case['reviews'])
    if unresolved or not sources:
        gaps.append('Review open questions and attach relevant source records.')
    alerts = []
    flagged_ingredients = []
    for ingredient in batch['ingredients']:
        run = case['admet_runs'][ingredient['smiles']]
        for endpoint in run['endpoints']:
            if (endpoint['id'] in combo['stats'] and endpoint.get('value') is not None
                    and endpoint['value'] >= .5):
                flagged_ingredients.append(dict(name=ingredient['name'], share=ingredient['share'],
                                                endpoint=endpoint['id'], score=endpoint['value']))
    for endpoint, stat in combo['stats'].items():
        if stat['flagged']:
            alerts.append(f"{endpoint}: {stat['flagged']} ingredient flag(s) for review.")
        if stat['available'] < len(combo['keys']):
            gaps.append(f'{endpoint} has missing ingredient scores.')
    rate = 100*body.events/body.observed if body.observed else None
    if rate is None:
        gaps.append('No synthetic monitoring records supplied.')
    elif rate >= body.trigger:
        alerts.append('Synthetic monitoring rate meets the scenario threshold.')
    return save(case, body, 'readiness', 'C10', status='HOLD · Research only',
                rate=None if rate is None else round(rate, 4), gaps=gaps, alerts=alerts,
                sources=sources, unresolved=unresolved, design=chosen['name'], flagged_ingredients=flagged_ingredients)


def formulation_report(batch):
    from html import escape
    mix = ' + '.join(f'{escape(i["name"])} {i["share"]:g}%' for i in batch['ingredients'])
    anatomy = batch.get('anatomy') or {}
    out = ['<h2>Selected formulation · '+escape(batch.get('indication') or 'Exploratory')+'</h2>',
           '<p><strong>'+mix+'</strong> · '+escape(batch['form'])+'</p>']
    if simulation := batch.get('tablet'):
        row = simulation['rows'][simulation['selected']]
        out.append(f'<h3>Synthetic tablet study · {escape(simulation["method"])} · run {simulation["selected"]+1}</h3>')
        out.append('<p>Illustrative only. Active blend 30% of tablet mass. '
                   + ' · '.join(f'{escape(key)} {value}%' for key,value in row['excipients'].items())+'</p>')
        out.append(f'<p>Q45 {row["q45"]}% · hardness {row["hardness"]} arbitrary units · '
                   f'friability {row["friability"]}% · seed {simulation["seed"]}. '
                   'These synthetic values are independent of compound identity and clinical outcomes.</p>')
    if anatomy:
        out.append('<p>Disease context · '+escape(anatomy['label'])+' ('+escape(anatomy['basis'])+')</p>')
    if opt := batch.get('optimization'):
        out.append(f'<p>NSGA-II balanced shares · association index {opt["index"]:.4f} · '
                   f'seed {opt["seed"]} · {opt["generations"]} generations · population {opt["population"]}</p>')
        if opt.get('harmonic') is not None:
            out.append(f'<p>Weak-link sensitivity (weighted harmonic mean) {opt["harmonic"]:.4f}. '
                       'The selected split minimizes the largest relative loss across the geometric and harmonic '
                       'indices and the largest ingredient share. This balances association evidence and diversity. '
                       'It does not optimize toxicity or clinical response.</p>')
    else:
        out.append('<p>Saved shares · no verified optimization recorded.</p>')
    out.append('<p>Research scenario only. The following comparison ranks other conditions using this same blend. '
               'Clinical outcomes are assumed independently of shares.</p>')
    return ''.join(out)


def report(case):
    from html import escape
    import json
    sections = []
    for number, key, title in [(8, 'nonclinical', 'Nonclinical sensitivity'),
                               (9, 'trial', 'Synthetic trial designs'),
                               (10, 'readiness', 'Readiness and monitoring')]:
        row = case.get(key)
        if not row:
            continue
        sections.append(f'<h2>{number:02} · {title}</h2><p>Input revision {row["input_revision"]} · '
                        'Hypothetical only. No safety, efficacy or authorization is established.</p>')
        if context := row.get('formulation'):
            mix = ' + '.join(f'{escape(i["name"])} {i["share"]:g}%' for i in context['ingredients'])
            sections.append(f'<p>C7 revision {context["batch_revision"]} · {escape(context["indication"] or "Exploratory")} · {mix}</p>')
        sections.append('<p>Inputs · ' + escape(json.dumps(row['assumptions'], ensure_ascii=False)) + '</p>')
        if number == 8:
            sections.append('<p>Simulated blend minus control in arbitrary units. Median and central 95% range.</p>')
            if row.get('formulation'):
                for item, term in zip(row['formulation']['ingredients'],row['contributions']):
                    sections.append(f'<p>{escape(item["name"])} · weighted contribution {term:.4g} arbitrary units</p>')
            for s in row['scenarios']:
                sections.append(f'<p>Shift {s["shift"]} · {s["median"]} [{s["low"]}, {s["high"]}] · '
                                f'{s["positive"]}% above zero</p>')
        elif number == 9:
            if reference := row.get('reference'):
                sections.append('<h3>Fibromyalgia reference · no assumed benefit</h3>'
                                '<p>A <a href="https://pubmed.ncbi.nlm.nih.gov/22120916/">published meta-analysis</a> '
                                'estimated that 30.8% of placebo participants reached at least 30% pain reduction '
                                '(95% CI 29.4–32.3%). Both simulated arms use the same rate. These are '
                                'sensitivity scenarios for the selected Phase III design. Crossing the threshold '
                                'under equal assumptions illustrates sampling noise. No Tulsi response was estimated.</p>'
                                '<table><tr><th>Both arms</th><th>Central 95% difference (percentage points)</th>'
                                '<th>Reached threshold</th><th>Valid draws</th></tr>')
                for x in reference['scenarios']:
                    interval=f'{x["low"]} to {x["high"]}' if x['valid'] else 'Unavailable'
                    freq=str(x['above'])+'%' if x['valid'] else 'Unavailable'
                    sections.append(f'<tr><td>{x["rate"]}%</td><td>{interval}</td><td>{freq}</td><td>{x["valid"]}</td></tr>')
                sections.append('</table>')
            else:
                sections.append('<p>No matched published control benchmark was applied. Response rates are scenario inputs.</p>')
            for d in row['designs']:
                handoff = ' · carried to C10' if d['name'] == row['assumptions']['design'] else ''
                sections.append(f'<h3>{d["name"]}{handoff} · N={d["total"]} · {d["months"]} recruitment months · '
                                f'{d["cost"]} cost units · within budget: {d["feasible"]} · Pareto: {d["pareto"]}</h3>')
                for p in d['phases']:
                    if 'allocation' in p:
                        amounts = ', '.join(f'{escape(i["name"])} {x:g}' for i,x in zip(row['formulation']['ingredients'],p['allocation']))
                        sections.append(f'<p>Phase {p["phase"]} · {p["blend_slots"]} virtual blend slots · '
                                        f'{amounts} (one abstract unit per slot, no dosing implication)</p>')
                    valid = p.get('valid', row['draws'])
                    if not valid:
                        sections.append(f'<p>Phase {p["phase"]} · N={p["enrolled"]} · no valid draws</p>')
                        continue
                    if p['phase'] == 1:
                        unit = 'events'
                        frequency = f'any event {p["any_event"]}%'
                    else:
                        unit = 'pp'
                        frequency = f'at least {row["assumptions"]["threshold"]:g} pp in {p["above"]}%'
                    sections.append(f'<p>Phase {p["phase"]} · N={p["enrolled"]} · median {p["median"]:g} {unit} · '
                                    f'central 95% range {p["low"]:g} to {p["high"]:g} {unit} · {frequency} · '
                                    f'valid draws {valid}/{row["draws"]}</p>')
        else:
            sections.append(f'<p>{escape(row["status"])} · {row["design"]} · monitoring rate: '
                            + ('no data' if row['rate'] is None else str(row['rate'])+'%')+'</p>')
            for flag in row.get('flagged_ingredients', []):
                sections.append(f'<p>{escape(flag["endpoint"])} · {escape(flag["name"])} ({flag["share"]:g}% of blend) · '
                                f'individual model score {flag["score"]:.4f}. Mixture risk unknown.</p>')
            sections.extend('<p>'+escape(x)+'</p>' for x in row['alerts']+row['gaps'])
    return sections


def decision_summary(case):
    from html import escape
    from .disease_context import preview
    batch, combo, audit = case['batch'], case['combination'], case['readiness']
    rows = preview(case)
    selected = next(((n,r) for n,r in enumerate(rows,1) if r['id']==batch['disease_id']),None)
    out = ['<section class="decision"><h2>Evidence at a glance</h2>']
    if selected:
        rank,r = selected
        out.append(f'<p><b>#{rank} of {len(rows)} fully scored conditions</b> at these same shares. '
                   f'{escape(r["name"])} · {r["score"]:.4f} compared with {r["equal"]:.4f} at equal shares '
                   f'({r["score"]-r["equal"]:+.4f}). Target selection gives ranks #{r["low_rank"]} '
                   f'and #{r["peak_rank"]} under weakest and strongest links.</p>')
        out.append(f'<p><b>Evidence gap</b> · {r["activity"]}/{len(combo["keys"])} ingredients have retrieved '
                   'activity records for linked targets. Changes to the index reflect mathematical weighting. '
                   'The selected shares are hypothetical and do not establish a treatment or dose.</p>')
    if combo.get('source_revision'):
        out.append(f'<p>Reused the saved association and assay lookup from source revision {int(combo["source_revision"])} '
                   'so that changes can be compared on the same evidence.</p>')
    if trial := case.get('trial'):
        design = next(d for d in trial['designs'] if d['name']==trial['assumptions']['design'])
        phase = design['phases'][-1]
        if phase.get('valid') and trial['assumptions']['response']==trial['assumptions']['control']:
            out.append(f'<p><b>Simulation check</b> · Both arms assume the same response. '
                       f'{phase["above"]}% of valid Phase III draws still reached a difference of at least '
                       f'{trial["assumptions"]["threshold"]:g} percentage points by chance.</p>')
    out.append(f'<p><b>Review status</b> · {escape(audit["status"])} · {len(audit["gaps"])} unresolved gaps. '
               'See Steps 8–10 for assumptions, safety signals and the review checklist.</p></section>')
    return ''.join(out)

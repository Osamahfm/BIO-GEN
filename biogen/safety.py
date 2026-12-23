"""Local ADMET-AI inference and endpoint-level interpretation for C6."""

import csv
from functools import lru_cache
from importlib.metadata import version
from importlib.resources import files
from math import isfinite
from threading import Lock

from rdkit import Chem

SOURCE = 'https://github.com/swansonk14/admet_ai/tree/v_2.0.0'
CITATION = 'https://doi.org/10.1093/bioinformatics/btae416'
INFERENCE_LOCK = Lock()
SIGNALS = (
    ('Liver', 'DILI', 'Drug-induced liver injury model signal.'),
    ('Heart', 'hERG', 'Predicted blocking of a heart ion channel relevant to rhythm.'),
    ('Genetic toxicity', 'AMES', 'Predicted Ames mutagenicity assay signal.'),
    ('Brain exposure', 'BBB_Martins', 'Predicted ability to cross the blood–brain barrier. Direct neurological toxicity is outside this panel.'),
    ('Kidney injury', None, 'Direct kidney injury is outside this panel. Liver-based clearance models cannot establish renal safety.'),
)
LIMITATIONS = [
    'Classification scores describe model endpoints, not the probability that a person will be harmed.',
    'The model evaluates one molecular structure. Plant extracts, formulation, dose and exposure need separate assessment.',
    'Laboratory and clinical evidence are required to establish safety.',
]


@lru_cache(maxsize=1)
def model():
    import torch
    from admet_ai import ADMETModel

    torch.set_num_threads(min(torch.get_num_threads(), 4))
    return ADMETModel(include_physchem=False, drugbank_path=None, num_workers=0)


@lru_cache(maxsize=1)
def endpoint_metadata():
    resource = files('admet_ai').joinpath('resources', 'data', 'admet.csv')
    with resource.open(encoding='utf-8-sig', newline='') as data:
        return {row['id']: row for row in csv.DictReader(data) if row['category'] != 'Physicochemical'}


@lru_cache(maxsize=32)
def _prediction_batch(engine, structures):
    # Cache just the raw, structure-dependent model output, never case evidence.
    return engine.predict(list(structures)).to_dict(orient='index')


def assess_many(case, candidates):
    smiles = [candidate['compound']['smiles'] for candidate in candidates]
    if not smiles or any(not Chem.MolFromSmiles(item) for item in smiles):
        raise ValueError('Choose shortlisted compounds with valid molecular structures.')
    with INFERENCE_LOCK:
        predictions = _prediction_batch(model(), tuple(sorted(set(smiles))))
    return {key: assessment(case, candidate, predictions[key])
            for key, candidate in zip(smiles, candidates, strict=True)}


def assessment(case, candidate, predictions):
    compound = candidate['compound']
    metadata = endpoint_metadata()
    if set(predictions) != set(metadata):
        raise RuntimeError('The ADMET-AI outputs do not match the bundled endpoint definitions.')
    endpoints = {}
    for key, definition in metadata.items():
        number = float(predictions[key])
        value = round(number, 6) if isfinite(number) else None
        field = dict(id=key, name=definition['name'], category=definition['category'],
                     task=definition['task_type'], species=definition['species'],
                     units=None if definition['units'] == '-' else definition['units'],
                     dataset_url=definition['url'],
                     status='modeled', value=value)
        if value is None:
            field.update(status='unavailable')
        elif not float(definition['minimum']) <= number <= float(definition['maximum']):
            field.update(status='outside_endpoint_range', raw_value=value, value=None)
        endpoints[key] = field
    signals = [dict(name=label, explanation=explanation, endpoint=endpoints.get(key))
               for label, key, explanation in SIGNALS]
    result = dict(compound=compound, indication=candidate['indication'], input_revision=case['revision'],
                shortlist_revision=candidate['input_revision'], shortlisted_targets=candidate['targets'],
                unresolved_questions=candidate['unresolved_questions'], model='ADMET-AI',
                model_version=version('admet-ai'), model_source=SOURCE, citation=CITATION,
                signals=signals, endpoints=list(endpoints.values()), limitations=LIMITATIONS)
    result['flags'] = follow_up(result)
    return result

FOLLOW_UP = {
    'hERG': ('Cardiac ion-channel signal', 'Look for a functional hERG blocking assay on this structure.'),
    'DILI': ('Liver injury signal', 'Review dose, exposure, and liver injury evidence with a toxicologist.'),
    'AMES': ('Mutagenicity signal', 'Look for an Ames assay and check the strain and metabolic activation conditions.'),
}
FORMULATION_ENDPOINTS = ('HIA_Hou', 'Solubility_AqSolDB', 'Caco2_Wang')
SCREENING_CUTOFF = 0.5


def follow_up(run):
    flags = []
    for row in run['endpoints']:
        endpoint = row['id']
        if row['status'] != 'modeled':
            reason = 'Outside the endpoint range.' if row['status'] == 'outside_endpoint_range' else 'No usable model value.'
            flags.append(dict(endpoint=endpoint, title=row['name'] + ' unavailable', reason=reason,
                              action='Exclude this estimate from downstream simulations and look for a measured value.'))
        elif endpoint in FOLLOW_UP and row['value'] >= SCREENING_CUTOFF:
            title, action = FOLLOW_UP[endpoint]
            reason = f'Model score {row["value"]:.3g} meets the {SCREENING_CUTOFF:g} review cutoff.'
            flags.append(dict(endpoint=endpoint, title=title, reason=reason, action=action))
    return flags


def formulation_handoff(run):
    evidence = run.get('endpoint_evidence', {})
    estimates = [row for row in run['endpoints'] if row['id'] in FORMULATION_ENDPOINTS]
    return dict(compound=run['compound'], model=run['model'], model_version=run['model_version'],
                input_revision=run['input_revision'], estimates=estimates, flags=follow_up(run),
                uncertainty=run['unresolved_questions'] + [
                    'Direct kidney injury and neurological toxicity require separate evidence.',
                    'The model estimates describe the isolated compound. Formulation-specific measurements are still needed.'],
                endpoint_evidence=evidence)

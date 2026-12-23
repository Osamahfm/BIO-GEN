"""Process 5 inference with the upstream ChEMBL 36 ONNX model."""

from functools import lru_cache
import json

import numpy as np
from rdkit import Chem, DataStructs
from rdkit.Chem import rdFingerprintGenerator

from .settings import MODELS

DIRECTORY = MODELS / 'chembl36'
SOURCE = 'https://github.com/chembl/chembl_multitask_model'
COMMIT = '872a38a6457364dd2478168a991fb1a7be0c811f'
FINGERPRINT = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=1024)
LIMITATIONS = [
    'Scores rank predicted target activity in the ChEMBL model. They do not measure binding affinity, clinical efficacy or dose.',
    'The case indication is research context. A suggested protein requires separate disease and experimental evidence.',
]


@lru_cache(maxsize=1)
def load_model():
    import onnxruntime as ort

    settings = ort.SessionOptions()
    settings.intra_op_num_threads = 2
    session = ort.InferenceSession(str(DIRECTORY / 'chembl_36_multitask.onnx'),
                                   sess_options=settings, providers=['CPUExecutionProvider'])
    labels = json.loads((DIRECTORY / 'targets_36_all.json').read_text(encoding='utf-8'))
    outputs = [node.name for node in session.get_outputs()]
    if outputs != labels or session.get_inputs()[0].shape != [1024]:
        raise RuntimeError('ChEMBL model and target list do not match.')
    metadata_file = DIRECTORY / 'target_metadata.json'
    metadata = json.loads(metadata_file.read_text(encoding='utf-8-sig'))
    if set(metadata) != set(labels):
        raise RuntimeError('ChEMBL target metadata does not cover the model outputs.')
    return session, labels, metadata


def score_panel(compound):
    session, labels, metadata = load_model()
    return labels, metadata, _panel(session, compound['smiles'], len(labels)).copy()


@lru_cache(maxsize=512)
def _panel(session, smiles, count):
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        raise ValueError('Choose a compound with a valid molecular structure.')
    descriptor = np.zeros(1024, dtype=np.float32)
    DataStructs.ConvertToNumpyArray(FINGERPRINT.GetFingerprint(mol), descriptor)
    predictions = session.run(None, {session.get_inputs()[0].name: descriptor})
    scores = np.concatenate(predictions).ravel()
    if len(scores) != count or not np.isfinite(scores).all() or np.any((scores < 0) | (scores > 1)):
        raise RuntimeError('The ChEMBL model returned invalid scores.')
    return scores


def predict(case, compound, human_only=True):
    labels, metadata, scores = score_panel(compound)
    panel = ((target, float(score)) for target, score in zip(labels, scores)
             if not human_only or metadata.get(target, {}).get('organism') == 'Homo sapiens')
    ranked = sorted(panel, key=lambda row: (-row[1], row[0]))
    if human_only and not ranked:
        raise ValueError('Human target labels are unavailable. Select all model targets.')
    targets = [
        dict(id=target, name=metadata.get(target, {}).get('name') or target,
             organism=metadata.get(target, {}).get('organism'), score=round(score, 6),
             source_url=f'https://www.ebi.ac.uk/chembl/explore/target/{target}')
        for target, score in ranked[:10]
    ]
    descriptors = compound.get('descriptors') or {}
    return dict(input_revision=case['revision'], indication=case['profile'].get('target_disease', ''),
                compound={key: compound.get(key) for key in ('name', 'smiles', 'inchikey', 'part_status', 'references')},
                properties={key: descriptors[key] for key in ('mw', 'logp', 'qed', 'tpsa') if key in descriptors},
                model='ChEMBL 36 multitask neural network', model_source=SOURCE, model_commit=COMMIT,
                human_only=human_only, ranked_target_count=len(ranked), model_target_count=len(labels),
                targets=targets, limitations=LIMITATIONS)

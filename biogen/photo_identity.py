"""Photo-first species identification, independent of the selected plant part."""
from pathlib import Path
from functools import lru_cache
import hashlib,json
import numpy as np
from PIL import Image,ImageOps
from .settings import MODELS
from .part_profiles import PART_TERMS,normalize_part,species_key
from . import image_guard,visual_encoder,identity_evidence
DIRECTORY=MODELS/'photo-identity'

def ready():return all((DIRECTORY/f).is_file() for f in ['head.npz','evaluation.json','species-parts.json'])

def metadata():return json.loads((DIRECTORY/'evaluation.json').read_text()) if ready() else None

def coverage():
    if not ready():return {}
    data=json.loads((DIRECTORY/'species-parts.json').read_text())
    audit_file=DIRECTORY/'species-name-audit.json'
    audit=json.loads(audit_file.read_text()) if audit_file.exists() else {}
    return {species:[p for p in parts if p in PART_TERMS] for species,parts in data.items() if any(p in PART_TERMS for p in parts) and audit.get(species,{}).get('exact_species_name_match',True)}

def supported_parts(species):return next((v for k,v in coverage().items() if species_key(k)==species_key(species)),[])

def status():
    m=metadata()
    if not m:return dict(ready=False,species_count=0)
    return dict(ready=True,model_version=m['model_version'],model_sha256=m['sha256']['head.npz'],species_count=len(coverage()),trained_label_count=len(m['labels']),species_parts=coverage(),test_accuracy=m['test_accuracy'],test_macro_f1=m['test_macro_f1'],test_images=m['split_counts']['test'],accuracy_target=.8,accuracy_target_met=m['test_accuracy']>=.8,scope=m['scope'])

@lru_cache(maxsize=1)
def resources():
    m=metadata();net,transform,backbone_hash=visual_encoder.load()
    if backbone_hash!=m['sha256']['backbone'] or hashlib.sha256((DIRECTORY/'head.npz').read_bytes()).hexdigest()!=m['sha256']['head.npz']:raise RuntimeError('Photo recognition model checksum verification failed.')
    with np.load(DIRECTORY/'head.npz',allow_pickle=False) as saved:h={k:saved[k].copy() for k in saved.files}
    return net,transform,h,m

def identify(path):
    import torch
    from .part_species import score_head
    screen=image_guard.inspect(path);net,transform,h,m=resources();reasons=list(screen['reasons']);predictions=[]
    if screen['usable']:
        with Image.open(path) as source:image=ImageOps.exif_transpose(source).convert('RGB')
        with torch.inference_mode():feature=net(transform(image).unsqueeze(0)).numpy()[0]
        p,distance=score_head(feature,h);order=np.argsort(-p);top=int(order[0])
        if p[top]<float(h['threshold']):reasons.append('The species score is below the validation-selected review threshold.')
        if distance>float(h['ood']):reasons.append('The photograph differs from the supported training examples.')
        evidence=m.get('validation_report',{}).get(m['labels'][top],{})
        if evidence.get('support',0)<5 or evidence.get('f1-score',0)<.8:reasons.append('Validation evidence for the leading species is limited; confirm its identity.')
        if not supported_parts(m['labels'][top]):reasons.append('The leading source label needs scientific-name confirmation; supported parts are withheld.')
        predictions=[dict(label=m['labels'][i],scientific_name=m['labels'][i],display_name=m['labels'][i],score=round(float(p[i]),5),requires_scientific_confirmation=not bool(supported_parts(m['labels'][i])),supported_parts=supported_parts(m['labels'][i])) for i in order[:3]]
    primary=predictions[0]['scientific_name'] if predictions and not reasons else None
    return dict(evidence_review=identity_evidence.review(predictions,''),photo_first=True,plant_part=None,predictions=predictions,identity_status='review_required' if reasons else 'species_suggestion',primary_suggestion=primary,review_reasons=reasons,image_scope='Whole specimen photograph; no plant part supplied',image_checks=screen,verification_status='researcher_confirmation_required',input_image_sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest(),supported_parts=supported_parts(primary) if primary else [],model=status(),limitation='A closed list of trained species is not universal recognition. Scores are model outputs, not proof of identity. Confirm the species and choose a supported visible part before Process 2.')

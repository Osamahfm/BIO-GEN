"""Species classifiers trained separately for each photographed plant part.

These heads never classify organ type, disease, chemistry, or specimen quality.
"""
from functools import lru_cache
import hashlib,json
from pathlib import Path
import numpy as np
from PIL import Image,ImageOps
from .settings import MODELS
from .part_profiles import normalize_part,PART_TERMS
from . import identity_evidence

DIRECTORY=MODELS/'part-species'

def location(part):
    part=normalize_part(part)
    if part not in PART_TERMS:raise ValueError('Choose a supported plant part.')
    return DIRECTORY/part.replace(' ','-')

def metadata(part):
    if normalize_part(part) not in PART_TERMS:return None
    folder=location(part);file=folder/'evaluation.json'
    if not file.is_file() or not (folder/'head.npz').is_file():return None
    return json.loads(file.read_text(encoding='utf-8'))

def ready(part):
    return metadata(part) is not None

def status():
    result={}
    for part in PART_TERMS:
        if part=='leaves' and metadata(part) is None:continue # General leaf model remains separately available.
        info=metadata(part)
        if info:
            result[part]=dict(ready=True,task=info['task'],species_count=len([name for name in info['labels'] if name not in info.get('out_of_scope_labels',[])]),labels=info['labels'],supported_labels=[name for name in info['labels'] if name not in info.get('out_of_scope_labels',[])],comparison_labels=info.get('out_of_scope_labels',[]),
                images=info['total_images'],split_counts=info['split_counts'],sources=info['sources'],
                test_macro_f1=info['test_macro_f1'],test_accuracy=info['test_accuracy'],scope=info['scope'],
                limitations=info['limitations'],model_sha256=info['sha256']['head.npz'])
        else:result[part]=dict(ready=False,task='plant_species_identification',species_count=0,labels=[],images=0,
            message='No species-labelled model trained for this part. Organ detection does not substitute for species training.')
    return result

@lru_cache(maxsize=2)
def backbone(kind="resnet18"):
    if kind=="dinov2-small":
        from .visual_encoder import load
        return load()
    import torch
    from torchvision import models,transforms
    torch.set_num_threads(4)
    net=models.resnet18(weights=None);net.fc=torch.nn.Identity()
    checkpoint=MODELS/'plant_model.pt'
    state=torch.load(checkpoint,map_location='cpu',weights_only=False)['state_dict']
    net.load_state_dict({k:v for k,v in state.items() if not k.startswith('fc.')});net.eval()
    process=transforms.Compose([transforms.ToTensor(),transforms.Normalize([.485,.456,.406],[.229,.224,.225])])
    return net,process,hashlib.sha256(checkpoint.read_bytes()).hexdigest()

@lru_cache(maxsize=12)
def resources(part,mtime):
    folder=location(part);info=metadata(part)
    if not info:raise ValueError('No trained species model is installed for this plant part.')
    net,process,backbone_hash=backbone(info.get('backbone_type','resnet18'))
    if backbone_hash!=info['sha256']['backbone'] or hashlib.sha256((folder/'head.npz').read_bytes()).hexdigest()!=info['sha256']['head.npz']:
        raise RuntimeError('The plant-part species model does not match its recorded checksums.')
    with np.load(folder/'head.npz',allow_pickle=False) as saved:head={key:saved[key].copy() for key in saved.files}
    return net,process,head,info

def identify(path,part,species_hint=''):
    import torch
    part=normalize_part(part);folder=location(part)
    net,process,h,info=resources(part,(folder/'head.npz').stat().st_mtime_ns)
    from . import image_guard
    screen=image_guard.inspect(path)
    with Image.open(path) as source:
        image=ImageOps.exif_transpose(source).convert('RGB')
        if info.get('backbone_type')!='dinov2-small':image=ImageOps.pad(image,(224,224),method=Image.Resampling.BILINEAR,color=(245,247,240))
    with torch.inference_mode():feature=net(process(image).unsqueeze(0)).numpy()[0]
    p,distance=score_head(feature,h);order=np.argsort(-p);top=int(order[0]);reasons=list(screen['reasons'])
    if p[top]<float(h['threshold']):reasons.append('The score does not meet the validation-selected review threshold.')
    if distance>float(h['ood']):reasons.append('This image differs from the training examples in feature space.')
    if info.get('validation_report',info['report'])[info['labels'][top]]['support']<5:reasons.append('The leading species has fewer than five validation images.')
    if info.get('validation_report',info['report'])[info['labels'][top]]['f1-score']<.75:reasons.append('Validation evidence for this species is currently weak.')
    if species_hint and species_hint.casefold() not in {name.casefold() for name in info['labels']}:
        reasons.append('The supplied species name is outside this model’s training list. These alternatives do not replace the supplied identity.')
    if info['labels'][top] in info.get('out_of_scope_labels',[]):reasons.append('The closest class is a comparison material, not the selected botanical part.')
    predictions=[dict(label=info['labels'][i],scientific_name=info['labels'][i],display_name=info['labels'][i],score=round(float(p[i]),5),requires_scientific_confirmation=False) for i in order[:3]] if screen['usable'] else []
    return dict(plant_part=part,predictions=predictions,model=dict(architecture=('DINOv2 + validated species head' if info.get('backbone_type')=='dinov2-small' else 'Frozen ResNet18 + part-specific trained species head'),ready=True),
        image_scope=f'Whole photograph · {part} species model',identification_method='Part-specific supervised species classifier + cited identity retrieval',
        identity_status='review_required' if reasons else 'part_model_suggestion',primary_suggestion=None if reasons else info['labels'][top],review_reasons=reasons,
        selected_leaf_id=None,detector_score=None,crop_views=[],evidence_review=identity_evidence.review(predictions,part),
        verification_status='researcher_confirmation_required',input_image_sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest(),
        part_model=dict(part=part,labels=info['labels'],images=info['total_images'],split_counts=info['split_counts'],sources=info['sources'],
                        test_accuracy=info['test_accuracy'],test_macro_f1=info['test_macro_f1'],scope=info['scope'],
                        sha256=info['sha256'],feature_distance=distance,accept_threshold=float(h['threshold']),score_method='Validation temperature scaling; not a botanical-authentication probability.'),
        limitation='Only the listed training species and conditions are supported. Unknown species may still receive confident scores; confirm identity independently.')


def score_head(feature,h):
    x=(feature-h['mean'])/h['std']
    if str(h.get('kind','linear'))=='rbf':
        kernel=np.exp(-float(h['gamma'])*((h['training_x']-x)**2).sum(1))
        logits=(kernel@h['dual_coef'])/float(h['temperature'])
    else:logits=(h['coef']@x+h['intercept'])/float(h['temperature'])
    p=np.exp(logits-logits.max());p/=p.sum()
    distance=float(((x[None,:]-h['centres'])**2).mean(-1).min())
    return p,distance

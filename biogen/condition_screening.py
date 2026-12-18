"""Species-scoped visual condition screening; never confirms whole-plant health."""
from functools import lru_cache
import hashlib,json
import numpy as np
from PIL import Image,ImageOps
from .settings import MODELS
from .part_profiles import normalize_part,species_key
from . import image_guard,visual_encoder,part_species,turmeric_quality
DIRECTORY=MODELS/'condition-screening'

def ready():return all((DIRECTORY/f).is_file() for f in ['head.npz','evaluation.json','conditions.json'])

def status():
    if not ready():return dict(ready=False,species_count=0,scope='Condition model training is incomplete.')
    m=json.loads((DIRECTORY/'evaluation.json').read_text());labels=json.loads((DIRECTORY/'conditions.json').read_text());species=sorted({r['species'] for r in labels.values()})
    return dict(ready=True,species_count=len(species),species=species,parts=['leaves'],test_accuracy=m['test_accuracy'],test_macro_f1=m['test_macro_f1'],test_images=m['split_counts']['test'],accuracy_target_met=m['test_accuracy']>=.8,classes=labels,scope='Leaf patterns for the named species only. Unknown does not mean healthy.')

@lru_cache(maxsize=1)
def resources():
    m=json.loads((DIRECTORY/'evaluation.json').read_text());net,transform,backbone_hash=visual_encoder.load()
    if backbone_hash!=m['sha256']['backbone'] or hashlib.sha256((DIRECTORY/'head.npz').read_bytes()).hexdigest()!=m['sha256']['head.npz']:raise RuntimeError('Condition model checksum verification failed.')
    with np.load(DIRECTORY/'head.npz',allow_pickle=False) as saved:h={k:saved[k].copy() for k in saved.files}
    return net,transform,h,m,json.loads((DIRECTORY/'conditions.json').read_text())

def screen(path,species,part,flags=()):
    part=normalize_part(part)
    result=dict(status='unknown',species=species,part=part,label=None,score=None,predictions=[],fully_healthy_confirmed=False,message='No validated condition model is available for this species and plant part. Complete visual review; disease status remains unknown.')
    check=image_guard.inspect(path)
    if not check['usable'] or any(f.get('code') in {'small_image','exposure','low_contrast'} for f in flags):
        return dict(result,message='The photo is unsuitable for condition screening. Use a clear, well-lit specimen photograph.')
    if part!='leaves':return result
    if species_key(species)=='curcuma longa':
        pattern=turmeric_quality.predict(path,species,part)
        if not pattern or pattern['status']!='pattern_suggested':
            return dict(result,message='The turmeric leaf-pattern model is uncertain; condition remains unknown.')
        m=json.loads((MODELS/'turmeric-quality/evaluation.json').read_text());report=m['test_classification_report'];leaf_labels=['Dry Leaf','Healthy Leaf','Leaf Blotch'];n=sum(report[k]['support'] for k in leaf_labels);correct=sum(report[k]['recall']*report[k]['support'] for k in leaf_labels)
        healthy=pattern['label']=='Healthy Leaf';label='Healthy-looking leaf' if healthy else 'Leaf blotch pattern' if pattern['label']=='Leaf Blotch' else 'Leaf drying pattern'
        return dict(result,status='healthy_appearance' if healthy else 'disease_suspected',label=label,score=pattern['predictions'][0]['score'],predictions=pattern['predictions'],evaluation=dict(accuracy=correct/n,macro_f1=sum(report[k]['f1-score'] for k in leaf_labels)/3,test_images=int(n)),source=pattern['source'],scope='Curcuma longa leaves: dry, healthy-looking and leaf-blotch patterns. Internal grouped source evaluation only.',message='The photo resembles healthy turmeric leaf examples; this does not establish full plant health.' if healthy else 'The photo resembles this turmeric leaf pattern. Expert review is needed to establish its cause.')
    if not ready():return result
    import torch
    net,transform,h,m,conditions=resources();supported={species_key(v['species']) for v in conditions.values()}
    if species_key(species) not in supported:return result
    evidence=dict(accuracy=m['test_accuracy'],macro_f1=m['test_macro_f1'],test_images=m['split_counts']['test'])
    result.update(model_version=m['model_version'],model_sha256=m['sha256']['head.npz'],evaluation=evidence,source='https://doi.org/10.17632/ncg7kk3gwx.1',scope='Three medicinal species, twelve healthy/disease/symptom classes; single-source grouped internal evaluation, not independent field diagnosis.')
    if m['test_accuracy']<.8:return dict(result,message='The trained model has not met the 80% internal accuracy target. Its condition prediction is withheld.')
    with Image.open(path) as source:image=ImageOps.exif_transpose(source).convert('RGB')
    with torch.inference_mode():feature=net(transform(image).unsqueeze(0)).numpy()[0]
    p,distance=part_species.score_head(feature,h);order=np.argsort(-p);top=int(order[0]);label=m['labels'][top];entry=conditions[label];validation=m.get('validation_report',{}).get(label,{})
    result['predictions']=[dict(label=conditions[m['labels'][j]]['display_name'],score=round(float(p[j]),5)) for j in order if species_key(conditions[m['labels'][j]]['species'])==species_key(species)]
    if species_key(entry['species'])!=species_key(species) or p[top]<max(.8,float(h['threshold'])) or distance>float(h['ood']) or validation.get('f1-score',0)<.8:
        return dict(result,message='The visual model is uncertain, outside its supported appearance, or disagrees with the saved species. This does not establish a healthy plant.')
    healthy=entry['condition']=='Healthy'
    return dict(result,status='healthy_appearance' if healthy else 'disease_suspected',label=entry['display_name'],score=round(float(p[top]),5),message='The leaf resembles healthy examples in the training data. Hidden disease and other plant parts have not been assessed.' if healthy else 'The photograph resembles this labelled disease or symptom pattern. Confirm the cause with a plant specialist; yellowing and spots may have several causes.')

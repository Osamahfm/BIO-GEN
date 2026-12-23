"""Dataset-trained organ resemblance check; never botanical authentication."""
from functools import lru_cache
import hashlib,json
import numpy as np
from PIL import Image
from .settings import MODELS
from .part_profiles import PART_TERMS,require_part

DIRECTORY=MODELS/'organ-check'


def ready():
    return (DIRECTORY/'head.npz').is_file() and (DIRECTORY/'evaluation.json').is_file()


@lru_cache(maxsize=1)
def resources():
    import torch
    from torchvision import models,transforms
    info=json.loads((DIRECTORY/'evaluation.json').read_text())
    for path,expected in [(DIRECTORY/'head.npz',info['sha256']['head.npz']),(MODELS/'plant_model.pt',info['sha256']['backbone'])]:
        if hashlib.sha256(path.read_bytes()).hexdigest()!=expected:raise RuntimeError('Organ-check model checksum verification failed.')
    net=models.resnet18(weights=None);net.fc=torch.nn.Identity()
    state=torch.load(MODELS/'plant_model.pt',map_location='cpu',weights_only=False)['state_dict'];net.load_state_dict({k:v for k,v in state.items() if not k.startswith('fc.')});net.eval()
    process=transforms.Compose([transforms.Resize((224,224)),transforms.ToTensor(),transforms.Normalize([.485,.456,.406],[.229,.224,.225])])
    with np.load(DIRECTORY/'head.npz',allow_pickle=False) as data:head={k:data[k].copy() for k in data.files}
    return net,process,head,info


def check_images(images,requested):
    requested=require_part(requested)
    if not images or not ready():return [None]*len(images)
    import torch
    net,process,h,info=resources();results=[]
    for start in range(0,len(images),16):
        batch=torch.stack([process(im.convert('RGB')) for im in images[start:start+16]])
        with torch.inference_mode():features=net(batch).numpy()
        for feature in features:
            x=(feature-h['mean'])/h['std'];logits=(h['coef']@x+h['intercept'])/float(h['temperature']);p=np.exp(logits-logits.max());p=p/p.sum();i=int(p.argmax());label=info['labels'][i]
            distance=float(((x[None,:]-h['centres'])**2).mean(-1).min());evidence=info['report'][label]
            enough=bool(evidence['f1-score']>=.75 and evidence['support']>=10)
            accepted=bool(p[i]>=.8 and distance<=float(h['ood']) and enough and label in PART_TERMS)
            results.append(dict(status='match' if accepted and label==requested else 'mismatch' if accepted else 'uncertain',
                model_sha256=info['sha256']['head.npz'], requested_part=requested,suggested_part=label if accepted else None,
                score=round(float(p[i]),5),feature_distance=round(distance,4),
                predictions=[dict(part=info['labels'][j],score=round(float(p[j]),5)) for j in [k for k in np.argsort(-p) if info['labels'][k] in PART_TERMS][:3]],
                model='Advisory organ check · ResNet18 features',scope='Advisory resemblance for the six supported plant parts; not specimen authentication.',limitations=info['limitations']))
    return results

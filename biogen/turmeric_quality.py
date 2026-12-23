"""Bounded turmeric visual-pattern predictions, kept separate from specimen measurements."""
from functools import lru_cache
import hashlib,json
from pathlib import Path
import numpy as np
from PIL import Image,ImageOps
from .settings import MODELS

DIRECTORY=MODELS/'turmeric-quality'

@lru_cache(maxsize=1)
def resources():
    import torch
    from torchvision import models,transforms
    info=json.loads((DIRECTORY/'evaluation.json').read_text())
    for path,expected in [(DIRECTORY/'head.npz',info['sha256']['head.npz']),(MODELS/'plant_model.pt',info['sha256']['backbone'])]:
        if hashlib.sha256(path.read_bytes()).hexdigest()!=expected:raise RuntimeError('Turmeric model checksum verification failed.')
    net=models.resnet18(weights=None);net.fc=torch.nn.Identity()
    state=torch.load(MODELS/'plant_model.pt',map_location='cpu',weights_only=False)['state_dict']
    net.load_state_dict({k:v for k,v in state.items() if not k.startswith('fc.')});net.eval()
    process=transforms.Compose([transforms.Resize(256),transforms.CenterCrop(224),transforms.ToTensor(),transforms.Normalize([.485,.456,.406],[.229,.224,.225])])
    with np.load(DIRECTORY/'head.npz',allow_pickle=False) as data:head={key:data[key].copy() for key in data.files}
    return net,process,head,info


def predict(path,species,part):
    if ' '.join(species.casefold().split())!='curcuma longa' or part != 'leaves':
        return None
    if not (DIRECTORY/'evaluation.json').is_file():return None
    import torch
    net,process,h,info=resources()
    if not info['enabled']:return None
    with Image.open(path) as source:image=ImageOps.exif_transpose(source).convert('RGB')
    with torch.inference_mode():features=net(process(image).unsqueeze(0)).numpy()[0]
    x=(features-h['mean'])/h['std'];logits=(h['coef']@x+h['intercept'])/float(h['temperature']);p=np.exp(logits-logits.max());p=p/p.sum()
    i=int(p.argmax());label=info['labels'][i]
    in_part=(i<3)==(part=='leaves')
    threshold=max(.8,float(h['threshold']))
    accepted=bool(p[i]>=threshold and in_part)
    return dict(model='Turmeric visual patterns · ResNet18 features + calibrated classifier',scope='Curcuma longa leaves only; whole-photo input',
        model_sha256=info['sha256']['head.npz'], status='pattern_suggested' if accepted else 'review_required',label=label if accepted else None,
        reason=None if accepted else 'The visual pattern is uncertain or does not match the selected plant part.',
        predictions=[dict(label=info['labels'][j],score=round(float(p[j]),5)) for j in np.argsort(-p) if j < 3],
        source=info['source'],dataset_images=info['total_images'],test_images=info['split_counts']['test'],
        test_macro_f1=info['test_macro_f1'],test_accuracy=info['test_accuracy'],
        limitations=info['limitations']+['A dataset pattern is not confirmation of a disease, chemical purity, potency or safety.'])

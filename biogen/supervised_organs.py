"""Supervised plant-organ segmentation, with explicit background and competing organs."""
from functools import lru_cache
import hashlib
import json
from threading import Lock
import numpy as np
from PIL import Image
from .settings import MODELS

DIRECTORY = MODELS / 'plant-organs'
PART_IDS = {'fruit': 1, 'leaves': 2, 'flower': 3}
LOCK = Lock()


def ready():
    return all((DIRECTORY/name).is_file() for name in ('config.json','model.safetensors','provenance.json'))


@lru_cache(maxsize=1)
def load():
    import torch
    from transformers import UperNetForSemanticSegmentation
    provenance=json.loads((DIRECTORY/'provenance.json').read_text(encoding='utf-8'))
    for name,expected in provenance['sha256'].items():
        digest=hashlib.sha256()
        with (DIRECTORY/name).open('rb') as f:
            for block in iter(lambda:f.read(4*1024*1024),b''):digest.update(block)
        if digest.hexdigest()!=expected:raise RuntimeError('Supervised plant-organ assets failed checksum verification.')
    torch.set_num_threads(4)
    model=UperNetForSemanticSegmentation.from_pretrained(str(DIRECTORY),local_files_only=True).eval()
    if model.config.id2label != {0:'void',1:'Fruit',2:'Leaf',3:'Flower',4:'Stem'}:
        raise RuntimeError('Unexpected plant-organ label mapping.')
    return model


def segment(image):
    import torch
    from torchvision.transforms import functional as F
    pixels=F.pil_to_tensor(image.resize((512,512),Image.Resampling.BILINEAR)).float()/255
    pixels=F.normalize(pixels,[.485,.456,.406],[.229,.224,.225]).unsqueeze(0)
    with LOCK,torch.inference_mode():
        logits=load()(pixel_values=pixels).logits
        logits=torch.nn.functional.interpolate(logits,size=(image.height,image.width),mode='bilinear',align_corners=False)
        probabilities=logits.softmax(1)[0]
        labels=probabilities.argmax(0)
        return labels.cpu().numpy().astype('uint8'),probabilities.cpu().numpy()


def regions(image,part,threshold=.25):
    import cv2
    labels,probabilities=segment(image)
    target=PART_IDS[part]
    binary=((labels==target) & (probabilities[target]>=max(.5,threshold))).astype('uint8')
    count,components,stats,_=cv2.connectedComponentsWithStats(binary,8)
    rows=[]
    for i in range(1,count):
        area=int(stats[i,cv2.CC_STAT_AREA])
        if area<64:continue
        mask=np.where(components==i,255,0).astype('uint8')
        x,y,w,h=stats[i,:4]
        score=float(probabilities[target][mask>0].mean())
        rows.append((area,mask,score,(int(x),int(y),int(x+w),int(y+h))))
    return sorted(rows,key=lambda r:-r[0])[:50]

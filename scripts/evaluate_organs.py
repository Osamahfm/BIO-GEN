"""Evaluate the supervised model against the old forced-prompt baseline on labeled masks."""
from pathlib import Path
import json,time
import numpy as np
from PIL import Image
import torch,cv2
from biogen import supervised_organs,vision
ROOT=Path.cwd();DATA=ROOT/'data/training/plant-parts-v1/farmai-audit';manifest=json.loads((DATA/'manifest.json').read_text());parts={'fruit':1,'leaves':2,'flower':3,'stem':4}
scores={engine:{part:dict(tp=0,fp=0,fn=0,positive_images=0) for part in parts} for engine in ['supervised','prompt_baseline']}
started=time.time()
for idx,row in enumerate(manifest['samples']):
 image=Image.open(DATA/row['image']).convert('RGB');gt=np.array(Image.open(DATA/row['mask']))
 labels,probs=supervised_organs.segment(image)
 for part,target in parts.items():
  masks={'supervised':(labels==target)&(probs[target]>=.5)}
  if part!='leaves':
   with vision.MODEL_LOCK:
    model=vision.part_model()
    with np.load(vision.PART_EMBEDDINGS,allow_pickle=False) as embeddings:
     k=vision.PART_PROMPTS[part];model.set_classes([str(embeddings['names'][k])],torch.from_numpy(embeddings['embeddings'][:,k:k+1].copy()))
    result=model.predict(np.asarray(image)[:,:,::-1],imgsz=640,conf=.25,device='cpu',max_det=50,verbose=False,save=False)[0]
   mask=np.zeros(gt.shape,dtype='uint8')
   if result.masks is not None:
    for polygon in result.masks.xy:cv2.fillPoly(mask,[np.rint(polygon).astype('int32')],1)
   masks['prompt_baseline']=mask>0
  for engine,pred in masks.items():
   target_mask=gt==target;s=scores[engine][part]
   s['tp']+=int((pred&target_mask).sum());s['fp']+=int((pred&~target_mask).sum());s['fn']+=int((~pred&target_mask).sum());s['positive_images']+=int(target_mask.sum()>=128)
 print('Evaluated',idx+1,'/',len(manifest['samples']),flush=True)
for engine,part_scores in scores.items():
 for part,s in part_scores.items():
  tp,fp,fn=s['tp'],s['fp'],s['fn'];s.update(iou=tp/(tp+fp+fn) if tp+fp+fn else None,pixel_precision=tp/(tp+fp) if tp+fp else None,pixel_recall=tp/(tp+fn) if tp+fn else None)
report=dict(dataset=manifest['source'],license=manifest['license'],images=len(manifest['samples']),split='Upstream validation subset; not independent BIO-GEN field test',selection='Deterministic sample plus available class coverage; sample manifest retained',scores=scores,seconds=round(time.time()-started),limitations=['The model author used this dataset during model development; results are an audit, not an independent accuracy estimate.','Flower performance is unmeasured when there are no positive flower masks.','Natural medicinal specimens outside the dataset need new labeled evaluation.'])
path=ROOT/'models/plant-organs/evaluation.json';path.write_text(json.dumps(report,indent=2));print(json.dumps(scores),flush=True)

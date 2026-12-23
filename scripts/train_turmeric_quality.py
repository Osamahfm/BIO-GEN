"""Train a bounded turmeric visual-pattern classifier with grouped holdouts and calibration."""
from pathlib import Path
import io,json,hashlib,collections
import numpy as np,polars as pl,cv2,torch
from PIL import Image
from torchvision import models,transforms
from sklearn.model_selection import GroupShuffleSplit
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report,confusion_matrix,f1_score,accuracy_score
from scipy.optimize import minimize_scalar
from scipy.special import softmax
ROOT=Path.cwd();DATA=ROOT/'data/training/plant-parts-v1';OUT=ROOT/'models/turmeric-quality';OUT.mkdir(parents=True,exist_ok=True)
torch.set_num_threads(4)
source=DATA/'turmeric-raw.parquet';rows=pl.read_parquet(source).to_dicts()
labels=['Dry Leaf','Healthy Leaf','Leaf Blotch','Rhizome Disease Root','Rhizome Healthy Root']
parent=list(range(len(rows)))
def find(i):
 while parent[i]!=i:parent[i]=parent[parent[i]];i=parent[i]
 return i
hashes=[];manifest=[]
for i,row in enumerate(rows):
 image=Image.open(io.BytesIO(row['image']['bytes'])).convert('RGB')
 small=np.asarray(image.resize((32,32)).convert('L'),dtype=np.float32);d=cv2.dct(small)[:8,:8];bits=d>np.median(d[1:]);h=sum(int(b)<<k for k,b in enumerate(bits.flatten()))
 hashes.append(h)
 for j,previous in enumerate(hashes[:-1]):
  if (h^previous).bit_count()<=6:parent[find(i)]=find(j)
 manifest.append(dict(index=i,file=row['image']['path'],label=labels[row['label']],sha256=hashlib.sha256(row['image']['bytes']).hexdigest()))
groups=np.array([find(i) for i in range(len(rows))]);y=np.array([r['label'] for r in rows])
trainval,test=next(GroupShuffleSplit(n_splits=1,test_size=.15,random_state=20261208).split(y,groups=groups))
tr,va=next(GroupShuffleSplit(n_splits=1,test_size=.17647,random_state=20261209).split(y[trainval],groups=groups[trainval]));train,val=trainval[tr],trainval[va]
for name,indices in [('train',train),('validation',val),('test',test)]:
 assert len(set(y[indices]))==5,(name,collections.Counter(y[indices]));print(name,len(indices),'groups',len(set(groups[indices])),flush=True)
 for i in indices:manifest[i].update(split=name,group=int(groups[i]))
assert not set(groups[train])&set(groups[val]) and not set(groups[train])&set(groups[test]) and not set(groups[val])&set(groups[test])
# Restore the original evaluation partitions without fitting or replacing the model.
import sys
if '--splits-only' in sys.argv:
 report=json.loads((OUT/'evaluation.json').read_text())
 counts=collections.Counter(row['split'] for row in manifest)
 if dict(counts)!=report['split_counts']:
  raise ValueError(f"Partition sizes differ from the saved model: {counts}")
 if len(set(groups))!=report['groups'] or hashlib.sha256(source.read_bytes()).hexdigest()!=report['sha256']['dataset']:
  raise ValueError('Turmeric dataset or perceptual groups differ from the saved model.')
 (DATA/'turmeric-splits.json').write_text(json.dumps(manifest,indent=2))
 print('Verified split counts against the saved evaluation. Model unchanged.')
 raise SystemExit(0)

backbone=models.resnet18(weights=None);state=torch.load(ROOT/'models/plant_model.pt',map_location='cpu',weights_only=False)['state_dict'];backbone.fc=torch.nn.Identity();backbone.load_state_dict({k:v for k,v in state.items() if not k.startswith('fc.')},strict=True);backbone.eval()
preprocess=transforms.Compose([transforms.Resize(256),transforms.CenterCrop(224),transforms.ToTensor(),transforms.Normalize([.485,.456,.406],[.229,.224,.225])])
features=[]
with torch.inference_mode():
 for begin in range(0,len(rows),24):
  batch=torch.stack([preprocess(Image.open(io.BytesIO(row['image']['bytes'])).convert('RGB')) for row in rows[begin:begin+24]])
  features.append(backbone(batch).numpy())
  if begin%240==0:print('Feature extraction',begin,'/',len(rows),flush=True)
x=np.concatenate(features);mean=x[train].mean(0);std=x[train].std(0).clip(.05);x=(x-mean)/std
choices=[]
for c in [.01,.1,1,10]:
 m=LogisticRegression(C=c,max_iter=1500,class_weight='balanced',random_state=20261208).fit(x[train],y[train]);score=f1_score(y[val],m.predict(x[val]),average='macro');choices.append((score,c,m))
score,c,model=max(choices,key=lambda t:(t[0],-t[1]));val_logits=model.decision_function(x[val]);
def nll(t):
 p=softmax(val_logits/t,axis=1);return float(-np.log(p[np.arange(len(val)),y[val]].clip(1e-12)).mean())
temperature=float(minimize_scalar(nll,bounds=(.3,5),method='bounded').x)
vp=softmax(val_logits/temperature,axis=1);vc=vp.max(1);vpred=vp.argmax(1)
threshold=1.01
for t in np.arange(.5,1,.01):
 keep=vc>=t
 if keep.sum()>=30 and (vpred[keep]==y[val][keep]).mean()>=.95:threshold=round(float(t),2);break
p=softmax(model.decision_function(x[test])/temperature,axis=1);pred=p.argmax(1);accepted=p.max(1)>=threshold
metrics=dict(source='https://huggingface.co/datasets/Project-AgML/turmeric_disease_classification',source_doi='10.17632/g46dvrcvwn.2',license='CC-BY-4.0',scope='Turmeric only; image-level visual patterns, not chemical or microbiological quality',labels=labels,total_images=len(rows),split_counts={name:len(idx) for name,idx in [('train',train),('validation',val),('test',test)]},groups=len(set(groups)),split_method='GroupShuffleSplit on connected perceptual-hash groups (Hamming distance <= 6); physical specimen IDs unavailable',group_overlap=0,chosen_C=c,validation_macro_f1=score,temperature=temperature,accept_threshold=threshold,test_accuracy=float(accuracy_score(y[test],pred)),test_macro_f1=float(f1_score(y[test],pred,average='macro')),test_confusion_matrix=confusion_matrix(y[test],pred,labels=range(5)).tolist(),test_classification_report=classification_report(y[test],pred,labels=range(5),target_names=labels,output_dict=True,zero_division=0),test_selective_count=int(accepted.sum()),test_selective_accuracy=float((pred[accepted]==y[test][accepted]).mean()) if accepted.any() else None,limitations=['Single-source internal grouped evaluation; not an independent BIO-GEN field evaluation.','Perceptual grouping reduces duplicate leakage but cannot establish physical plant separation.','Species must be confirmed as Curcuma longa; other species are unsupported.','Scores are temperature-scaled on validation, and unfamiliar photos may still receive confident predictions.'])
metrics['enabled']=bool(metrics['test_macro_f1']>=.75 and accepted.sum()>=30 and metrics['test_selective_accuracy']>=.9)
np.savez_compressed(OUT/'head.npz',mean=mean,std=std,coef=model.coef_,intercept=model.intercept_,temperature=temperature,threshold=threshold)
# Store only the bounded head; existing versioned backbone is pinned by hash.
metrics['sha256']={'head.npz':hashlib.sha256((OUT/'head.npz').read_bytes()).hexdigest(),'backbone':hashlib.sha256((ROOT/'models/plant_model.pt').read_bytes()).hexdigest(),'dataset':hashlib.sha256(source.read_bytes()).hexdigest()}
(OUT/'evaluation.json').write_text(json.dumps(metrics,indent=2));(DATA/'turmeric-splits.json').write_text(json.dumps(manifest,indent=2))
print(json.dumps({k:metrics[k] for k in ['test_accuracy','test_macro_f1','test_selective_count','test_selective_accuracy','enabled','accept_threshold']}),flush=True)

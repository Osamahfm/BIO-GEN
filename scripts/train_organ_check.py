"""Train an advisory organ classifier from annotated crops and image-level datasets."""
from pathlib import Path
import io,json,hashlib,collections,xml.etree.ElementTree as ET
import cv2,numpy as np,torch,polars as pl
from PIL import Image
from torchvision import models,transforms
from sklearn.model_selection import GroupShuffleSplit
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report,confusion_matrix,f1_score
from scipy.optimize import minimize_scalar
from scipy.special import softmax
ROOT=Path.cwd();DATA=ROOT/'data/training/plant-parts-v1';CACHE=DATA/'organ-crops';CACHE.mkdir(exist_ok=True)
OUT=ROOT/'models/organ-check';OUT.mkdir(parents=True,exist_ok=True)
labels=['leaves','root','bark','seed','flower','fruit','stem','rhizome'];mapping={'leaf':'leaves',**{x:x for x in labels}}
samples=[];totals=collections.Counter()
for index,xml in enumerate(sorted((DATA/'herbarium/Annotations').glob('*.xml'))):
 tree=ET.parse(xml);jpg=xml.with_suffix('.jpg')
 if not jpg.is_file():continue
 with Image.open(jpg) as source:
  source.draft('RGB',(1200,1200));im=source.convert('RGB')
  ow=int(tree.findtext('size/width'));oh=int(tree.findtext('size/height'))
  per_image=collections.Counter()
  for n,obj in enumerate(tree.findall('object')):
   part=mapping.get(obj.findtext('name'))
   if part not in labels or totals[part]>=400 or per_image[part]>=6:continue
   box=[float(obj.findtext('bndbox/'+key)) for key in ['xmin','ymin','xmax','ymax']]
   box=[max(0,min(dim,int(v*dim/orig))) for v,dim,orig in zip(box,[im.width,im.height]*2,[ow,oh]*2)]
   if box[2]-box[0]<6 or box[3]-box[1]<6:continue
   name=f'herb-{xml.stem}-{n}.jpg';crop=im.crop(box);crop.thumbnail((256,256));crop.save(CACHE/name,quality=93)
   samples.append(dict(image=name,label=part,group='herb-'+xml.stem,source='PANGAEA manual annotation',source_file=jpg.name,source_box=box));totals[part]+=1;per_image[part]+=1
 if index%50==0:print('Annotated scans cropped',index,flush=True)
for i,jpg in enumerate(sorted((DATA/'bark').rglob('*.jpg'))):
 name=f'bark-{i}.jpg'
 with Image.open(jpg) as source:im=source.convert('RGB');im.thumbnail((256,256));im.save(CACHE/name,quality=93)
 samples.append(dict(image=name,label='bark',group='bark-tree-'+jpg.name.split('_')[0],source='BarkNet PID subset',source_file=jpg.name));totals['bark']+=1
# Original turmeric images only. Existing near-duplicate groups are reused.
rows=pl.read_parquet(DATA/'turmeric-raw.parquet').to_dicts();splitdata=json.loads((DATA/'turmeric-splits.json').read_text())
for i,row in enumerate(rows):
 part='leaves' if row['label']<3 else 'rhizome'
 if part=='leaves':continue # avoid dominating herbarium leaf coverage with one species
 name=f'turmeric-{i}.jpg';im=Image.open(io.BytesIO(row['image']['bytes'])).convert('RGB');im.thumbnail((256,256));im.save(CACHE/name,quality=93)
 samples.append(dict(image=name,label=part,group='turmeric-'+str(splitdata[i]['group']),source='Turmeric raw image labels',source_file=row['image']['path']));totals[part]+=1
print('Advisory organ training counts',dict(totals),flush=True)
y=np.array([labels.index(r['label']) for r in samples]);groups=np.array([r['group'] for r in samples])
trainval,test=next(GroupShuffleSplit(n_splits=1,test_size=.2,random_state=20261208).split(y,groups=groups));tr,va=next(GroupShuffleSplit(n_splits=1,test_size=.2,random_state=20261209).split(y[trainval],groups=groups[trainval]));train,val=trainval[tr],trainval[va]
# Reserve rare-class source groups deterministically for coverage, without splitting a source group.
assignment={groups[i]:name for name,indices in [('train',train),('validation',val),('test',test)] for i in indices}
for part in ['bark','seed']:
    part_groups=sorted(set(groups[y==labels.index(part)]))
    if len(part_groups)>=3:
        for group,name in zip(part_groups[:3],['train','validation','test']):assignment[group]=name
train=np.array([i for i,g in enumerate(groups) if assignment[g]=='train']);val=np.array([i for i,g in enumerate(groups) if assignment[g]=='validation']);test=np.array([i for i,g in enumerate(groups) if assignment[g]=='test'])
assert len(set(y[train]))==len(labels)
for name,indices in [('train',train),('validation',val),('test',test)]:
 print(name,len(indices),collections.Counter(labels[i] for i in y[indices]),flush=True)
 for i in indices:samples[i]['split']=name
assert not set(groups[train])&set(groups[test]) and not set(groups[val])&set(groups[test])
# Restore the original evaluation partitions without fitting or replacing the model.
import sys
if '--splits-only' in sys.argv:
 report=json.loads((OUT/'evaluation.json').read_text())
 counts=collections.Counter(row['split'] for row in samples)
 if dict(counts)!=report['split_counts']:
  raise ValueError(f"Partition sizes differ from the saved model: {counts}")
 if dict(totals)!=report['counts']:
  raise ValueError('Source class counts differ from the saved organ model.')
 (DATA/'organ-crop-splits.json').write_text(json.dumps(samples,indent=2))
 print('Verified split counts against the saved evaluation. Model unchanged.')
 raise SystemExit(0)

torch.set_num_threads(4);net=models.resnet18(weights=None);net.fc=torch.nn.Identity();state=torch.load(ROOT/'models/plant_model.pt',map_location='cpu',weights_only=False)['state_dict'];net.load_state_dict({k:v for k,v in state.items() if not k.startswith('fc.')});net.eval()
process=transforms.Compose([transforms.Resize((224,224)),transforms.ToTensor(),transforms.Normalize([.485,.456,.406],[.229,.224,.225])]);features=[]
with torch.inference_mode():
 for begin in range(0,len(samples),32):
  batch=torch.stack([process(Image.open(CACHE/r['image']).convert('RGB')) for r in samples[begin:begin+32]]);features.append(net(batch).numpy())
  if begin%320==0:print('Organ features',begin,'/',len(samples),flush=True)
x=np.concatenate(features);mean=x[train].mean(0);std=x[train].std(0).clip(.05);x=(x-mean)/std
choices=[]
for c in [.01,.1,1]:
 model=LogisticRegression(C=c,max_iter=1500,class_weight='balanced',random_state=20261208).fit(x[train],y[train]);score=f1_score(y[val],model.predict(x[val]),average='macro');choices.append((score,c,model))
score,c,model=max(choices,key=lambda r:(r[0],-r[1]));vl=model.decision_function(x[val]);temperature=float(minimize_scalar(lambda t:float(-np.log(softmax(vl/t,axis=1)[np.arange(len(val)),y[val]].clip(1e-12)).mean()),bounds=(.3,5),method='bounded').x)
p=softmax(model.decision_function(x[test])/temperature,axis=1);pred=p.argmax(1);report=classification_report(y[test],pred,labels=range(len(labels)),target_names=labels,output_dict=True,zero_division=0)
centres=np.stack([x[train][y[train]==i].mean(0) for i in range(len(labels))]);vd=((x[val,None,:]-centres[None,:,:])**2).mean(-1).min(1);ood=float(np.quantile(vd,.975))
np.savez_compressed(OUT/'head.npz',mean=mean,std=std,coef=model.coef_,intercept=model.intercept_,temperature=temperature,centres=centres,ood=ood)
metrics=dict(labels=labels,counts=totals,total_crops=len(samples),chosen_C=c,split_counts={'train':len(train),'validation':len(val),'test':len(test)},split_method='Disjoint source scans, bark tree IDs, turmeric perceptual-hash groups',group_overlap=0,test_macro_f1=float(f1_score(y[test],pred,average='macro')),report=report,confusion_matrix=confusion_matrix(y[test],pred,labels=range(len(labels))).tolist(),scope='Advisory organ resemblance only. Roots/seeds/flowers/fruit/stems are primarily dried herbarium crops; bark is limited to three tree-species subsets; rhizomes are turmeric only.',limitations=['Not validated on arbitrary internet photos or all medicinal species.','Box crops can include neighboring organs.','Only nine source scans contain seed annotations.','Source-specific appearance can simplify classification; external field evaluation is still needed.'],sha256={'head.npz':hashlib.sha256((OUT/'head.npz').read_bytes()).hexdigest(),'backbone':hashlib.sha256((ROOT/'models/plant_model.pt').read_bytes()).hexdigest()})
(OUT/'evaluation.json').write_text(json.dumps(metrics,indent=2));(DATA/'organ-crop-splits.json').write_text(json.dumps(samples,indent=2))
print('Organ macro F1',metrics['test_macro_f1'],json.dumps({k:round(report[k]['f1-score'],3) for k in labels}),flush=True)

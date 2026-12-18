"""Train bounded species heads using real part-labelled images and grouped holdouts.

Input: JSON records with path, part, species, group, source, source_url, license.
Head hyperparameters and temperature use validation only. Test remains held out.
"""
import argparse,collections,hashlib,json,sys,random
from pathlib import Path
import numpy as np
import torch
from PIL import Image,ImageOps
from torchvision import models,transforms
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report,confusion_matrix,accuracy_score,f1_score
from scipy.optimize import minimize_scalar
from scipy.special import softmax

def prepare_image(image):
    return ImageOps.pad(ImageOps.exif_transpose(image).convert('RGB'),(224,224),method=Image.Resampling.BILINEAR,color=(245,247,240))

def train(args):
    torch.set_num_threads(4)
    records=json.loads(args.manifest.read_text(encoding='utf-8'))
    net=models.resnet18(weights=None);net.fc=torch.nn.Identity()
    state=torch.load(args.project/'models/plant_model.pt',map_location='cpu',weights_only=False)['state_dict']
    net.load_state_dict({k:v for k,v in state.items() if not k.startswith('fc.')});net.eval()
    process=transforms.Compose([transforms.ToTensor(),transforms.Normalize([.485,.456,.406],[.229,.224,.225])])
    for part in sorted(set(row['part'] for row in records)):
        rows=[dict(row) for row in records if row['part']==part]
        by_species=collections.defaultdict(list)
        for row in rows:by_species[row['species']].append(row)
        eligible={name:group for name,group in by_species.items() if len(group)>=12 and len({r['group'] for r in group})>=3}
        if len(eligible)<2:
            print(part,': insufficient independently grouped species; no fake one-class model.',flush=True);continue
        rows=[r for r in rows if r['species'] in eligible];labels=sorted(eligible)
        for label,group_rows in sorted(eligible.items()):
            groups=sorted({r['group'] for r in group_rows});random.Random(20261209).shuffle(groups)
            n=max(1,int(len(groups)*.2));assignment={g:'test' if i<n else 'validation' if i<2*n else 'train' for i,g in enumerate(groups)}
            for row in group_rows:row['split']=assignment[row['group']]
        # Recreate rows from the same dictionaries that received assignments.
        rows=[r for label in labels for r in eligible[label]]
        splits={name:np.array([i for i,r in enumerate(rows) if r['split']==name]) for name in ['train','validation','test']}
        groups={name:{rows[i]['group'] for i in idx} for name,idx in splits.items()}
        assert not groups['train']&groups['validation'] and not groups['train']&groups['test'] and not groups['validation']&groups['test']
        y=np.array([labels.index(r['species']) for r in rows]);features=[]
        for name,idx in splits.items():assert set(y[idx])==set(range(len(labels))),(part,name,'missing class')
        print(part,'training images',len(rows),'species',len(labels),'splits',{k:len(v) for k,v in splits.items()},flush=True)
        with torch.inference_mode():
            for begin in range(0,len(rows),32):
                images=[]
                for row in rows[begin:begin+32]:
                    with Image.open(row['path']) as im:images.append(process(prepare_image(im)))
                features.append(net(torch.stack(images)).numpy())
                if begin%320==0:print(part,'features',begin,'/',len(rows),flush=True)
        x=np.concatenate(features);tr,va,te=(splits[k] for k in ['train','validation','test'])
        mean=x[tr].mean(0);std=x[tr].std(0).clip(.05);x=(x-mean)/std
        choices=[]
        for c in [.01,.1,1.]:
            model=LogisticRegression(C=c,max_iter=2000,class_weight='balanced',random_state=20261209).fit(x[tr],y[tr])
            choices.append((float(f1_score(y[va],model.predict(x[va]),average='macro')),c,model))
        val_f1,c,model=max(choices,key=lambda r:(r[0],-r[1]))
        coef,intercept=model.coef_,model.intercept_
        if len(labels)==2:coef=np.concatenate([np.zeros_like(coef),coef]);intercept=np.concatenate([np.zeros_like(intercept),intercept])
        vl=x[va]@coef.T+intercept
        temperature=float(minimize_scalar(lambda t:float(-np.log(softmax(vl/t,axis=1)[np.arange(len(va)),y[va]].clip(1e-12)).mean()),bounds=(.5,5),method='bounded').x)
        vp=softmax(vl/temperature,axis=1);threshold=1.01
        for t in np.arange(.8,1.,.01):
            keep=vp.max(1)>=t
            if keep.sum()>=5 and (vp[keep].argmax(1)==y[va][keep]).mean()>=.9:threshold=round(float(t),2);break
        centres=np.stack([x[tr][y[tr]==i].mean(0) for i in range(len(labels))])
        vd=((x[va,None,:]-centres[None,:,:])**2).mean(-1).min(1);ood=float(np.quantile(vd,.975))
        p=softmax((x[te]@coef.T+intercept)/temperature,axis=1);pred=p.argmax(1)
        td=((x[te,None,:]-centres[None,:,:])**2).mean(-1).min(1);accepted=(p.max(1)>=threshold)&(td<=ood)
        report=classification_report(y[te],pred,labels=range(len(labels)),target_names=labels,output_dict=True,zero_division=0)
        out=args.output/part.replace(' ','-');out.mkdir(parents=True,exist_ok=True)
        np.savez_compressed(out/'head.npz',mean=mean,std=std,coef=coef,intercept=intercept,temperature=temperature,threshold=threshold,centres=centres,ood=ood)
        sources=list({(r['source'],r['source_url'],r['license']) for r in rows})
        info=dict(part=part,task='plant_species_identification',labels=labels,total_images=len(rows),
            class_counts=dict(collections.Counter(r['species'] for r in rows)),split_counts={k:len(v) for k,v in splits.items()},
            source_groups={k:len(v) for k,v in groups.items()},group_overlap=0,split_method='Disjoint physical tree IDs when available; otherwise connected perceptual-hash groups.',
            sources=[dict(name=n,url=u,license=l) for n,u,l in sorted(sources)],
            chosen_C=c,validation_macro_f1=val_f1,temperature=temperature,accept_threshold=threshold,
            test_accuracy=float(accuracy_score(y[te],pred)),test_macro_f1=float(f1_score(y[te],pred,average='macro')),
            report=report,confusion_matrix=confusion_matrix(y[te],pred,labels=range(len(labels))).tolist(),
            test_selective_count=int(accepted.sum()),test_selective_accuracy=float((pred[accepted]==y[te][accepted]).mean()) if accepted.any() else None,
            scope='Only the listed species and source-image conditions; not all plants, all photographed materials or independent field validation.',
            limitations=['A closed species list can mislabel unknown species; unfamiliar images must remain review cases.',
                         'Image perceptual groups do not establish independent physical plants when specimen IDs are unavailable.',
                         'Small per-class test supports and source/background effects limit conclusions.',
                         'Predicted names do not authenticate a specimen, establish chemical composition or assess safety.'],
            sha256={'head.npz':hashlib.sha256((out/'head.npz').read_bytes()).hexdigest(),'backbone':hashlib.sha256((args.project/'models/plant_model.pt').read_bytes()).hexdigest(),
                    'training_manifest':hashlib.sha256(args.manifest.read_bytes()).hexdigest()})
        (out/'evaluation.json').write_text(json.dumps(info,indent=2),encoding='utf-8')
        (out/'splits.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
        print(part,'saved',json.dumps({k:info[k] for k in ['test_accuracy','test_macro_f1','test_selective_count','test_selective_accuracy']}),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--project',type=Path,default=Path(__file__).resolve().parents[1]);parser.add_argument('--manifest',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    train(parser.parse_args())

"""Small deterministic held-out dataset-label audit; not a field accuracy study."""
import os,tempfile,json,sys,hashlib,time,argparse
from pathlib import Path
from datetime import datetime,timezone
os.environ['BIOGEN_DATA_DIR']=tempfile.mkdtemp(prefix='biogen-identity-audit-')
parser=argparse.ArgumentParser();parser.add_argument('--project-root',type=Path,default=Path(__file__).resolve().parents[1]);parser.add_argument('--output',type=Path);args=parser.parse_args();root=args.project_root;sys.path.insert(0,str(root))
from biogen import identity
manifest=json.loads((root/'models/split-manifest.json').read_text())
chosen={}
for row in sorted(manifest['test'],key=lambda r:(r['label'],r['path'])):chosen.setdefault(row['label'],row)
records=[];started=time.time()
for index,row in enumerate(chosen.values(),1):
 path=root/'data/training/leaves'/row['path']
 result=identity.identify(path)
 correct=result['predictions'][0]['label']==row['label']
 records.append(dict(path=row['path'],dataset_label=row['label'],predicted_label=result['predictions'][0]['label'],baseline_correct=correct,identity_status=result['identity_status'],suggestion_emitted=result['primary_suggestion'] is not None,crop_count=len(result['crop_views']),agreement=result['view_agreement'],reasons=result['review_reasons'],image_sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
 print(f'{index}/{len(chosen)} {row["label"]}: {result["identity_status"]}',flush=True)
accepted=[r for r in records if r['suggestion_emitted']]
report=dict(pipeline='yolo-cited-review-v1',created_at=datetime.now(timezone.utc).isoformat(),scope='One deterministically selected held-out image per dataset label; same source collection, not independently authenticated botanical species.',n=len(records),baseline_correct=sum(r['baseline_correct'] for r in records),suggestions_emitted=len(accepted),correct_emitted=sum(r['baseline_correct'] for r in accepted),incorrect_emitted=sum(not r['baseline_correct'] for r in accepted),withheld=len(records)-len(accepted),elapsed_seconds=round(time.time()-started,2),model_sha256=hashlib.sha256((root/'models/plant_model.pt').read_bytes()).hexdigest(),taxonomy_sha256=hashlib.sha256((root/'data/reference/identity-taxonomy.json').read_bytes()).hexdigest(),limitations=['Exploratory development audit on a small source-matched sample, not independent field validation or proof of improved species accuracy.','The visual ranking is unchanged; retrieval supplies context and abstention changes coverage.','Dataset labels and suggested scientific-name mappings are not independently authenticated specimens.','Unknown species, non-leaf parts and internet domain shift are not quantified by this audit.'],records=records)
out=args.output or root/'models/identity-review';out.mkdir(parents=True,exist_ok=True);(out/'evaluation.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in report.items() if k not in {'records','limitations'}},indent=2))

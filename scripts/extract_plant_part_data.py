from pathlib import Path
import subprocess,zipfile,json,collections,xml.etree.ElementTree as ET
root=Path('data/training/plant-parts-v1');archive=root/'herbarium-pangaea.rar';out=root/'herbarium';out.mkdir(exist_ok=True)
listing=subprocess.run(['tar','-tf',str(archive)],capture_output=True,text=True,check=True).stdout.splitlines()
names=[name for name in listing if name.startswith('Annotations/') and Path(name).suffix.lower() in {'.jpg','.jpeg','.xml'}]
for name in names:
 assert len(Path(name).parts)==2 and '..' not in Path(name).parts and ':' not in name and not Path(name).is_absolute()
(root/'annotation-members.txt').write_text('\n'.join(names)+'\n')
subprocess.run(['tar','-xf',str(archive),'-C',str(out),'-T',str(root/'annotation-members.txt')],check=True)
counts=collections.Counter();images=collections.Counter()
for p in (out/'Annotations').glob('*.xml'):
 tree=ET.parse(p);classes=[obj.findtext('name') for obj in tree.findall('.//object')];counts.update(classes);images.update(set(classes))
print('Manual organ annotation objects',dict(counts),'image counts',dict(images),flush=True)
(root/'herbarium-counts.json').write_text(json.dumps(dict(objects=counts,images=images,total_images=len(list((out/'Annotations').glob('*.jpg'))),source='https://doi.org/10.1594/PANGAEA.920895',license='CC-BY-4.0'),indent=2))
bark=root/'bark';bark.mkdir(exist_ok=True)
for archive in sorted(root.glob('bark-*.zip')):
 with zipfile.ZipFile(archive) as z:
  names=z.namelist()
  for name in names:
   path=(bark/name).resolve();assert path.is_relative_to(bark.resolve())
  z.extractall(bark)
print('Bark images',sum(p.suffix.lower() in {'.jpg','.jpeg','.png'} for p in bark.rglob('*')),flush=True)

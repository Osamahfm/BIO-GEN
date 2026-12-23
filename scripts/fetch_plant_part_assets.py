"""Fetch checksum-pinned public assets; archives are kept out of git."""
import argparse,hashlib,json
from pathlib import Path
import requests
ROOT=Path(__file__).resolve().parents[1]

def checksum(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(4*1024*1024),b''):h.update(block)
    return h.hexdigest()

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--models',action='store_true');parser.add_argument('--datasets',action='store_true');args=parser.parse_args()
    if not args.models and not args.datasets:parser.error('Choose --models or --datasets.')
    manifest=json.loads((ROOT/'data/reference/plant-part-assets.json').read_text())
    for item in manifest:
        if not getattr(args,item['group']):continue
        dest=ROOT/item['path'];assert dest.resolve().is_relative_to(ROOT.resolve());dest.parent.mkdir(parents=True,exist_ok=True)
        if dest.is_file() and checksum(dest)==item['sha256']:print('Verified existing',item['path']);continue
        temporary=dest.with_suffix(dest.suffix+'.partial');received=0
        with requests.get(item['url'],stream=True,timeout=(30,180)) as response:
            response.raise_for_status()
            with temporary.open('wb') as f:
                for block in response.iter_content(1024*1024):
                    received+=len(block)
                    if received>item['bytes']:raise ValueError('Download exceeded the expected file size.')
                    f.write(block)
        if received!=item['bytes'] or checksum(temporary)!=item['sha256']:raise ValueError('Download checksum or size mismatch: '+item['path'])
        temporary.replace(dest);print('Downloaded and verified',item['path'])
if __name__=='__main__':main()

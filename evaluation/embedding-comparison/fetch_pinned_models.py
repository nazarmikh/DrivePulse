"""Fetch only explicitly locked public files; do not load or execute model code."""
import argparse
import hashlib
import json
from pathlib import Path
import time
import urllib.request

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        while block:=f.read(4*1024*1024):h.update(block)
    return h.hexdigest()

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--lock',type=Path,default=Path(__file__).with_name('models.json'))
    parser.add_argument('--assets',type=Path,required=True)
    args=parser.parse_args()
    models=json.loads(args.lock.read_text(encoding='utf-8'))
    manifests={}
    for key,model in models.items():
        if key=='minilm':continue  # Baseline uses the application's verified pinned artifacts.
        for filename,record in model['files'].items():
            path=Path(filename)
            if path.is_absolute() or '..' in path.parts:raise ValueError('Unsafe model-lock path')
            target=args.assets/'models'/key/path
            target.parent.mkdir(parents=True,exist_ok=True)
            if target.exists():
                if target.stat().st_size!=record['bytes'] or sha(target)!=record['sha256']:
                    raise ValueError('Existing artifact conflicts with lock: '+key+'/'+filename)
                continue
            temporary=target.with_name(target.name+'.partial')
            url=f"https://huggingface.co/{model['model_id']}/resolve/{model['revision']}/{filename}"
            for attempt in range(3):
                try:
                    with urllib.request.urlopen(url,timeout=180) as response, temporary.open('wb') as output:
                        while block:=response.read(4*1024*1024):output.write(block)
                    if temporary.stat().st_size!=record['bytes'] or sha(temporary)!=record['sha256']:
                        raise ValueError('Downloaded artifact hash/size mismatch')
                    temporary.replace(target)
                    break
                except Exception:
                    if attempt==2:raise
                    time.sleep(2)
            print(json.dumps({'verified':key+'/'+filename,'bytes':record['bytes']}),flush=True)
        manifests[key]={k:model[k] for k in ('model_id','revision','files')}
    (args.assets/'model-manifests.json').write_text(json.dumps(manifests,indent=2)+'\n',encoding='utf-8')

if __name__=='__main__':main()

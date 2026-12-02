"""Run one model per process, with balanced order and no parallel CPU inference."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,required=True);p.add_argument('--study',type=Path,required=True);p.add_argument('--assets',type=Path,required=True);p.add_argument('--additional',type=Path,required=True);p.add_argument('--resume',action='store_true');a=p.parse_args()
root=Path(__file__).resolve().parent
orders=[['arctic','qwen','e5','minilm','jina','bge'],['bge','jina','minilm','e5','qwen','arctic'],['e5','minilm','jina','bge','arctic','qwen']]
(a.study/'block-order.json').write_text(json.dumps(orders,indent=2)+'\n',encoding='utf-8')
for block,order in enumerate(orders):
    for model in order:
        path=a.study/'runs'/model/f'block-{block}.json'
        if a.resume and path.exists():
            print(json.dumps({'reused_complete_block':block,'model':model}),flush=True);continue
        print(json.dumps({'starting':model,'block':block}),flush=True)
        subprocess.run([sys.executable,str(root/'study.py'),'encode','--repo',str(a.repo),'--study',str(a.study),'--assets',str(a.assets),'--additional',str(a.additional),'--model',model,'--block',str(block)],check=True,timeout=1200)

"""Run development selection, freeze, then test in separate explicit phases."""
import argparse
from pathlib import Path
import subprocess
import sys

p=argparse.ArgumentParser()
p.add_argument('phase',choices=['development','test'])
p.add_argument('--repo',type=Path,required=True)
p.add_argument('--study',type=Path,required=True)
p.add_argument('--assets',type=Path,required=True)
a=p.parse_args()
base=[sys.executable,str(Path(__file__).with_name('benchmark.py'))]
shared=['--repo',str(a.repo),'--study',str(a.study),'--assets',str(a.assets)]
for model in ('minilm','arctic','jina','qwen'):
    subprocess.run(base+['calibrate' if a.phase=='development' else 'test','--model',model]+shared,check=True,timeout=600)
if a.phase=='development':subprocess.run(base+['freeze']+shared,check=True,timeout=60)

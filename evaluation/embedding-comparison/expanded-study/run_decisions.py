"""Calibrate on development, choose on selection, then open confirmation once."""
import argparse
from pathlib import Path
import subprocess
import sys

p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,required=True);p.add_argument('--study',type=Path,required=True);p.add_argument('--assets',type=Path,required=True);p.add_argument('--additional',type=Path,required=True);p.add_argument('--phase',choices=['select','confirm'],required=True);a=p.parse_args()
common=['--repo',str(a.repo),'--study',str(a.study),'--assets',str(a.assets),'--additional',str(a.additional)]
script=Path(__file__).with_name('study.py')
actions=['calibrate','selection','choose'] if a.phase=='select' else ['confirmation','production']
for action in actions:
    subprocess.run([sys.executable,str(script),action]+common,check=True,timeout=1200)

"""Verify cache-only repeatability without new inference, scoring choices or calls."""
import argparse
from pathlib import Path
import subprocess
import sys
import study as s

p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,required=True);p.add_argument('--study',type=Path,required=True);p.add_argument('--fresh',type=Path,required=True);p.add_argument('--assets',type=Path,required=True);p.add_argument('--additional',type=Path,required=True);a=p.parse_args()
root=Path(__file__).resolve().parent
def hashes():
    paths=list((a.study/'results').glob('*/*.json'))+list((a.fresh/'results').glob('*/*.json'))
    paths += [a.study/n for n in ['cutoffs-frozen.json','winner-frozen.json','summary.json','diagnostics.json','calibration-stability.json']]
    paths += [a.fresh/n for n in ['summary.json','analysis.json','fallback-exploratory.json']]
    return {str(path):s.sha(path) for path in paths}
before=hashes()
common=['--repo',str(a.repo),'--study',str(a.study),'--assets',str(a.assets),'--additional',str(a.additional)]
for phase in ['select','confirm']:
    run=subprocess.run([sys.executable,str(root/'run_decisions.py'),'--phase',phase]+common,capture_output=True,text=True,timeout=600)
    if run.returncode:raise ValueError(run.stdout+run.stderr)
for script in ['analyze.py','diagnostics.py','calibration_stability.py']:
    extra=['--study',str(a.study)] if script=='analyze.py' else common
    run=subprocess.run([sys.executable,str(root/script)]+extra,capture_output=True,text=True,timeout=600)
    if run.returncode:raise ValueError(run.stdout+run.stderr)
fresh=['--repo',str(a.repo),'--study',str(a.fresh),'--assets',str(a.assets),'--additional',str(a.additional)]
run=subprocess.run([sys.executable,str(root/'run_final_confirmation.py'),'--resume']+fresh,capture_output=True,text=True,timeout=600)
if run.returncode:raise ValueError(run.stdout+run.stderr)
for script in ['final_analysis.py','fallback_diagnostic.py']:
    run=subprocess.run([sys.executable,str(root/script),'--study',str(a.fresh)],capture_output=True,text=True,timeout=600)
    if run.returncode:raise ValueError(run.stdout+run.stderr)
after=hashes()
changed=[p for p in before if before[p]!=after[p]]
if changed:raise ValueError('Cache-only repeat changed recorded results: '+str(changed))
result={'verified_json_files':len(before),'all_reproduced_exactly':True,'new_model_inference':False,'paid_calls':0,'database_access':False}
s.save(root/'repeat-verification.json',result);print(result,flush=True)

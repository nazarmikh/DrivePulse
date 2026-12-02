"""Predeclared sensitivity and boundary diagnostics; never change the winner."""
import argparse
import hashlib
import json
from pathlib import Path
import study as s

p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,required=True);p.add_argument('--study',type=Path,required=True);p.add_argument('--assets',type=Path,required=True);p.add_argument('--additional',type=Path,required=True);a=p.parse_args()
s.verify(a.study)
base,index=s.modules(a.repo);protocol=s.load(a.study/'protocol.json');chunks=s.load(a.study/'corpus.json');cases=s.load(a.study/'cases.json')
assert (a.study/'winner-frozen.json').exists()
models=protocol['candidates']+['bm25']
output={'scope':'Predeclared secondary checks after confirmation; settings and selected winner unchanged.',
        'boundaries':{},'top_three':{},'weight_sensitivity':[]}
for model in models:
    cutoff=s.load(a.study/'results'/model/'development.json')['cutoff']
    output['boundaries'][model]={}
    for split in ('stress','control'):
        records=s.rankings(a,model,base,index,protocol,chunks,[c for c in cases if c['split']==split])
        run=s.evaluate(records,cutoff)
        s.save(a.study/'results'/model/(split+'.json'),run)
        output['boundaries'][model][split]=run['metrics']
    records=s.rankings(a,model,base,index,protocol,chunks,[c for c in cases if c['split']=='confirmation'])
    for r in records:r['ranking']=r['ranking'][:3]
    run=s.evaluate(records,cutoff)
    s.save(a.study/'results'/model/'confirmation-top3-diagnostic.json',run)
    output['top_three'][model]=run['metrics']
for complete in (.4,.5,.6):
    for rank in (.2,.3,.4):
        reject=round(1-complete-rank,3)
        if not .2<=reject<=.4:continue
        values={}
        for model in models:
            m=s.load(a.study/'results'/model/'confirmation.json')['metrics']
            values[model]=complete*m['macro_complete']+rank*m['macro_ndcg']+reject*m['macro_correct_empty']
        output['weight_sensitivity'].append({'weights':{'completeness':complete,'ranking':rank,'rejection':reject},
          'utility':values,'best_encoder':max(protocol['candidates'],key=lambda m:values[m]),'best_including_bm25':max(values,key=values.get)})
s.save(a.study/'diagnostics.json',output)
print(json.dumps({'weight_sensitivity_best_encoders':[r['best_encoder'] for r in output['weight_sensitivity']],
 'control_and_caveat_checks_completed':len(models)*2}),flush=True)

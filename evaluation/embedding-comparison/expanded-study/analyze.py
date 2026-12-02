"""Paired group-resampling analysis after the selection decision is frozen."""
import argparse
import json
from pathlib import Path
import statistics
import numpy as np
import study as s

p=argparse.ArgumentParser();p.add_argument('--study',type=Path,required=True);a=p.parse_args()
root=a.study;s.verify(root)
protocol=s.load(root/'protocol.json');chosen=s.load(root/'winner-frozen.json');winner=chosen['winner']
models=protocol['candidates']+['bm25']
runs={m:s.load(root/'results'/m/'confirmation.json') for m in models}
expected=[r['id'] for r in runs[models[0]]['cases']]
assert all([r['id'] for r in run['cases']]==expected for run in runs.values())

strata={}
for row in runs[models[0]]['cases']:
    strata.setdefault(('supported' if row['supported'] else 'unsupported',row['category']),set()).add(row['group'])
arrays={}
for key,groups in strata.items():
    groups=sorted(groups);array=np.empty((len(models),len(groups)))
    for mi,model in enumerate(models):
        rows=runs[model]['cases']
        for gi,group in enumerate(groups):
            selected=[r for r in rows if r['group']==group]
            array[mi,gi]=statistics.mean((.5*float(r['complete'])+.25*r['ndcg']) if r['supported'] else .25*float(r['complete']) for r in selected)
    arrays[key]=array

replicates=10000;rng=np.random.default_rng(20261127)
draws=np.zeros((len(models),replicates))
positive_strata=sum(k[0]=='supported' for k in strata);negative_strata=sum(k[0]=='unsupported' for k in strata)
for key,array in arrays.items():
    indices=rng.integers(0,array.shape[1],size=(replicates,array.shape[1]))
    draws+=array[:,indices].mean(2)/(positive_strata if key[0]=='supported' else negative_strata)
points={m:runs[m]['metrics']['utility'] for m in models}
wi=models.index(winner)
comparisons={}
for i,model in enumerate(models):
    difference=draws[wi]-draws[i]
    comparisons[model]={'selected_minus_model':points[winner]-points[model],
      'paired_group_bootstrap_95_interval':[float(v) for v in np.percentile(difference,[2.5,97.5])],
      'scope':'Descriptive conditional-on-this-agent-authored-corpus benchmark; not a probability of real-world superiority.'}
per_category={}
for model,run in runs.items():
    per_category[model]={}
    for key in strata:
        rows=[r for r in run['cases'] if r['category']==key[1] and r['supported']==(key[0]=='supported')]
        per_category[model][key[0]+':'+key[1]]={'cases':len(rows),'complete_or_empty':sum(r['complete'] for r in rows),
          'ndcg':statistics.mean(r['ndcg'] for r in rows) if key[0]=='supported' else None}
best_confirmation=max(protocol['candidates'],key=lambda m:points[m])
regret=points[best_confirmation]-points[winner]
summary={'version':'embedding-selection-v2-results','selected_before_confirmation':winner,
 'selection':chosen,'confirmation_best_observed':best_confirmation,'confirmation_deficit_to_best':regret,
 'unstable_selection_flag':regret>.02,'primary_metrics':{m:r['metrics'] for m,r in runs.items()},
 'paired_bootstrap':{'replicates':replicates,'unit':'information-need group, stratified by category; variants stay together',
   'supported_groups':41,'unsupported_groups':17,'selected_model_comparisons':comparisons,
   'utility_95_intervals':{m:[float(v) for v in np.percentile(draws[i],[2.5,97.5])] for i,m in enumerate(models)}},
 'per_category':per_category,
 'limitations':['Source-first self-audited agent-authored labels, not independent human adjudication',
  'Query-wording holdout over the same corpus, not new-document or new-user generalization',
  'Repeated wordings do not increase the independent information-need count',
  'Small number of groups and overlapping source content limit statistical independence',
  'Operational resource measurements are laptop/runtime specific',
  'No LLM answer-quality claims; no production embedding replacement']}
s.save(root/'summary.json',summary)
for model in models:
    m=runs[model]['metrics']
    print(json.dumps({'model':model,'confirmation_utility':m['utility'],'complete':f"{m['complete_cases']}/{m['positive_cases']}",
      'unsupported':f"{m['nonempty_unsupported']}/{m['negative_cases']}",'macro_ndcg':m['macro_ndcg']}))
print(json.dumps({'selected':winner,'best_observed_on_confirmation':best_confirmation,'deficit':regret,'unstable':regret>.02,'comparisons':comparisons}),flush=True)

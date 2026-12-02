"""Paired uncertainty and complementarity for the freshly frozen confirmation."""
import argparse
import json
from pathlib import Path
import statistics
import numpy as np
import study as s

p=argparse.ArgumentParser();p.add_argument('--study',type=Path,required=True);a=p.parse_args()
root=a.study;s.verify(root);settings=s.load(root/'final-settings.json');models=settings['models']
runs={m:s.load(root/'results'/m/'confirmation.json') for m in models}
strata={}
for r in runs[models[0]]['cases']:strata.setdefault((r['supported'],r['category']),set()).add(r['group'])
rng=np.random.default_rng(20261128);draws=np.zeros((len(models),10000))
for (supported,category),groups in strata.items():
    groups=sorted(groups);values=np.empty((len(models),len(groups)))
    for i,m in enumerate(models):
        for j,g in enumerate(groups):
            rows=[r for r in runs[m]['cases'] if r['group']==g]
            values[i,j]=statistics.mean(.5*float(r['complete'])+.25*r['ndcg'] if supported else .25*float(r['complete']) for r in rows)
    sample=rng.integers(0,len(groups),size=(10000,len(groups)))
    count=sum(key[0]==supported for key in strata)
    draws+=values[:,sample].mean(2)/count
winner=settings['chosen_embedding'];wi=models.index(winner)
differences={m:{'arctic_minus_model':runs[winner]['metrics']['utility']-runs[m]['metrics']['utility'],
 'paired_group_bootstrap_95_interval':[float(v) for v in np.percentile(draws[wi]-draws[i],[2.5,97.5])]} for i,m in enumerate(models)}
arctic={r['id']:r for r in runs['arctic']['cases']};bm25={r['id']:r for r in runs['bm25']['cases']}
complement={'arctic_complete_bm25_incomplete':[i for i,r in arctic.items() if r['supported'] and r['complete'] and not bm25[i]['complete']],
            'bm25_complete_arctic_incomplete':[i for i,r in bm25.items() if r['supported'] and r['complete'] and not arctic[i]['complete']]}
result={'scope':'Paired group-bootstrap descriptive intervals conditional on the same agent-authored corpus; not independent human validation.',
 'replicates':10000,'comparisons':differences,'complementarity':complement,
 'interpretation':'Arctic is the practical small-encoder recommendation; BM25 is the stronger measured standalone retriever. Complementarity does not prove an untested hybrid policy.'}
s.save(root/'analysis.json',result);print(json.dumps(result),flush=True)

"""Exploratory grouped CV after failed prospective selection; never rewrite it."""
import argparse
import copy
import json
import math
from pathlib import Path
import random
import statistics
import numpy as np
import study as s

p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,required=True);p.add_argument('--study',type=Path,required=True);p.add_argument('--assets',type=Path,required=True);p.add_argument('--additional',type=Path,required=True);a=p.parse_args()
s.verify(a.study);base,index=s.modules(a.repo)
protocol=s.load(a.study/'protocol.json');chunks=s.load(a.study/'corpus.json')
cases=[c for c in s.load(a.study/'cases.json') if c['split'] in {'development','selection','confirmation'}]
models=protocol['candidates']+['bm25']

def weights(records,supported):
    groups={}
    for i,r in enumerate(records):
        c=r['case']
        if c['supported']==supported:groups.setdefault(c['category'],{}).setdefault(c['group'],[]).append(i)
    w=np.zeros(len(records))
    for category in groups.values():
        for ids in category.values():w[ids]=1/(len(groups)*len(category)*len(ids))
    return w

def critical_values(records):
    critical=[];maximum=[];rank=[]
    for r in records:
        c=r['case'];pairs=r['ranking']
        value=min([max([score for score,cid in pairs if cid in part] or [-np.inf]) for part in c['parts']] or [-np.inf])
        critical.append(value);maximum.append(max([v for v,_ in pairs] or [-np.inf]))
        rank.append(s.ndcg(c,[cid for _,cid in pairs],r['eligible']) if c['supported'] else 0.)
    return np.array(critical),np.array(maximum),np.array(rank)

def fit(records):
    threshold=np.asarray(s.cutoff_candidates(records,'any'))
    positive=weights(records,True);negative=weights(records,False)
    critical,maximum,rank=critical_values(records)
    hit=(critical[None,:]>=threshold[:,None])@positive
    reject=(maximum[None,:]<threshold[:,None])@negative
    quality=.5*hit+.25*float(rank@positive)+.25*reject
    # Ignore sub-picounit summation noise when applying the declared tie-breaks.
    # Otherwise numerically equal-quality plateaus can select different cutoffs.
    chosen=max(range(len(threshold)),key=lambda i:(round(float(quality[i]),12),round(float(reject[i]),12),round(float(hit[i]),12),threshold[i]))
    return float(threshold[chosen])

group_categories={c['group']:('positive:' if c['supported'] else 'negative:')+c['category'] for c in cases}
folds=[]
for repeat in range(5):
    assignments={}
    for category in sorted(set(group_categories.values())):
        groups=sorted(g for g,v in group_categories.items() if v==category)
        rng=random.Random(f'20261127:{repeat}:{category}');rng.shuffle(groups);offset=rng.randrange(5)
        assignments.update({group:(i+offset)%5 for i,group in enumerate(groups)})
    folds.append(assignments)
results={}
for model in models:
    records=s.rankings(a,model,base,index,protocol,chunks,cases)
    repeat_results=[];cutoffs=[];predictions=[]
    for repeat,assignment in enumerate(folds):
        predicted=[None]*len(records)
        for fold in range(5):
            train=[r for r in records if assignment[r['case']['group']]!=fold]
            held=[(i,r) for i,r in enumerate(records) if assignment[r['case']['group']]==fold]
            assert not {r['case']['group'] for r in train}&{r['case']['group'] for _,r in held}
            cutoff=fit(train);cutoffs.append(cutoff)
            for i,r in held:predicted[i]=s.evaluate([r],cutoff)['cases'][0]
        # Reuse the same category/group aggregation over the out-of-fold decisions.
        positives=weights(records,True);negatives=weights(records,False)
        complete=np.array([float(r['complete']) for r in predicted]);rank=np.array([r['ndcg'] for r in predicted])
        coverage=math.fsum(float(x*y) for x,y in zip(complete,positives))
        ranked=math.fsum(float(x*y) for x,y in zip(rank,positives))
        rejected=math.fsum(float(x*y) for x,y in zip(complete,negatives))
        metrics={'utility':.5*coverage+.25*ranked+.25*rejected,
          'macro_complete':coverage,'macro_ndcg':ranked,'macro_correct_empty':rejected}
        repeat_results.append(metrics);predictions.append(predicted)
    results[model]={'repeat_metrics':repeat_results,'mean_utility':statistics.mean(r['utility'] for r in repeat_results),
      'utility_range':[min(r['utility'] for r in repeat_results),max(r['utility'] for r in repeat_results)],
      'fold_cutoffs':cutoffs,'median_fold_cutoff':statistics.median(cutoffs),'out_of_fold_predictions':predictions}
    print(json.dumps({'model':model,'grouped_cv_mean':results[model]['mean_utility'],'range':results[model]['utility_range'],'median_cutoff':results[model]['median_fold_cutoff']}),flush=True)
best=max(results[m]['mean_utility'] for m in protocol['candidates'])
tied=[m for m in protocol['candidates'] if results[m]['mean_utility']>=best-.01]
timing=s.load(a.study/'winner-frozen.json')['measured']
recommended=min(tied,key=lambda m:(timing[m]['median_query_ms'],timing[m]['peak_rss_GiB'],m))
output={'scope':'Post-confirmation exploratory 5-fold grouped CV repeated five times. Prior selection failed and remains unchanged. Not a new untouched validation.',
 'groups':len(group_categories),'cases':len(cases),'fold_assignments':folds,'models':results,
 'best_mean_encoder':max(protocol['candidates'],key=lambda m:results[m]['mean_utility']),
 'within_one_point':tied,'resource_tiebreak_recommendation':recommended,
 'best_including_bm25':max(results,key=lambda m:results[m]['mean_utility']),
 'limitations':['Overlapping CV repeats are not independent experiments','Models and labels had already been inspected before this exploratory analysis','An independent human-labelled sample is still stronger external validation']}
s.save(a.study/'calibration-stability.json',output)
print(json.dumps({k:v for k,v in output.items() if k not in {'models','fold_assignments'}}),flush=True)

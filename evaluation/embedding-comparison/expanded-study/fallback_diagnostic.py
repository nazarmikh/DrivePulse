"""Exploratory deterministic fallback, explicitly after fresh-result inspection."""
import argparse
import statistics
from pathlib import Path
import study as s

p=argparse.ArgumentParser();p.add_argument('--study',type=Path,required=True);a=p.parse_args()
lex=s.load(a.study/'results/bm25/confirmation.json');dense=s.load(a.study/'results/arctic/confirmation.json')
by_id={r['id']:r for r in dense['cases']};rows=[];fallbacks=[]
for row in lex['cases']:
    if row['returned']:rows.append(row)
    else:rows.append(by_id[row['id']]);fallbacks.append(row['id'])
def macro(key,supported):
    categories={}
    for r in rows:
        if r['supported']==supported:categories.setdefault(r['category'],{}).setdefault(r['group'],[]).append(float(r[key]))
    return statistics.mean(statistics.mean(statistics.mean(v) for v in groups.values()) for groups in categories.values())
complete=macro('complete',True);ndcg=macro('ndcg',True);reject=macro('complete',False)
result={'scope':'Post-hoc exploratory policy after inspecting fresh-result complementarity. Not a prospectively validated hybrid and not implemented in the application.',
 'rule':'Use BM25 with its fixed grouped-CV median cutoff; only when empty, use Arctic with its fixed grouped-CV median cutoff.',
 'metrics':{'macro_complete':complete,'macro_ndcg':ndcg,'macro_correct_empty':reject,'utility':.5*complete+.25*ndcg+.25*reject,
   'complete_cases':sum(r['supported'] and r['complete'] for r in rows),'positive_cases':41,
   'nonempty_unsupported':sum(not r['supported'] and not r['complete'] for r in rows),'negative_cases':17},
 'fallback_count':len(fallbacks),'fallback_cases':fallbacks,'cases':rows,
 'limitation':'The top-N list may be nonempty yet insufficient, so this rule cannot detect every lexical miss. No oracle is used to choose the route.'}
s.save(a.study/'fallback-exploratory.json',result);print(result['metrics'],flush=True)

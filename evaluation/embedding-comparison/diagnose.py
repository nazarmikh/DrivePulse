"""Post-hoc unthresholded ranking diagnostic. Never changes the frozen selection."""
import argparse
from pathlib import Path
import sys
import numpy as np
import benchmark as b

p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,required=True);p.add_argument('--study',type=Path,required=True);a=p.parse_args()
b.verify_inputs(a.study)
sys.path.insert(0,str(a.repo/'backend/src'))
from drivepulse.knowledge import index as engine
protocol=b.load(a.study/'protocol.json');chunks=b.load(a.study/'corpus.json');cases=b.load(a.study/'cases.json')
results={}
for model in protocol['candidate_order']:
    directory=a.study/'runs'/model
    vectors=np.load(directory/'vectors.npz',allow_pickle=False)
    for label in ('documents','queries'):
        value=vectors[label]
        if not np.isfinite(value).all() or not np.allclose(np.linalg.norm(value,axis=1),1,atol=1e-6):raise ValueError('Non-unit/corrupt embedding')
    queries=b.load(directory/'queries.json')
    run=b.score_cases(engine,chunks,[c for c in cases if c['split']=='test'],vectors['documents'],queries,vectors['queries'],protocol['corpus_sha256'],'dense',-1.)
    run['scope']='Post-hoc descriptive ranking-only diagnostic, no cutoff selection or production change; unsupported queries necessarily get candidates.'
    b.save(directory/'dense-test-no-cutoff-diagnostic.json',run)
    results[model]=run['metrics']
    print(model,run['metrics']['complete_supported'],run['metrics']['part_hits'],run['metrics']['mrr_at_5'])
b.save(a.study/'ranking-diagnostic.json',results)

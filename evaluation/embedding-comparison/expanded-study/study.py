"""Corpus-wide model selection; no application writes, database or paid provider."""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import random
import statistics
import subprocess
import sys
import time

os.environ['OMP_NUM_THREADS']='2';os.environ['MKL_NUM_THREADS']='2';os.environ['OPENBLAS_NUM_THREADS']='2'
os.environ['TOKENIZERS_PARALLELISM']='false';os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
import numpy as np

def load(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def save(path,data):
    Path(path).parent.mkdir(parents=True,exist_ok=True)
    Path(path).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        while block:=f.read(4*1024*1024):h.update(block)
    return h.hexdigest()

def modules(repo):
    sys.path.insert(0,str(repo/'backend/src'))
    path=repo/'evaluation/embedding-comparison/benchmark.py'
    spec=importlib.util.spec_from_file_location('baseline_benchmark',path)
    base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
    from drivepulse.knowledge import index
    return base,index

def verify(study):
    for path,expected in load(study/'inputs.sha256.json').items():
        if sha(study/path)!=expected:raise ValueError('Frozen input changed: '+path)

def timing_queries(cases):
    groups={}
    for c in cases:
        if c['split']=='development' and c['supported']:groups.setdefault(c['category'],[]).append(c['query'])
    selected=[]
    categories=sorted(groups)
    for offset in range(3):
        for cat in categories:selected.append(groups[cat][offset%len(groups[cat])])
    assert len(selected)==24
    return selected

def encode(args,base,index,protocol,chunks,cases):
    manifest=load(args.assets/'model-manifests.json')
    manifest.update(load(args.additional))
    if args.model=='minilm':
        directory=args.repo/'knowledge/processed/model';identity=load(args.repo/'knowledge/embedding-model.json')
        files={p:identity[p] for p in ('model.onnx','tokenizer.json')}
        metadata={'model_id':identity['model_id'],'revision':identity['revision'],'files':files}
    else:
        directory=args.assets/'models'/args.model;metadata=manifest[args.model].copy();metadata.pop('directory',None)
        files=metadata['files']
    for path,info in files.items():
        if sha(directory/path)!=info['sha256']:raise ValueError('Pinned model checksum mismatch')
    class Encoder(base.Encoder):
        def __init__(self,key,path):
            mapped={'bge':'arctic','e5':'minilm'}.get(key,key)
            super().__init__(mapped,path)
            if key=='e5':self.prefixes=('query: ','passage: ');self.limit=512
            if key=='bge':self.limit=512
    queries=base.collect_queries(index,chunks,[dict(c,parts=c['parts']) for c in cases],protocol['corpus_sha256'])
    documents=[c['source']['title']+'\n'+c['section']+'\n'+c['text'] for c in chunks]
    measured=timing_queries(cases)
    timings=[]
    with base.MemoryMonitor() as monitor:
        start=time.perf_counter();encoder=Encoder(args.model,directory);loading=time.perf_counter()-start
        encoder.encode(['Warmup query'])
        if args.block==0:
            start=time.perf_counter();docvec=encoder.encode(documents,'document');corpus_seconds=time.perf_counter()-start
            start=time.perf_counter();qvec=encoder.encode(queries);query_seconds=time.perf_counter()-start
            singles=np.vstack([encoder.encode(['Short question'])[0],encoder.encode(['A longer technical question about interpreting a saved drive feature snapshot'])[0]])
            together=encoder.encode(['Short question','A longer technical question about interpreting a saved drive feature snapshot'])
            parity=float(np.max(np.abs(singles-together)))
            if not np.allclose(singles,together,atol=2e-5,rtol=2e-4):raise ValueError('Pooling/padding parity failed')
            for v in (docvec,qvec):
                if not np.isfinite(v).all() or not np.allclose(np.linalg.norm(v,axis=1),1,atol=1e-5):raise ValueError('Invalid normalized vectors')
        else:corpus_seconds=query_seconds=parity=None
        order=list(range(len(measured)));random.Random(20261127+args.block).shuffle(order)
        for repeat in range(2):
            for i in order:
                start=time.perf_counter();encoder.encode([measured[i]],batch_size=1);timings.append((time.perf_counter()-start)*1000)
    out=args.study/'runs'/args.model
    out.mkdir(parents=True,exist_ok=True)
    result={'model':args.model,'block':args.block,'runtime':encoder.runtime,'load_seconds':loading,
       'peak_process_rss_bytes':monitor.peak,'timing_ms':timings,'median_ms':statistics.median(timings),
       'p95_ms':float(np.percentile(timings,95)),'max_input_tokens_seen':encoder.max_seen,'prefixes':encoder.prefixes,
       'dimensions':encoder.dim,'batch_padding_max_abs_error':parity,'corpus_seconds':corpus_seconds,'all_query_seconds':query_seconds,
       'model_identity':metadata,'input_hashes':load(args.study/'inputs.sha256.json'),
       'model_files_bytes':sum(i['bytes'] for i in files.values()),'study_source_sha256':sha(__file__),'baseline_source_sha256':sha(Path(base.__file__)),
       'retrieval_source_sha256':sha(Path(index.__file__))}
    if args.block==0:
        np.savez_compressed(out/'vectors.npz',documents=docvec,queries=qvec)
        save(out/'queries.json',queries)
        result['cache_hashes']={n:sha(out/n) for n in ['vectors.npz','queries.json']}
    save(out/f'block-{args.block}.json',result)
    print(json.dumps({'model':args.model,'block':args.block,'median_ms':result['median_ms'],'p95_ms':result['p95_ms'],'rss_GiB':monitor.peak/1024**3}),flush=True)

def hardware_eligible(query,chunks,index):
    named={'TOSHIBA '+m.upper() for m in index.MODEL.findall(query)}
    aliases={m.split()[1][:4]:m for m in index.HARDWARE}
    families={x.upper() for x in index.FAMILY.findall(query)}
    if families-set(aliases) or named-set(index.HARDWARE):return []
    named.update(aliases[f] for f in families)
    if len(named)>1:return []
    if any(word in query.casefold() for word in ['samsung','seagate','nvme','ssd']):return []
    return [i for i,c in enumerate(chunks) if not named or named<=set(c['source']['hardware'])]

def bm25_scores(chunks,queries,index):
    import re
    def tokens(text):return re.findall(r'[a-z0-9]+',text.casefold())
    docs=[tokens(c['source']['title']+'\n'+c['section']+'\n'+c['text']) for c in chunks]
    avg=sum(map(len,docs))/len(docs)
    from collections import Counter
    counts=[Counter(d) for d in docs]
    df=Counter(t for d in docs for t in set(d))
    outputs={}
    for query in queries:
        result=np.zeros(len(docs))
        # Stable accumulation order makes scores reproducible across processes.
        for term in sorted(set(tokens(query))):
            frequency=df[term]
            idf=math.log(1+(len(docs)-frequency+.5)/(frequency+.5))
            for i,c in enumerate(counts):
                tf=c[term];result[i]+=idf*(tf*2.2)/(tf+1.2*(.25+.75*len(docs[i])/avg)) if tf else 0
        outputs[query]=result
    return outputs

def cache(args,model,base,index,chunks,cases):
    if model=='bm25':return None,None
    folder=args.study/'runs'/model;meta=load(folder/'block-0.json')
    if meta['input_hashes']!=load(args.study/'inputs.sha256.json'):raise ValueError('Cached inputs differ')
    for path,expected in meta['cache_hashes'].items():
        if sha(folder/path)!=expected:raise ValueError('Corrupt vector cache')
    arrays=np.load(folder/'vectors.npz',allow_pickle=False)
    return arrays['documents'],dict(zip(load(folder/'queries.json'),arrays['queries']))

def rankings(args,model,base,index,protocol,chunks,cases,mode='primary',cutoff=None):
    docs,lookup=cache(args,model,base,index,chunks,cases)
    if model=='bm25':lexical=bm25_scores(chunks,[c['query'] for c in cases],index)
    if mode=='production':
        embedder=base.CachedEmbedder(list(lookup),list(lookup.values()))
        idx=base.memory_index(index,chunks,docs,embedder,protocol['corpus_sha256'])
    result=[]
    for c in cases:
        eligible=hardware_eligible(c['query'],chunks,index)
        if mode=='production':
            old=index.MIN_COSINE;index.MIN_COSINE=cutoff
            try:response=idx.search(c['query'],top_k=5,drive_model=c['drive_model'])
            finally:index.MIN_COSINE=old
            pairs=[(p.score,p.chunk_id) for p in response.results]
        else:
            scores=lexical[c['query']] if model=='bm25' else docs@lookup[c['query']]
            pairs=sorted([(float(scores[i]),chunks[i]['chunk_id']) for i in eligible],key=lambda x:(-x[0],x[1]))[:5]
        result.append({'case':c,'ranking':pairs,'eligible':[chunks[i]['chunk_id'] for i in eligible]})
    return result

def ndcg(case,ids,eligible):
    sufficient={cid for p in case['parts'] for cid in p}
    def grade(cid):return 2 if cid in sufficient else 1 if cid in case['contextual'] else 0
    dcg=sum((2**grade(cid)-1)/math.log2(i+2) for i,cid in enumerate(ids))
    ideal=sorted([grade(cid) for cid in eligible],reverse=True)[:5]
    idcg=sum((2**g-1)/math.log2(i+2) for i,g in enumerate(ideal))
    return dcg/idcg if idcg else 0.

def evaluate(records,cutoff,*,production=False):
    rows=[]
    for r in records:
        c=r['case'];uncut=[cid for _,cid in r['ranking']]
        returned=uncut if production else [cid for s,cid in r['ranking'] if s>=cutoff]
        hit=[bool(set(part)&set(returned)) for part in c['parts']]
        relevant={cid for p in c['parts'] for cid in p}
        rr=next((1/(i+1) for i,cid in enumerate(returned) if cid in relevant),0.)
        rows.append({'id':c['id'],'group':c['group'],'category':c['category'],'supported':c['supported'],
          'complete':bool(hit) and all(hit) if c['supported'] else not returned,
          'part_hits':sum(hit),'part_count':len(hit),'rr':rr,
          'ndcg':ndcg(c,uncut,r['eligible']) if c['supported'] else 0.,'returned':returned,'uncut':uncut,
          'scores':[s for s,_ in r['ranking']]})
    def macro(key,supported):
        categories={}
        for r in rows:
            if r['supported']==supported:categories.setdefault(r['category'],{}).setdefault(r['group'],[]).append(float(r[key]))
        means=[statistics.mean(statistics.mean(v) for v in groups.values()) for groups in categories.values()]
        return statistics.mean(means) if means else None
    complete=macro('complete',True);rank=macro('ndcg',True);reject=macro('complete',False)
    positive=[r for r in rows if r['supported']];negative=[r for r in rows if not r['supported']]
    metrics={'macro_complete':complete,'macro_ndcg':rank,'macro_correct_empty':reject,
      'utility':.5*complete+.25*rank+.25*reject if None not in (complete,rank,reject) else None,
      'positive_cases':len(positive),'complete_cases':sum(r['complete'] for r in positive),
      'negative_cases':len(negative),'nonempty_unsupported':sum(not r['complete'] for r in negative),
      'part_hits':sum(r['part_hits'] for r in positive),'part_count':sum(r['part_count'] for r in positive),
      'macro_mrr':macro('rr',True)}
    return {'cutoff':cutoff,'metrics':metrics,'cases':rows}

def cutoff_candidates(records,model):
    scores=sorted({s for r in records for s,_ in r['ranking']})
    if not scores:return [1.]
    return [float(np.nextafter(scores[0],-np.inf)),*[(a+b)/2 for a,b in zip(scores,scores[1:])],float(np.nextafter(scores[-1],np.inf))]

def calibrate(args,base,index,protocol,chunks,cases):
    selected=[c for c in cases if c['split']=='development']
    for model in protocol['candidates']+['bm25']:
        records=rankings(args,model,base,index,protocol,chunks,selected)
        runs=[evaluate(records,t) for t in cutoff_candidates(records,model)]
        def objective(r):
            m=r['metrics'];return (m['utility'],m['macro_correct_empty'],m['macro_complete'],r['cutoff'])
        best=max(runs,key=objective)
        save(args.study/'results'/model/'development.json',best)
        save(args.study/'results'/model/'calibration.json',[{'cutoff':r['cutoff'],'metrics':r['metrics']} for r in runs])
        print(json.dumps({'model':model,'phase':'development','cutoff':best['cutoff'],**best['metrics']}),flush=True)
    save(args.study/'cutoffs-frozen.json',{'input_hashes':load(args.study/'inputs.sha256.json'),
      'development_hashes':{m:sha(args.study/'results'/m/'development.json') for m in protocol['candidates']+['bm25']},
      'study_source_sha256':sha(__file__),'retrieval_source_sha256':sha(Path(index.__file__))})

def score_split(args,base,index,protocol,chunks,cases,split):
    frozen=load(args.study/'cutoffs-frozen.json')
    if frozen['input_hashes']!=load(args.study/'inputs.sha256.json') or frozen['study_source_sha256']!=sha(__file__) or frozen['retrieval_source_sha256']!=sha(Path(index.__file__)):raise ValueError('Frozen experiment settings changed')
    if split=='confirmation':
        chosen=load(args.study/'winner-frozen.json')
        if chosen['cutoffs_frozen_sha256']!=sha(args.study/'cutoffs-frozen.json'):raise ValueError('Winner context changed')
    for model in protocol['candidates']+['bm25']:
        development=args.study/'results'/model/'development.json'
        if frozen['development_hashes'][model]!=sha(development):raise ValueError('Calibrated cutoff changed')
        cutoff=load(development)['cutoff']
        records=rankings(args,model,base,index,protocol,chunks,[c for c in cases if c['split']==split])
        run=evaluate(records,cutoff)
        save(args.study/'results'/model/(split+'.json'),run)
        print(json.dumps({'model':model,'phase':split,**run['metrics']}),flush=True)

def choose(args,protocol):
    measured={};eligible=[]
    for model in protocol['candidates']:
        blocks=[load(args.study/'runs'/model/f'block-{b}.json') for b in range(3)]
        median=statistics.median(b['median_ms'] for b in blocks);p95=max(b['p95_ms'] for b in blocks)
        rss=max(b['peak_process_rss_bytes']/1024**3 for b in blocks)
        quality=load(args.study/'results'/model/'selection.json')['metrics']['utility']
        admissible=p95<=protocol['admissibility']['p95_query_ms_max'] and rss<=protocol['admissibility']['peak_process_rss_GiB_max']
        measured[model]={'utility':quality,'median_query_ms':median,'worst_block_p95_ms':p95,'peak_rss_GiB':rss,'admissible':admissible,
          'block_medians_ms':[b['median_ms'] for b in blocks],'block_rss_GiB':[b['peak_process_rss_bytes']/1024**3 for b in blocks]}
        if admissible:eligible.append(model)
    if not eligible:raise ValueError('No admissible embedding model')
    best=max(measured[m]['utility'] for m in eligible)
    tied=[m for m in eligible if measured[m]['utility']>=best-.01]
    winner=min(tied,key=lambda m:(measured[m]['median_query_ms'],measured[m]['peak_rss_GiB'],m))
    result={'winner':winner,'selection_max_utility':best,'practically_tied_candidates':tied,'measured':measured,
      'cutoffs_frozen_sha256':sha(args.study/'cutoffs-frozen.json'),'selected_before_confirmation':True}
    save(args.study/'winner-frozen.json',result)
    print(json.dumps(result),flush=True)

def production_check(args,base,index,protocol,chunks,cases):
    for model in protocol['candidates']:
        threshold=load(args.study/'results'/model/'development.json')['cutoff']
        selected=[c for c in cases if c['split']=='confirmation']
        records=rankings(args,model,base,index,protocol,chunks,selected,mode='production',cutoff=threshold)
        run=evaluate(records,threshold,production=True)
        run['scope']='Production topic/SMART/hardware rules with the primary-mode development cutoff. Secondary diagnostic only; no retuning.'
        save(args.study/'results'/model/'production-confirmation.json',run)
        print(json.dumps({'model':model,'phase':'production-secondary',**run['metrics']}),flush=True)

def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['encode','calibrate','selection','choose','confirmation','production'])
    p.add_argument('--repo',type=Path,required=True);p.add_argument('--study',type=Path,required=True);p.add_argument('--assets',type=Path,required=True)
    p.add_argument('--additional',type=Path,required=True);p.add_argument('--model');p.add_argument('--block',type=int,default=0)
    args=p.parse_args();verify(args.study)
    base,index=modules(args.repo);protocol=load(args.study/'protocol.json');chunks=load(args.study/'corpus.json');cases=load(args.study/'cases.json')
    if args.action=='encode':encode(args,base,index,protocol,chunks,cases)
    elif args.action=='calibrate':calibrate(args,base,index,protocol,chunks,cases)
    elif args.action in ['selection','confirmation']:score_split(args,base,index,protocol,chunks,cases,args.action)
    elif args.action=='choose':choose(args,protocol)
    else:production_check(args,base,index,protocol,chunks,cases)

if __name__=='__main__':main()

"""Offline, non-production embedding comparison against the real retrieval function."""
from __future__ import annotations
import argparse
from contextlib import contextmanager
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import statistics
import sys
import threading
import time

for name in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'):
    os.environ[name]='2'
os.environ['TOKENIZERS_PARALLELISM']='false'
os.environ['HF_HUB_OFFLINE']='1'
os.environ['TRANSFORMERS_OFFLINE']='1'
import numpy as np

def load(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def save(path,value):
    Path(path).parent.mkdir(parents=True,exist_ok=True)
    Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        while block:=f.read(4*1024*1024):h.update(block)
    return h.hexdigest()

class MemoryMonitor:
    def __init__(self):
        import psutil
        self.proc=psutil.Process()
        self.peak=0
        self.done=threading.Event()
    def sample(self):
        info=self.proc.memory_info()
        self.peak=max(self.peak,info.rss,getattr(info,'peak_wset',0))
    def __enter__(self):
        self.sample()
        def loop():
            while not self.done.wait(.02):self.sample()
        self.thread=threading.Thread(target=loop,daemon=True)
        self.thread.start()
        return self
    def __exit__(self,*_):
        self.sample();self.done.set();self.thread.join()

class Encoder:
    def __init__(self,key,directory):
        self.key=key
        self.directory=Path(directory)
        self.max_seen=0
        if key=='qwen':
            import torch
            from transformers import AutoModel,AutoTokenizer
            torch.set_num_threads(2)
            torch.set_num_interop_threads(1)
            torch.manual_seed(0)
            self.torch=torch
            self.tokenizer=AutoTokenizer.from_pretrained(directory,local_files_only=True,padding_side='left',trust_remote_code=False)
            self.model=AutoModel.from_pretrained(directory,local_files_only=True,trust_remote_code=False,torch_dtype=torch.float32,attn_implementation='sdpa').eval().to('cpu')
            self.limit=32768
            self.dim=1024
            self.runtime='PyTorch CPU float32 / SDPA'
        else:
            import onnxruntime as ort
            from tokenizers import Tokenizer
            self.tokenizer=Tokenizer.from_file(str(self.directory/'tokenizer.json'))
            self.tokenizer.no_truncation()
            pad='[PAD]' if key in ('minilm','arctic') else '<|pad|>'
            pad_id=self.tokenizer.token_to_id(pad)
            if pad_id is None:raise ValueError('Missing documented padding token')
            self.tokenizer.enable_padding(pad_id=pad_id,pad_token=pad)
            options=ort.SessionOptions();options.intra_op_num_threads=2;options.inter_op_num_threads=1
            path=self.directory/('model.onnx' if key=='minilm' else 'onnx/model.onnx')
            self.model=ort.InferenceSession(str(path),options,providers=['CPUExecutionProvider'])
            self.limit={'minilm':256,'arctic':512,'jina':8192}[key]
            self.dim=768 if key=='jina' else 384
            self.runtime=f'ONNX Runtime {ort.__version__} CPU float32'
        self.prefixes={'minilm':('',''),'arctic':('Represent this sentence for searching relevant passages: ',''),
                       'jina':('Query: ','Document: '),
                       'qwen':('Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery:','')}[key]

    def encode(self,texts,kind='query',batch_size=8):
        vectors=[]
        for start in range(0,len(texts),batch_size):
            batch=[self.prefixes[0 if kind=='query' else 1]+t for t in texts[start:start+batch_size]]
            if self.key=='qwen':
                inputs=self.tokenizer(batch,padding=True,truncation=False,return_tensors='pt')
                length=int(inputs['attention_mask'].sum(1).max())
                if length>self.limit:raise ValueError('Input would be truncated')
                with self.torch.inference_mode():
                    hidden=self.model(**inputs,use_cache=False).last_hidden_state
                    # Left padding: every row's last token is non-padding.
                    pooled=hidden[:,-1,:].float().cpu().numpy()
            else:
                enc=self.tokenizer.encode_batch(batch)
                length=max(sum(e.attention_mask) for e in enc)
                if length>self.limit:raise ValueError('Input would be truncated')
                inputs={'input_ids':np.asarray([e.ids for e in enc],dtype=np.int64),
                        'attention_mask':np.asarray([e.attention_mask for e in enc],dtype=np.int64),
                        'token_type_ids':np.asarray([e.type_ids for e in enc],dtype=np.int64)}
                wanted={i.name:inputs[i.name] for i in self.model.get_inputs()}
                hidden=self.model.run(None,wanted)[0]
                if hidden.ndim!=3:raise ValueError('Expected token-level model output')
                mask=inputs['attention_mask']
                if self.key=='minilm':pooled=(hidden*mask[...,None]).sum(1)/mask.sum(1)[:,None]
                elif self.key=='arctic':pooled=hidden[:,0,:]
                else:
                    positions=np.where(mask,np.arange(mask.shape[1]),-1).max(1)
                    pooled=hidden[np.arange(len(batch)),positions,:]
            self.max_seen=max(self.max_seen,length)
            pooled=np.asarray(pooled,dtype=np.float32)
            pooled/=np.maximum(np.linalg.norm(pooled,axis=1,keepdims=True),1e-12)
            if pooled.shape!=(len(batch),self.dim) or not np.isfinite(pooled).all():raise ValueError('Invalid encoder output')
            vectors.extend(pooled)
        return np.asarray(vectors,dtype=np.float32)

class CachedEmbedder:
    def __init__(self,queries,vectors,*,collect_only=False):
        self.lookup=dict(zip(queries,vectors));self.seen=[];self.collect_only=collect_only
    def encode(self,texts):
        self.seen.extend(texts)
        if self.collect_only:return np.zeros((len(texts),384),dtype=np.float32)
        return np.asarray([self.lookup[t] for t in texts])

def calls(case):
    return case.get('calls') or [{'query':case['query'],'top_k':case['top_k'],'drive_model':case['drive_model']}]

def memory_index(index_module,chunks,vectors,embedder,fingerprint):
    class MemoryIndex(index_module.KnowledgeIndex):
        def __init__(self):
            self.configuration={'corpus_sha256':fingerprint}
            self.embedder=embedder
        def _rows(self):return list(zip(chunks,vectors))
    return MemoryIndex()

def verify_inputs(study):
    for name,expected in load(study/'inputs.sha256.json').items():
        if sha(study/name)!=expected:raise ValueError('Frozen experiment input changed: '+name)

def collect_queries(index_module,chunks,cases,fingerprint):
    collector=CachedEmbedder([],[],collect_only=True)
    idx=memory_index(index_module,chunks,np.zeros((len(chunks),384)),collector,fingerprint)
    queries=set()
    for case in cases:
        for call in calls(case):
            queries.add(call['query'])
            idx.search(**call)
    return sorted(queries|set(collector.seen))

def encode_run(args,index_module,protocol,chunks,cases):
    manifests=load(args.assets/'model-manifests.json')
    if args.model=='minilm':
        directory=args.repo/'knowledge/processed/model'
        meta=load(args.repo/'knowledge/embedding-model.json')
        artifacts={p:{'sha256':sha(directory/p),'bytes':(directory/p).stat().st_size} for p in ('model.onnx','tokenizer.json')}
        if any(artifacts[p]['sha256']!=meta[p]['sha256'] for p in artifacts):raise ValueError('Pinned baseline hash mismatch')
        model_identity={'model_id':meta['model_id'],'revision':meta['revision'],'files':artifacts}
    else:
        model_identity=manifests[args.model].copy();model_identity.pop('directory',None)
        directory=args.assets/'models'/args.model
        for path,info in model_identity['files'].items():
            if sha(directory/path)!=info['sha256']:raise ValueError('Candidate artifact hash mismatch')
    queries=collect_queries(index_module,chunks,cases,protocol['corpus_sha256'])
    documents=[c['source']['title']+'\n'+c['section']+'\n'+c['text'] for c in chunks]
    with MemoryMonitor() as monitor:
        start=time.perf_counter();encoder=Encoder(args.model,directory);load_seconds=time.perf_counter()-start
        encoder.encode(['Warm-up query'],batch_size=1)
        start=time.perf_counter();docvec=encoder.encode(documents,'document');preparation=time.perf_counter()-start
        start=time.perf_counter();queryvec=encoder.encode(queries);query_batch=time.perf_counter()-start
        # Parity between single and padded batches catches pooling/padding bugs.
        check_queries=[queries[0],queries[len(queries)//2]]
        singles=np.vstack([encoder.encode([q]) for q in check_queries])
        together=encoder.encode(check_queries)
        delta=float(np.max(np.abs(singles-together)))
        if not np.allclose(singles,together,rtol=2e-4,atol=2e-5):raise ValueError('Padding/batch parity failed')
        timing_queries=[call['query'] for c in cases if c['split']=='development' and c['parts'] for call in calls(c)][:20]
        timings=[]
        for _ in range(3):
            for query in timing_queries:
                start=time.perf_counter();encoder.encode([query],batch_size=1);timings.append(time.perf_counter()-start)
    directory_out=args.study/'runs'/args.model
    directory_out.mkdir(parents=True,exist_ok=True)
    np.savez_compressed(directory_out/'vectors.npz',documents=docvec,queries=queryvec)
    save(directory_out/'queries.json',queries)
    save(directory_out/'encoding.json',{'model':args.model,**model_identity,'runtime':encoder.runtime,
        'prefixes':encoder.prefixes,'dimensions':encoder.dim,'max_input_tokens_seen':encoder.max_seen,
        'max_input_tokens_allowed':encoder.limit,'pooling':{'minilm':'masked mean','arctic':'CLS','jina':'last non-padding token','qwen':'last token, left padding'}[args.model],
        'cpu_threads':2,'batch_size':8,'load_seconds':load_seconds,'corpus_embedding_seconds':preparation,
        'all_query_embedding_seconds':query_batch,'unique_query_count':len(queries),'peak_process_rss_bytes':monitor.peak,
        'model_files_bytes':sum(i['bytes'] for i in model_identity['files'].values()),
        'query_latency_ms':{'median':statistics.median(timings)*1000,'p95':float(np.percentile(timings,95))*1000,'samples':len(timings),'raw':[t*1000 for t in timings]},
        'batch_padding_max_absolute_error':delta,'corpus_sha256':protocol['corpus_sha256'],
        'input_hashes':load(args.study/'inputs.sha256.json'),
        'retrieval_source_sha256':sha(Path(index_module.__file__)),
        'files_sha256':{'vectors.npz':sha(directory_out/'vectors.npz'),'queries.json':sha(directory_out/'queries.json')},
        'packages':{p:importlib.metadata.version(p) for p in ['numpy','onnxruntime','tokenizers','torch','transformers','psutil']}})
    print(json.dumps({'model':args.model,'encoded':len(queries),'load_s':load_seconds,'corpus_s':preparation,'median_ms':statistics.median(timings)*1000,'rss_GiB':monitor.peak/1024**3}),flush=True)

def score_cases(index_module,chunks,cases,docs,queries,qvectors,fingerprint,mode,cutoff):
    embedder=CachedEmbedder(queries,qvectors)
    idx=memory_index(index_module,chunks,docs,embedder,fingerprint)
    lookup=embedder.lookup
    results=[]
    previous=index_module.MIN_COSINE
    index_module.MIN_COSINE=cutoff
    try:
        for case in cases:
            lists=[]
            for call in calls(case):
                if mode=='hybrid':
                    response=idx.search(**call)
                    lists.append([p.chunk_id for p in response.results])
                else:
                    similarities=docs@lookup[call['query']]
                    ranked=sorted([(float(s),c['chunk_id']) for s,c in zip(similarities,chunks) if s>=cutoff],key=lambda x:(-x[0],x[1]))
                    lists.append([cid for _,cid in ranked[:call['top_k']]])
            returned=set(cid for ids in lists for cid in ids)
            parts=[bool(set(p)&returned) for p in case['parts']]
            relevant=set(cid for p in case['parts'] for cid in p)
            ranks=[next((i+1 for i,cid in enumerate(ids) if cid in relevant),None) for ids in lists]
            rr=max([1/r for r in ranks if r] or [0.0])
            results.append({'id':case['id'],'supported':bool(case['parts']),'complete':all(parts) if parts else not returned,
                            'part_hits':sum(parts),'parts':len(parts),'rr':rr,'returned':lists})
    finally:index_module.MIN_COSINE=previous
    positives=[r for r in results if r['supported']];negatives=[r for r in results if not r['supported']]
    positive_rate=sum(r['complete'] for r in positives)/len(positives)
    reject_rate=sum(r['complete'] for r in negatives)/len(negatives)
    metrics={'supported_cases':len(positives),'complete_supported':sum(r['complete'] for r in positives),'complete_rate':positive_rate,
             'required_parts':sum(r['parts'] for r in positives),'part_hits':sum(r['part_hits'] for r in positives),
             'part_recall':sum(r['part_hits'] for r in positives)/sum(r['parts'] for r in positives),
             'mrr_at_5':statistics.mean(r['rr'] for r in positives),'unsupported_cases':len(negatives),
             'unsupported_nonempty':sum(not r['complete'] for r in negatives),'unsupported_nonempty_rate':1-reject_rate,
             'balanced_score':(positive_rate+reject_rate)/2}
    return {'mode':mode,'cutoff':cutoff,'metrics':metrics,'cases':results}

def score_run(args,index_module,protocol,chunks,cases):
    directory=args.study/'runs'/args.model
    encoding=load(directory/'encoding.json')
    if encoding['input_hashes']!=load(args.study/'inputs.sha256.json'):raise ValueError('Encoding inputs changed')
    if encoding.get('retrieval_source_sha256',sha(Path(index_module.__file__)))!=sha(Path(index_module.__file__)):raise ValueError('Retrieval implementation changed since encoding')
    for path,expected in encoding['files_sha256'].items():
        if sha(directory/path)!=expected:raise ValueError('Encoding cache corruption')
    arrays=np.load(directory/'vectors.npz',allow_pickle=False)
    docs,qvec=arrays['documents'],arrays['queries'];queries=load(directory/'queries.json')
    split='development' if args.action=='calibrate' else 'test'
    selected=[c for c in cases if c['split']==split]
    settings={}
    for mode in protocol['modes']:
        if args.action=='calibrate':
            runs=[score_cases(index_module,chunks,selected,docs,queries,qvec,protocol['corpus_sha256'],mode,c) for c in protocol['calibration']['grid']]
            def objective(run):
                m=run['metrics'];return (m['balanced_score'],m['complete_rate'],m['part_recall'],m['mrr_at_5'],-run['cutoff'])
            winner=max(runs,key=objective)
            settings[mode]=winner['cutoff']
            save(directory/(mode+'-development.json'),winner)
            save(directory/(mode+'-calibration-grid.json'),[{k:r[k] for k in ('mode','cutoff','metrics')} for r in runs])
            # Current 0.30 is a descriptive baseline, never automatically transferred.
            save(directory/(mode+'-development-current-cutoff.json'),score_cases(index_module,chunks,selected,docs,queries,qvec,protocol['corpus_sha256'],mode,.30))
        else:
            freeze=load(args.study/'settings-frozen.json')
            if freeze['input_hashes']!=load(args.study/'inputs.sha256.json'):raise ValueError('Frozen settings inputs changed')
            if freeze['retrieval_source_sha256']!=sha(Path(index_module.__file__)):raise ValueError('Retrieval implementation changed after freeze')
            if freeze['settings_hashes'][args.model]!=sha(directory/'settings.json'):raise ValueError('Settings changed after freeze')
            cutoff=load(directory/'settings.json')[mode]
            winner=score_cases(index_module,chunks,selected,docs,queries,qvec,protocol['corpus_sha256'],mode,cutoff)
            save(directory/(mode+'-test.json'),winner)
        print(json.dumps({'model':args.model,'split':split,'mode':mode,'cutoff':winner['cutoff'],**winner['metrics']}),flush=True)
    if args.action=='calibrate':save(directory/'settings.json',settings)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['encode','calibrate','test','freeze'])
    parser.add_argument('--model',choices=['minilm','arctic','jina','qwen'])
    parser.add_argument('--repo',type=Path,required=True)
    parser.add_argument('--study',type=Path,required=True)
    parser.add_argument('--assets',type=Path,required=True)
    args=parser.parse_args()
    verify_inputs(args.study)
    sys.path.insert(0,str(args.repo/'backend/src'))
    from drivepulse.knowledge import index as index_module
    protocol=load(args.study/'protocol.json');chunks=load(args.study/'corpus.json');cases=load(args.study/'cases.json')
    if args.action=='freeze':
        value={'input_hashes':load(args.study/'inputs.sha256.json'),
               'settings_hashes':{m:sha(args.study/'runs'/m/'settings.json') for m in protocol['candidate_order']},
               'retrieval_source_sha256':sha(Path(index_module.__file__)),
               'frozen_before_test_scoring':True}
        target=args.study/'settings-frozen.json'
        if target.exists() and load(target)!=value:raise ValueError('Existing settings freeze differs')
        save(target,value);print('Development settings frozen for all four models.')
    elif args.action=='encode':encode_run(args,index_module,protocol,chunks,cases)
    else:score_run(args,index_module,protocol,chunks,cases)

if __name__=='__main__':main()

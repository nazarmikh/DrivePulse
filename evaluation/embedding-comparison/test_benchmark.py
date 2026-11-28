"""Meaningful checks for scoring, immutable inputs and the real hybrid path."""
import importlib
import json
import os
from pathlib import Path
import sys

import numpy as np
import pytest
import benchmark as b

REPO=Path(os.environ.get('DRIVEPULSE_BENCHMARK_REPO',Path(__file__).resolve().parents[2]))
sys.path.insert(0,str(REPO/'backend/src'))
from drivepulse.knowledge import index as engine
from drivepulse.knowledge.corpus import reviewed_corpus

def test_cache_never_silently_invents_an_embedding():
    with pytest.raises(KeyError):b.CachedEmbedder([],[]).encode(['uncached question'])

def test_frozen_input_mutation_rejected(tmp_path):
    (tmp_path/'protocol.json').write_text('{}')
    b.save(tmp_path/'inputs.sha256.json',{'protocol.json':b.sha(tmp_path/'protocol.json')})
    b.verify_inputs(tmp_path)
    (tmp_path/'protocol.json').write_text('{"changed":true}')
    with pytest.raises(ValueError,match='Frozen experiment input changed'):b.verify_inputs(tmp_path)

def test_multi_call_completeness_and_rr_are_not_first_hit_only():
    class Engine:
        MIN_COSINE=.3
    class Index:
        def __init__(self,*a,**k):pass
        def search(self,query,**_):
            from types import SimpleNamespace
            ids={'a':['irrelevant','one'],'b':['two'],'unknown':[]}[query]
            return SimpleNamespace(results=[SimpleNamespace(chunk_id=c) for c in ids])
    Engine.KnowledgeIndex=Index
    chunks=[{'chunk_id':c} for c in ['one','two','irrelevant']]
    cases=[{'id':'multi','calls':[{'query':'a'},{'query':'b'}],'parts':[['one'],['two']]},
           {'id':'reject','query':'unknown','parts':[],'top_k':5,'drive_model':None}]
    # The real memory wrapper only supplies rows; this fake search returns ranked evidence.
    result=b.score_cases(Engine,chunks,cases,np.eye(3),['a','b','unknown'],np.eye(3),'fingerprint','hybrid',.5)
    assert result['metrics']['complete_supported']==1
    assert result['metrics']['part_hits']==2
    assert result['metrics']['unsupported_nonempty']==0
    assert Engine.MIN_COSINE==.3

def test_dense_ranks_with_stable_ids_and_keeps_negative_results_visible():
    chunks=[{'chunk_id':c} for c in ['b','a','c']]
    cases=[{'id':'answer','query':'q','parts':[['a'],['b']],'top_k':2,'drive_model':None},
           {'id':'unknown','query':'u','parts':[],'top_k':2,'drive_model':None}]
    result=b.score_cases(engine,chunks,cases,np.asarray([[1.,0.],[1.,0.],[0.,1.]]),['q','u'],np.asarray([[1.,0.],[0.,1.]]),'x','dense',.5)
    assert result['cases'][0]['returned']==[['a','b']]
    assert result['metrics']['unsupported_nonempty']==1
    assert result['metrics']['balanced_score']==.5

def test_actual_hardware_guard_remains_independent_of_embeddings():
    _,chunks,fingerprint=reviewed_corpus(REPO/'knowledge')
    idx=b.memory_index(engine,chunks,np.zeros((len(chunks),384)),b.CachedEmbedder([],[]),fingerprint)
    result=idx.search('Provide MG09 details')
    assert result.no_relevant_results
    assert result.reason=='unsupported_hardware_in_reviewed_corpus'

def test_query_collector_captures_real_overview_rewrite():
    _,chunks,fingerprint=reviewed_corpus(REPO/'knowledge')
    case={'id':'overview','query':'Provide details for mg07','top_k':5,'drive_model':None,'parts':[]}
    queries=b.collect_queries(engine,chunks,[case],fingerprint)
    assert case['query'] in queries
    assert any('ambient operating temperature annual workload' in q for q in queries)

def test_memory_scoring_does_not_construct_a_database_connection(monkeypatch):
    _,chunks,fingerprint=reviewed_corpus(REPO/'knowledge')
    def forbidden(*a,**k):raise AssertionError('Benchmark must not access PostgreSQL')
    monkeypatch.setattr(engine,'connect',forbidden)
    case={'id':'q','query':'Which units does SMART 197 use?','top_k':5,'drive_model':None,'parts':[['drivepulse-feature-dictionary-v1:smart-197']]}
    queries=b.collect_queries(engine,chunks,[case],fingerprint)
    docs=np.ones((len(chunks),384),dtype=np.float32)/np.sqrt(384)
    result=b.score_cases(engine,chunks,[case,dict(case,id='unsupported',query='Which units does SMART 197 use?',parts=[])],docs,queries,np.ones((len(queries),384),dtype=np.float32)/np.sqrt(384),fingerprint,'hybrid',.3)
    assert result['metrics']['complete_supported']==1

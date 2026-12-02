"""Checks for fair labels, calibrated decisions and non-inflated aggregation."""
import copy
import json
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import pytest
import study as s

ROOT=Path(__file__).resolve().parent
INPUTS=ROOT/('study-reviewed' if (ROOT/'study-reviewed').exists() else 'inputs')

def case(identity='q',group='g',category='a',parts=None,supported=True):
    return {'id':identity,'group':group,'category':category,'parts':[['good']] if parts is None else parts,
            'contextual':[],'supported':supported}

def record(c,pairs):return {'case':c,'ranking':pairs,'eligible':['good','other','bad']}

def test_or_alternatives_do_not_require_redundant_documents():
    c=case(parts=[['good','other']])
    run=s.evaluate([record(c,[(.8,'other')])],.5)
    assert run['metrics']['complete_cases']==1

def test_multiple_claims_are_distinct_from_redundant_citations():
    c=case(parts=[['good'],['other']])
    run=s.evaluate([record(c,[(.8,'good')])],.5)
    assert run['metrics']['complete_cases']==0
    assert run['metrics']['part_hits']==1

def test_macro_aggregation_does_not_reward_duplicate_variants():
    good=record(case('a','same','first'),[(.9,'good')])
    bad=record(case('b','different','second'),[(.8,'bad')])
    once=s.evaluate([good,bad],.5)['metrics']['macro_complete']
    duplicated=s.evaluate([good]*100+[bad],.5)['metrics']['macro_complete']
    assert once==duplicated==.5

def test_ndcg_respects_grades_and_order():
    c=case();c['contextual']=['other']
    assert s.ndcg(c,['good','other'],['good','other'])==1
    assert s.ndcg(c,['other','good'],['good','other'])<1
    assert s.ndcg(c,['bad'],['good','other','bad'])==0

def test_cutoff_search_is_not_tied_to_a_models_similarity_scale():
    records=[record(case(),[(.8,'good'),(.2,'bad')]),record(case('n','n','neg',parts=[],supported=False),[(.6,'bad')])]
    def best(rs):
        return max((s.evaluate(rs,t) for t in s.cutoff_candidates(rs,'model')),key=lambda x:x['metrics']['utility'])['metrics']['utility']
    scaled=copy.deepcopy(records)
    for r in scaled:r['ranking']=[(2*v+7,cid) for v,cid in r['ranking']]
    assert best(records)==best(scaled)==1

def test_all_information_needs_have_separate_wording_splits():
    cases=s.load(INPUTS/'cases.json');needs=s.load(INPUTS/'needs.json')
    for n in needs:
        splits=[c['split'] for c in cases if c['group']==n['id']]
        assert sorted(splits)==['confirmation','confirmation','development','selection']
    assert len(needs)==41

def test_labelled_sources_exist_and_controls_do_not_inflate_selection():
    cases=s.load(INPUTS/'cases.json');ids={c['chunk_id'] for c in s.load(INPUTS/'corpus.json')}
    assert all(set(part)<=ids for c in cases for part in c['parts'])
    assert all(c['split'] in {'stress','control'} for c in cases if c['id'].startswith(('control:','caveat:')))
    assert all(c['parts'] for c in cases if c['id'].startswith('caveat:'))

def test_frozen_label_changes_are_rejected(tmp_path):
    (tmp_path/'cases.json').write_text('[]')
    s.save(tmp_path/'inputs.sha256.json',{'cases.json':s.sha(tmp_path/'cases.json')})
    s.verify(tmp_path)
    (tmp_path/'cases.json').write_text('[1]')
    with pytest.raises(ValueError,match='Frozen input changed'):s.verify(tmp_path)

def test_selection_does_not_prefer_incumbent_when_quality_is_tied(tmp_path):
    protocol={'candidates':['minilm','arctic'],'admissibility':{'p95_query_ms_max':1000,'peak_process_rss_GiB_max':8}}
    s.save(tmp_path/'cutoffs-frozen.json',{})
    for model,utility,latency in [('minilm',.9,10),('arctic',.895,8)]:
        s.save(tmp_path/'results'/model/'selection.json',{'metrics':{'utility':utility}})
        for block in range(3):s.save(tmp_path/'runs'/model/f'block-{block}.json',{'median_ms':latency,'p95_ms':20,'peak_process_rss_bytes':200*1024**2})
    s.choose(SimpleNamespace(study=tmp_path),protocol)
    chosen=s.load(tmp_path/'winner-frozen.json')
    assert chosen['winner']=='arctic'
    assert chosen['selected_before_confirmation']

def test_higher_quality_overrides_small_latency_savings(tmp_path):
    protocol={'candidates':['minilm','arctic'],'admissibility':{'p95_query_ms_max':1000,'peak_process_rss_GiB_max':8}}
    s.save(tmp_path/'cutoffs-frozen.json',{})
    for model,utility,latency in [('minilm',.9,10),('arctic',.87,8)]:
        s.save(tmp_path/'results'/model/'selection.json',{'metrics':{'utility':utility}})
        for block in range(3):s.save(tmp_path/'runs'/model/f'block-{block}.json',{'median_ms':latency,'p95_ms':20,'peak_process_rss_bytes':200*1024**2})
    s.choose(SimpleNamespace(study=tmp_path),protocol)
    assert s.load(tmp_path/'winner-frozen.json')['winner']=='minilm'

def test_vectorized_group_calibration_matches_brute_force_reference():
    import ast
    path=ROOT/'calibration_stability.py'
    parsed=ast.parse(path.read_text(encoding='utf-8'))
    functions=[node for node in parsed.body if isinstance(node,ast.FunctionDef) and node.name in {'weights','critical_values','fit'}]
    import math
    namespace={'np':np,'s':s,'math':math}
    exec(compile(ast.Module(body=functions,type_ignores=[]),str(path),'exec'),namespace)
    positive=record(case(),[(.8,'good'),(.4,'bad')])
    negative=record(case('negative','neg','neg',parts=[],supported=False),[(.6,'bad')])
    rows=[positive,negative]
    fast=namespace['fit'](rows)
    brute=max((s.evaluate(rows,t) for t in s.cutoff_candidates(rows,'model')),
              key=lambda r:(r['metrics']['utility'],r['metrics']['macro_correct_empty'],r['metrics']['macro_complete'],r['cutoff']))['cutoff']
    assert fast==brute

def test_fresh_confirmation_settings_are_fixed_before_scoring():
    folder=ROOT/('final-confirmation' if (ROOT/'final-confirmation').exists() else 'fresh-inputs')
    settings=s.load(folder/'final-settings.json');cases=s.load(folder/'cases.json')
    assert settings['chosen_embedding']=='arctic'
    assert set(settings['models'])=={'minilm','arctic','e5','bm25'}
    assert len([c for c in cases if c['split']=='confirmation'])==58
    assert all(c['id'].startswith('fresh:') for c in cases if c['split']=='confirmation')

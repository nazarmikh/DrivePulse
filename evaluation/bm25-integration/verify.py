"""Evaluate actual serving rules without modifying frozen evaluation inputs."""
import json
from pathlib import Path
import sys
import importlib.util
import hashlib

ROOT=Path(__file__).resolve().parents[2]
WORK=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'backend/src'))
from drivepulse.knowledge.bm25 import BM25Index,BM25
from drivepulse.knowledge.corpus import reviewed_corpus
sources,chunks,fingerprint=reviewed_corpus(ROOT/'knowledge')
study=ROOT/'evaluation/embedding-comparison/expanded-study'
spec=importlib.util.spec_from_file_location('comparison_study',study/'study.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
class MemoryIndex(BM25Index):
    def __init__(self):self.configuration={'corpus_sha256':fingerprint}
    def _rows(self):return [(c,None) for c in chunks]
index=MemoryIndex()
all_results={}
maximum_error=0
for phase in ['inputs','fresh-inputs']:
    hashes=json.loads((study/phase/'inputs.sha256.json').read_text())
    for name,expected_hash in hashes.items():
        assert hashlib.sha256((study/phase/name).read_bytes()).hexdigest()==expected_hash, 'Changed frozen audit inputs'
    cases=json.loads((study/phase/'cases.json').read_text())
    # Formula parity applies before production applicability/rewrite rules.
    expected=module.bm25_scores(chunks,[c['query'] for c in cases],None)
    scorer=BM25(chunks)
    for case in cases:
        maximum_error=max(maximum_error,max(abs(a-b) for a,b in zip(expected[case['query']],scorer.scores(case['query']))))
    records=[]
    for case in cases:
        result=index.search(case['query'],case.get('top_k',5),case.get('drive_model'))
        records.append({'case':case,'ranking':[(p.score,p.chunk_id) for p in result.results],
                        'eligible':module.hardware_eligible(case['query'],chunks,__import__('drivepulse.knowledge.index',fromlist=['*']))})
        records[-1]['eligible']=[chunks[i]['chunk_id'] for i in records[-1]['eligible']]
    all_results[phase]={'all':module.evaluate(records,None,production=True),
                       'splits':{split:module.evaluate([r for r in records if r['case']['split']==split],None,production=True)
                                 for split in sorted({c['split'] for c in cases})}}
assert maximum_error<1e-12
output={'corpus_sha256':fingerprint,'formula_maximum_absolute_error':maximum_error,'datasets':all_results,
        'scope':'Already-inspected retrieval regression sets; not fresh unseen validation or generated-answer assessment'}
(WORK/'results.json').write_text(json.dumps(output,indent=2)+'\n',encoding='utf-8')
for key,value in all_results.items():
    for split,result in value['splits'].items():print(key,split,json.dumps(result['metrics']))
print('Formula maximum absolute difference',maximum_error)

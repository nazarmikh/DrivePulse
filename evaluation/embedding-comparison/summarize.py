"""Summarize frozen results; never tune settings or change relevance labels."""
import argparse
import json
from pathlib import Path
import hashlib

p=argparse.ArgumentParser();p.add_argument('--study',type=Path,required=True);a=p.parse_args()
def load(path):return json.loads(path.read_text(encoding='utf-8'))
root=a.study
cases=load(root/'cases.json')
test=[c for c in cases if c['split']=='test']
summary={'scope':'Offline retrieval and local CPU configurations, not generated-answer accuracy',
 'date':'2026-11-27','development_cases':sum(c['split']=='development' for c in cases),'test_cases':len(test),
 'test_supported':sum(bool(c['parts']) for c in test),'test_unsupported':sum(not c['parts'] for c in test),
 'protocol_sha256':hashlib.sha256((root/'protocol.json').read_bytes()).hexdigest(),
 'freeze':load(root/'settings-frozen.json'),'models':{},
 'recommendation':'Retain the current MiniLM model and 0.30 production cutoff. No tested alternative shows a sufficient full-pipeline quality/resource advantage in this bounded study.',
 'cautions':['Agent-authored labels; no independent human validation','Test shares the reviewed corpus and subjects with development; this measures wording generalization',
 'Complete expected-evidence coverage is stricter than answer correctness; two partial cases demand overlapping caveat sources',
 'Nonempty results for unsupported queries are candidate-passage false positives, not observed LLM hallucinations',
 'Hardware/topic guards remain fixed; an encoder cannot recover passages excluded by those guards',
 'Latencies compare deployable runtime configurations, not architecture alone','No test-driven cutoff changes were made']}
for model in ('minilm','arctic','jina','qwen'):
    directory=root/'runs'/model
    encoding=load(directory/'encoding.json')
    summary['models'][model]={
      'model_id':encoding['model_id'],'revision':encoding['revision'],'runtime':encoding['runtime'],
      'dimensions':encoding['dimensions'],'load_seconds':encoding['load_seconds'],
      'corpus_embedding_seconds':encoding['corpus_embedding_seconds'],
      'median_query_ms':encoding['query_latency_ms']['median'],'p95_query_ms':encoding['query_latency_ms']['p95'],
      'peak_rss_GiB':encoding['peak_process_rss_bytes']/1024**3,'model_files_MiB':encoding['model_files_bytes']/1024**2,
      'max_input_tokens_seen':encoding['max_input_tokens_seen'],
      'batch_padding_max_absolute_error':encoding['batch_padding_max_absolute_error'],
      'settings':load(directory/'settings.json'),
      **{f'{mode}_{split}':load(directory/f'{mode}-{split}.json')['metrics'] for mode in ('dense','hybrid') for split in ('development','test')},
    }
(root/'summary.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf-8')
for model,m in summary['models'].items():
    h=m['hybrid_test'];d=m['dense_test']
    print(f"{model}: hybrid {h['complete_supported']}/24, parts {h['part_hits']}/26, MRR {h['mrr_at_5']:.3f}, unsupported {h['unsupported_nonempty']}/12; dense {d['complete_supported']}/24; {m['median_query_ms']:.1f} ms; {m['peak_rss_GiB']:.2f} GiB")

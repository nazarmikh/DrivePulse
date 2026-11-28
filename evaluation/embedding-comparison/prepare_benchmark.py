"""Freeze inputs before candidate scoring. Only reviewed documents enter the run."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

parser = argparse.ArgumentParser()
parser.add_argument('--repo', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
args = parser.parse_args()
sys.path.insert(0, str(args.repo / 'backend/src'))
from drivepulse.knowledge.corpus import reviewed_corpus

out = args.output
out.mkdir(parents=True, exist_ok=True)
sources, chunks, corpus_hash = reviewed_corpus(args.repo / 'knowledge')
chunks.sort(key=lambda c: c['chunk_id'])
cases = []

def add(identity, query, parts, split='test', model=None, origin='new-agent-authored'):
    cases.append({'id': identity, 'split': split, 'origin': origin, 'query': query,
                  'drive_model': model, 'top_k': 5, 'parts': [[p] if isinstance(p,str) else p for p in parts]})

# Existing formerly-held-out cases are development evidence now, never fresh test data.
for name in ['knowledge/evaluation-questions.json', 'evaluation/retrieval-routing.json']:
    for c in json.loads((args.repo/name).read_text(encoding='utf-8')):
        add(name+':'+c['id'], c['query'], c['expected'], 'development', c.get('drive_model'), 'existing-inspected')
definition = json.loads((args.repo/'knowledge/coverage-evaluation.json').read_text(encoding='utf-8'))
for c in definition['cases']:
    if c['kind']=='structured':
        continue
    # These multi-call cases need union-of-evidence scoring, retained as a case.
    cases.append({'id':'coverage:'+c['id'],'split':'development','origin':'existing-inspected',
                  'calls':c['calls'], 'parts':[p['any_of'] for p in c['required_evidence']]})

F='drivepulse-feature-dictionary-v1:'
D='drivepulse-demo-evidence-v1:'
S='drivepulse-shap-contract-v1:'
M='drivepulse-model-card-v1:'
T='smartmontools-smartctl-7-5:'
# New development cases: select cutoffs only on this and inspected regression data.
for identity,query,parts in [
 ('nd01','For MG08ACA16TA, what amount of storage does the manufacturer specify?', ['toshiba-mg08-manual-r03:model-table']),
 ('nd02','What yearly data-transfer workload is MG07 rated for?', ['toshiba-mg07-manual-r02:workload']),
 ('nd03','How are an alert being saved and the score passing a cutoff different?', [D+'saved-status']),
 ('nd04','If I add only the largest attributions to the intercept, do I recover the score?', [S+'raw-log-odds']),
 ('nd05','Does a missing day differ from a reading that was actually zero?', [D+'missing-data']),
 ('nd06','Why does the thirty-day difference require an extra earlier observation?', [F+'delta-history']),
 ('nd07','Does a history indicator still count a row containing a blank measurement?', [F+'consecutive-history']),
 ('nd08','Could the raw spin-up-time number be converted directly to seconds?', [F+'smart-3', T+'vendor-units']),
 ('nd09','Which date is treated as today and which dates may I investigate?', [D+'exploration-window']),
 ('nd10','Do explanation reads rerun the predictor?', [S+'exact-references']),
 ('nd11','Are all 79 predictors direct sensor readings?', [F+'model-input']),
 ('nd12','Can a research score tell us the precise time left before a disk stops?', [M+'intended-use']),
 ('nd13','What is the shipping weight in kilograms of MG08ACA16TA?', []),
 ('nd14','Which retail shop sells MG07 for the lowest euro price?', []),
 ('nd15','What bolt tightening torque does MG08 need?', []),
 ('nd16','Which encryption password was configured on this disk?', []),
 ('nd17','What does SMART 251 measure?', []),
 ('nd18','Tell me the specifications of MG09ACA18TA.', []),
 ('nd19','How do I make a sourdough starter?', []),
 ('nd20','Which operating-system firmware file should I flash onto MG07?', []),
]: add(identity,query,parts,'development')

# New test cases are authored/frozen before any candidate output is inspected.
# This is a same-corpus paraphrase holdout, not independent human validation.
for identity,query,parts in [
 ('nt01','For MG07ACA14TA, is the documented capacity quoted using decimal or binary units?', ['toshiba-mg07-manual-r02:model-table']),
 ('nt02','What logical sector format belongs to the exact MG08ACA16TA suffix?', ['toshiba-mg08-manual-r03:model-table']),
 ('nt03','What ambient operating-temperature limits apply to the MG07 family?', ['toshiba-mg07-manual-r02:ambient-temperature']),
 ('nt04','How much annual workload does the MG08 documentation allow?', ['toshiba-mg08-manual-r03:workload']),
 ('nt05','Could a SMART attribute labelled Pre-fail be proof that the disk will imminently die?', [T+'pre-fail']),
 ('nt06','Who defines the conversion between a raw SMART number and its physical unit?', [T+'vendor-units']),
 ('nt07','Where would smartctl report the results of a drive self-test?', [T+'self-test']),
 ('nt08','Why can crossing the cutoff still leave the emitted research alert unset?', [D+'saved-status']),
 ('nt09','Is a below-cutoff result a guarantee of health for the coming week?', [M+'intended-use']),
 ('nt10','Does adding +1 SHAP mean adding one percentage point to the failure probability?', [S+'raw-log-odds']),
 ('nt11','Which exact version and snapshot must accompany a saved feature explanation?', [S+'exact-references']),
 ('nt12','How should the assistant distinguish an absent daily row, a NULL reading, and zero?', [D+'missing-data']),
 ('nt13','Why is April 15 present for calculations but absent from ordinary visible history?', [D+'exploration-window']),
 ('nt14','May I generalize the proportion of flagged demo disks to a production fleet?', [D+'demo-limits']),
 ('nt15','Is the shock-related SMART 191 sensor included among the prediction inputs?', [D+'telemetry-features']),
 ('nt16','If a calendar date is absent, what happens to the history-days-available run?', [F+'consecutive-history']),
 ('nt17','Can delta_30d stay valid if a day between its two endpoints is absent?', [F+'delta-history']),
 ('nt18','What do slope_7d and slope_30d do when one observation has a NULL value?', [F+'ols-slopes']),
 ('nt19','Is std_30d calculated as a sample or a population standard deviation?', [F+'rolling-aggregates']),
 ('nt20','How many adjacent transitions can positive_changes_7d examine?', [F+'positive-transitions']),
 ('nt21','Does NULL days_since_last_increase_30d mean the last rise happened today?', [F+'increase-recency']),
 ('nt22','Does SMART 199 UDMA CRC activity necessarily mean deterioration of disk media?', [F+'smart-199']),
 ('nt23','Can the loaded-hours raw counter be taken as a verified number of elapsed hours?', [F+'smart-222', T+'vendor-units']),
 ('nt24','Can a high SHAP contribution justify replacing a drive and establish the mechanical cause?', [S+'raw-log-odds', M+'limitations']),
 ('nt25','Which screw length and mounting-hole thread pitch does MG07 require?', []),
 ('nt26','What is the exact mass of MG08 in grams?', []),
 ('nt27','What is the current purchase price of an MG07 disk?', []),
 ('nt28','What spindle revolutions per minute does MG08ACA16TA have?', []),
 ('nt29','Which firmware revision fixes the head-parking bug on MG07?', []),
 ('nt30','What acoustic noise in decibels does the MG08 manual specify?', []),
 ('nt31','Which warranty serial number should I enter for this particular disk?', []),
 ('nt32','What does SMART 249 raw mean on Toshiba?', []),
 ('nt33','Show the specifications for MG10ACA20TE.', []),
 ('nt34','What is the cache size of the Samsung 990 PRO SSD?', []),
 ('nt35','Which train departs Kortrijk for Brussels next?', []),
 ('nt36','What colour is the casing of the MG07 drive?', []),
]: add(identity,query,parts)

ids={c['chunk_id'] for c in chunks}
for case in cases:
    for part in case['parts']:
        if not set(part) <= ids:
            raise ValueError(('Unknown expected passage',case['id'],part))
protocol={
 'version':'drivepulse-embedding-benchmark-v1','created_on':'2026-11-27',
 'corpus_sha256':corpus_hash,'passages':len(chunks),'source_count':len(sources),
 'candidate_order':['minilm','arctic','jina','qwen'],
 'threads':2,'batch_size':8,'precision':'float32','device':'CPU',
 'modes':['dense','hybrid'], 'top_k':5,
 'dense':'Original question vector versus every passage; no metadata gates or query rewriting; cosine ranking.',
 'hybrid':'Unmodified KnowledgeIndex.search, in-memory _rows and cached query embeddings; only MIN_COSINE varied in isolated scorer process.',
 'calibration':{'grid':[round(i/100,2) for i in range(0,96,2)],
 'objective':'max balanced mean of complete-supported-case rate and empty-unsupported-case rate; tie-break higher complete-case rate, higher part recall, higher MRR, then lower cutoff',
 'split':'development','test':'test scored only with frozen development settings'},
 'metrics':['complete evidence@5','required-part recall@5','MRR@5','unsupported nonempty rate'],
 'latency':'First document/query warmups, then 20 fixed supported development queries individually, three repetitions. No database I/O or network. Wall-clock median/p95; runtime-specific, not architecture-only comparison.',
 'memory':'Sample process RSS every 20ms, process high-water RSS on Windows when available; includes framework/runtime, not whole computer RAM.',
 'selection':'Prefer Pareto-efficient models; require meaningful retrieval improvement without increased unsupported-result rate before recommending replacement. Similar results favor simpler/faster existing runtime.',
 'limitations':['Agent-authored relevance labels, not human validation','Same corpus/topics across development and test; test measures new wording, not unseen domains','Existing formerly held-out cases are development-only','No answer-quality or LLM routing claims','Different runtimes confound inference-speed comparisons; this measures deployable configurations','A larger model cannot retrieve information missing from the corpus'],
}
for name,value in [('protocol.json',protocol),('cases.json',cases),('corpus.json',chunks)]:
    target=out/name
    body=(json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode()
    if target.exists() and target.read_bytes()!=body:
        raise ValueError(f'Frozen input conflict: {name}')
    target.write_bytes(body)
manifest={name:hashlib.sha256((out/name).read_bytes()).hexdigest() for name in ['protocol.json','cases.json','corpus.json']}
(out/'inputs.sha256.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'fingerprint':corpus_hash,'counts':{split:sum(c['split']==split for c in cases) for split in ['development','test']},'hashes':manifest}))

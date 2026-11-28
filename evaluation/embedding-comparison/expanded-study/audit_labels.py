"""Source-first pre-scoring label audit; preserve the original draft hashes."""
import hashlib
import json
from pathlib import Path

root=Path(__file__).resolve().parent
draft=root/'study';out=root/'study-reviewed'
def load(path):return json.loads(path.read_text(encoding='utf-8'))
cases=load(draft/'cases.json');needs=load(draft/'needs.json');protocol=load(draft/'protocol.json');corpus=load(draft/'corpus.json')
F='drivepulse-feature-dictionary-v1:';D='drivepulse-demo-evidence-v1:';T='smartmontools-smartctl-7-5:';M='drivepulse-model-card-v1:'
corrections=[]
unit_variants={3:[0,2],5:[2],9:[0,2],194:[0,1,2],198:[1,2],220:[0,1,2],222:[0,1,2],226:[0,1,2]}
specific_queries={
 ('smart-4',3):'Which exact start-stop feature field is cast directly to double?',
 ('smart-9',3):'Which exact power-on-time feature field is used, and is it normalized before inference?',
 ('smart-12',3):'What is the exact power-cycle event feature name and its input transformation?',
 ('smart-193',3):'What is the exact load-cycle feature field, and is it normalized or retained raw?',
 ('smart-194',3):'Which exact temperature raw feature is passed to the predictor, and is it normalized?',
 ('smart-196',3):'Which exact reallocation-event feature field is passed through as the current raw reading?',
 ('smart-198',3):'What is the exact offline-uncorrectable feature field and its input transformation?',
 ('smart-226',3):'Which exact load-in-time feature field is kept raw, and does it have a verified unit?',
}
for c in cases:
    if c['group'].startswith(F):
        short=c['group'].split(':',1)[1];variant=int(c['id'].rsplit('q',1)[1])
        if short.startswith('smart-'):
            attr=int(short.split('-')[1])
            if variant in unit_variants.get(attr,[]):
                c['parts'][0].append(T+'vendor-units')
                corrections.append({'id':c['id'],'change':'Accept the generic vendor-unit warning as sufficient for a unit-certainty question, not only the specific feature row.'})
            if (short,variant) in specific_queries:
                c['query']=specific_queries[short,variant]
                corrections.append({'id':c['id'],'change':'Ask for the exact field as well as preprocessing so generic repeated raw-input boilerplate is not falsely labelled insufficient.'})
    if c['id']==D+'telemetry-features:q2':
        c['parts']=[[D+'telemetry-features',T+'vendor-units'],[D+'telemetry-features',M+'intended-use']]
        corrections.append({'id':c['id'],'change':'Represent physical-unit certainty and physical-cause inference as two claims. The dataset passage supports both; the separate caveat sources each support one.'})
ids={c['chunk_id'] for c in corpus}
for c in cases:
    assert all(set(part)<=ids for part in c['parts'])
    assert len(c['query'])<=512
    # A sufficient passage must not simultaneously receive contextual-only grade.
    sufficient=set(x for part in c['parts'] for x in part)
    c['contextual']=[x for x in c['contextual'] if x not in sufficient]
protocol['label_audit']='Source-first pre-scoring corrections are recorded in label-audit.json. No candidate output was used to revise labels.'
audit={'stage':'before any v2 model scoring','reviewer':'same author, source-first self-audit; not independent human review',
       'original_input_hashes':load(draft/'inputs.sha256.json'),'corrections':corrections}
out.mkdir(parents=True,exist_ok=True)
for name,value in [('protocol.json',protocol),('cases.json',cases),('needs.json',needs),('corpus.json',corpus),('label-audit.json',audit)]:
    body=(json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode();path=out/name
    if path.exists() and path.read_bytes()!=body:raise ValueError('Audited input conflict')
    path.write_bytes(body)
hashes={name:hashlib.sha256((out/name).read_bytes()).hexdigest() for name in ['protocol.json','cases.json','needs.json','corpus.json','label-audit.json']}
(out/'inputs.sha256.json').write_text(json.dumps(hashes,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'label_corrections':len(corrections),'hashes':hashes}))

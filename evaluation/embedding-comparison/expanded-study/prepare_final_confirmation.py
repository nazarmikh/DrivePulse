"""Freeze a fresh wording check for the grouped-CV recommendation, without tuning."""
import hashlib
import json
from pathlib import Path
import study as s

root=Path(__file__).resolve().parent;previous=root/'study-reviewed';out=root/'final-confirmation'
protocol=s.load(previous/'protocol.json');needs=s.load(previous/'needs.json');corpus=s.load(previous/'corpus.json')
F='drivepulse-feature-dictionary-v1:';D='drivepulse-demo-evidence-v1:';M='drivepulse-model-card-v1:';S='drivepulse-shap-contract-v1:';T='smartmontools-smartctl-7-5:'
questions={
 T+'vendor-units':'Why should I distinguish the manufacturer health score from the unprocessed register it reports?',
 T+'pre-fail':'A disk attribute is classified as Pre-fail but I have not checked its value against the vendor limit. What can that label establish?',
 T+'self-test':'Can the smartctl utility provide device self-test results as evidence separate from the predictor?',
 M+'intended-use':'What does the research model estimate, and can its output be read as remaining lifetime or a calibrated chance?',
 M+'limitations':'Would a flagged research example prove that replacing hardware saves money or that the disk previously underwent repair?',
 M+'strict-slope':'Under the corrected slope contract, are feature identities preserved and when must a trend value become NULL?',
 F+'smart-3':'Do we have evidence for converting the raw spin-up timing measurement into milliseconds?',
 F+'smart-4':'Which model input corresponds to start-stop activity and what numeric representation is used for it?',
 F+'smart-5':'What caveat applies when describing the current reading for reallocated sectors?',
 F+'smart-9':'Is the power-on-hours field a proven decoding of Toshiba physical elapsed time?',
 F+'smart-12':'Which input represents power-cycle events, and does it use the current raw reading?',
 F+'smart-192':'Does the raw power-off-retract event reading tell us that a repair happened?',
 F+'smart-193':'What happens to decreases in the raw head load-cycle measurement?',
 F+'smart-194':'Is the temperature-labelled sensor reading definitely unpacked into degrees Celsius?',
 F+'smart-196':'What raw field represents reallocation events, and what vendor qualification accompanies it?',
 F+'smart-197':'Should the pending-sector reading be understood as a state or an always-increasing lifetime counter?',
 F+'smart-198':'Which field represents offline uncorrectable errors and what kind of raw state does the dictionary describe?',
 F+'smart-199':'Could an interface checksum-error reading be mistaken for evidence of recording-media damage?',
 F+'smart-220':'What known physical scale can be attached to the disk-shift measurement?',
 F+'smart-222':'Does the loaded-hours field establish an exact physical elapsed-duration conversion?',
 F+'smart-226':'Can the load-in timer raw number be interpreted in a verified time unit?',
 F+'consecutive-history':'How are consecutive available dates counted, including a date whose measurement happens to be NULL?',
 F+'delta-history':'Why can an endpoint-change feature be unavailable even if readings exist at both endpoints?',
 F+'ols-slopes':'What makes a calendar-based linear slope valid, and what units does the coefficient retain?',
 F+'rolling-aggregates':'For a rolling window with missing measurements, which values enter mean, maximum and sample variability?',
 F+'positive-transitions':'Does the rising-change statistic count all adjacent pairs, and what happens to negative or NULL differences?',
 F+'increase-recency':'When no finite upward step exists in the available consecutive window, what is the age-of-last-rise feature?',
 F+'model-input':'What distinguishes the 79 saved input fields from the raw measurement list, especially capacity and shock telemetry?',
 S+'raw-log-odds':'To reconstruct a stored score, do we need the fitted baseline and every signed contribution before applying sigmoid?',
 S+'exact-references':'How can we ensure a stored attribution belongs to exactly the prediction and pipeline being investigated?',
 D+'saved-status':'If a high score crossed its family cutoff but the saved alert is false, may we conclude cooldown caused that?',
 D+'exploration-window':'Which historical day anchors the demo, and how does the warm-up observation differ from visible history?',
 D+'missing-data':'How should the assistant handle a missing daily record versus a present blank reading or a measured zero?',
 D+'telemetry-features':'Why can an investigator view the shock reading without seeing a matching model attribution?',
 D+'demo-limits':'What prevents this selected historical investigation set from being treated as live, representative fleet monitoring?',
}
for family,capacity,revision in [('MG07',14,'r02'),('MG08',16,'r03')]:
    prefix=f'toshiba-{family.lower()}-manual-{revision}:';model=f'{family}ACA{capacity}TA'
    questions[prefix+'model-table']=f'What capacity convention, sector layout and interface are attached to the exact {model} product code?'
    questions[prefix+'ambient-temperature']=f'What limits apply to the surrounding air while {model} operates, rather than the SMART register encoding?'
    questions[prefix+'workload']=f'For {model}, what yearly data-traffic amount is rated and which host operations make up that workload?'
assert set(questions)=={n['id'] for n in needs}
cases=[c for c in s.load(previous/'cases.json') if c['split']=='development']
for n in needs:
    sufficient=[n['id']]
    if n['id'] in {F+f'smart-{x}' for x in [3,5,9,194,220,222,226]}:sufficient.append(T+'vendor-units')
    cases.append({'id':'fresh:'+n['id'],'group':n['id'],'category':n['category'],'split':'confirmation',
      'query':questions[n['id']],'parts':[sufficient],'contextual':[],'drive_model':None,'top_k':5,'supported':True})
negatives={
 'mass':'How many kilograms should the MG08 chassis weigh?',
 'rpm':'At what revolutions-per-minute rate does the MG07 spindle turn?',
 'cache':'How much onboard DRAM buffer is in the MG08?',
 'noise':'What is the stated seek-noise rating in decibels for MG07?',
 'torque':'What bolt-tightening force in newton metres is approved for MG08 mounting?',
 'dimensions':'What are the enclosure width and height of MG07 in millimetres?',
 'voltage':'Which amperage does MG08 draw while spinning up?',
 'vibration':'What numerical shock tolerance in G is rated for MG07?',
 'humidity':'Which upper relative-humidity percentage is approved for MG08?',
 'firmware':'What exact firmware build should I flash on MG07 to fix a parking defect?',
 'price':'What euro price is a distributor asking for MG08 today?',
 'warranty':'What is the RMA reference for the warranty return of this MG07 serial?',
 'rack':'Which server bay physically holds the MG08 with serial 1234?',
 'password':'What ATA security password is programmed on this MG07?',
 'commands':'Which exact site-approved RAID command is used to remove MG08?',
 'partition':'What filesystem UUID belongs to this MG07 partition?',
 'service':'Which support technician owns the maintenance ticket for this MG08?',
}
old={c['group']:c for c in cases if not c['supported']}
for key,q in negatives.items():
    c=old['negative:'+key]
    cases.append({**c,'id':'fresh:negative:'+key,'split':'confirmation','query':q})
stability=s.load(previous/'calibration-stability.json')
frozen={'scope':'Fresh query-wording confirmation after an explicitly exploratory calibration-stability analysis. No new model or cutoff selected here.',
 'chosen_embedding':stability['resource_tiebreak_recommendation'],'models':['minilm','arctic','e5','bm25'],
 'cutoffs':{m:stability['models'][m]['median_fold_cutoff'] for m in ['minilm','arctic','e5','bm25']},
 'stability_result_sha256':s.sha(previous/'calibration-stability.json'),
 'decision_criteria':protocol['metrics'],'independent_human_labels':False,
 'acceptance':'Report all fresh results transparently. A deficit exceeding 0.02 utility flags the recommendation as unstable; no further winner/threshold search using these questions.'}
protocol={**protocol,'candidates':['minilm','arctic','e5'],'fresh_confirmation':frozen}
out.mkdir(parents=True,exist_ok=True)
for name,value in [('protocol.json',protocol),('cases.json',cases),('corpus.json',corpus),('final-settings.json',frozen)]:
    body=(json.dumps(value,indent=2,ensure_ascii=False)+'\n').encode();target=out/name
    if target.exists() and target.read_bytes()!=body:raise ValueError('Fresh confirmation input conflict')
    target.write_bytes(body)
hashes={name:s.sha(out/name) for name in ['protocol.json','cases.json','corpus.json','final-settings.json']}
s.save(out/'inputs.sha256.json',hashes)
print(json.dumps({'chosen_before_fresh_scoring':frozen['chosen_embedding'],'new_confirmation_cases':58,'hashes':hashes}))

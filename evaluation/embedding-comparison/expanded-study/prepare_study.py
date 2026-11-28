"""Freeze a corpus-wide, claim-labelled study before looking at new model scores."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import sys

p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
sys.path.insert(0,str(a.repo/'backend/src'))
from drivepulse.knowledge.corpus import reviewed_corpus
_,chunks,fingerprint=reviewed_corpus(a.repo/'knowledge')
chunks.sort(key=lambda c:c['chunk_id'])
by_id={c['chunk_id']:c for c in chunks}
F='drivepulse-feature-dictionary-v1:';D='drivepulse-demo-evidence-v1:';M='drivepulse-model-card-v1:';S='drivepulse-shap-contract-v1:';T='smartmontools-smartctl-7-5:'
needs=[]
def need(cid,category,queries,alternatives=(),context=()):
    assert len(queries)==4
    needs.append({'id':cid,'category':category,'queries':queries,'parts':[[cid,*alternatives]],
                  'contextual':list(context),'label_evidence':by_id[cid]['text'],
                  'label_review':'Source-first self-review: each variant asks a fact/caveat stated in the quoted evidence. No independent human adjudication.'})

for family,cap,revision in [('MG07',14,'r02'),('MG08',16,'r03')]:
    exact=f'{family}ACA{cap}TA';prefix=f'toshiba-{family.lower()}-manual-{revision}:'
    need(prefix+'model-table','hardware',[
      f'Which interface, capacity and logical sector format are listed for {exact}?',
      f'For {family}, what interface and sector layout accompany its {cap}-terabyte capacity?',
      f'I have {exact}. Is its capacity decimal TB, and is this exact suffix 4Kn or 512e?',
      f'Does the {exact} row describe the same sector arrangement as the TE variant? What does it actually list?',
    ])
    need(prefix+'ambient-temperature','hardware',[
      f'What ambient temperature range is allowed for {exact}, and is it a SMART 194 decoding rule?',
      f'Which surrounding-air temperature limits apply to {family}? Is condensation allowed?',
      f'How hot or cold may the air around {exact} be during operation?',
      f'Can the operating-temperature specification for {family} tell me how to unpack its raw thermometer reading?',
    ])
    need(prefix+'workload','hardware',[
      f'What annual workload rating applies to {exact}, and what kinds of host traffic count?',
      f'For {family}, does the yearly workload allowance include read and verification commands as well as writes?',
      f'How much data activity per year is {exact} rated for? Does that promise a particular lifespan?',
      f'When the {family} manual gives a TB/year rating, which operations are included in that total?',
    ])

need(T+'vendor-units','interpretation',[
 'Who defines raw SMART physical units, and are raw values the same as normalized values?',
 'Does smartctl compute the manufacturer health indicator, or report values from the disk?',
 'Can I turn an unprocessed health-register reading into a physical measurement using the SMART standard alone?',
 'Is a familiar attribute label enough to prove how a Toshiba drive encodes the number it returns?',
],context=[F+'smart-3',F+'smart-194'])
need(T+'pre-fail','diagnostics',[
 'Does the Pre-fail SMART type alone mean that failure is imminent?',
 'How does the device normalized-value threshold differ from our model alert cutoff?',
 'The health report labels a field Pre-fail. Is that by itself proof the disk will break soon?',
 'For the manufacturer failure threshold, which reported value is compared with it?',
])
need(T+'self-test','diagnostics',[
 'Can smartctl run a device self-test and report its result log?',
 'Where can a technician inspect drive self-test evidence using smartctl?',
 'Which diagnostic capability supplies device test logs rather than a model risk estimate?',
 'Does the smartctl self-test reference itself prescribe automatic replacement or establish vendor raw units?',
])
need(M+'intended-use','model_scope',[
 'What does the seven-day LightGBM research score mean, and is it a failure probability?',
 'Does the retained HDD predictor estimate remaining useful life?',
 'If the number is very high, can I read it as the percentage chance this disk dies within a week?',
 'Can this prediction and its inputs prove the physical failure cause or prescribe maintenance?',
],context=[M+'limitations',S+'raw-log-odds'])
need(M+'limitations','model_scope',[
 'Does a public recorded failure establish that the disk was repaired or produce proven financial savings?',
 'Can research flags alone determine which disks to replace?',
 'What evidence supports a claim that acting on this score will save money?',
 'Do the available research records establish maintenance history or the causal benefit of an intervention?',
],context=[M+'intended-use',S+'raw-log-odds'])
need(M+'strict-slope','feature_engineering',[
 'Did the strict-slope NULL correction change the ordered list of 79 inputs?',
 'What finite-value and calendar-history requirements accompany the strict slope correction?',
 'If one of the seven observations is nonfinite, what should the corrected slope contain?',
 'Does verifying exported feature snapshots prove that a production raw-data feature pipeline exists?',
],alternatives=[F+'ols-slopes'],context=[F+'model-input'])

raw={
3:('spin-up timer','vendor-specific raw time, milliseconds unverified',[
 'Does SMART 3 have a verified millisecond unit or a vendor-specific raw time encoding?',
 'How is the current spin-up-time raw measurement supplied to the model?',
 'Can I safely read the spin-up timer number as milliseconds?',
 'Are we rescaling the raw spin-up timing register, or using its present number directly?',]),
4:('start-stop count','event count, approximate usage counter',[
 'What is SMART 4 start-stop count, and is its current raw value normalized?',
 'Which current-value input represents start and stop events?',
 'How does the prediction input represent the number of spindle starts and stops?',
 'Is the start-stop usage measurement cast directly to a floating-point feature?',]),
5:('reallocated sectors','sector-count-like, vendor encoding dependence',[
 'How is SMART 5 reallocated-sectors raw represented, and what is its unit caveat?',
 'Does the reallocated-sector feature use a normalized health value or the raw number?',
 'Can I treat the retired-sector reading as an independently decoded physical count?',
 'What number enters the predictor for already reallocated sectors, and is vendor dependence retained?',]),
9:('power-on time','nominal hours, vendor encoding unverified',[
 'Is SMART 9 power-on-hours raw an independently verified physical-hours encoding?',
 'How is the current power-on-time reading converted into a model feature?',
 'Does the hours label prove the raw powered-on duration is decoded correctly for Toshiba?',
 'Is the power-on usage register normalized before inference?',]),
12:('power-cycle count','event count',[
 'What does the SMART 12 power-cycle raw feature represent?',
 'How is the current power-cycle count supplied to the predictor?',
 'Which feature records how often power has been cycled, without a health-score normalization?',
 'Does the power-cycle event input use the observed raw value cast to double?',]),
192:('power-off retract count','vendor event encoding, not proof of repair',[
 'What is SMART 192 power-off-retract raw, and does it establish repair?',
 'Does the power-off retract counter prove a maintenance intervention took place?',
 'How does the predictor consume the raw power-loss head-retract event reading?',
 'Can a change in the power-off retract register be interpreted as evidence the disk was fixed?',]),
193:('load-cycle count','cycle count, decreases retained',[
 'What does SMART 193 load-cycle raw measure, and are decreases cleaned?',
 'How are downward changes in the load-cycle count handled?',
 'If the head load-cycle register falls, does preprocessing force it to keep increasing?',
 'Is the load-cycle measurement normalized or passed through as its current raw number?',]),
194:('temperature-like raw reading','commonly Celsius, firmware packing unverified',[
 'Is SMART 194 raw temperature guaranteed to be Celsius on the supported firmware?',
 'What caveat applies to interpreting the raw temperature-like model input?',
 'Can I use the familiar temperature field name to prove its physical unit and bit packing?',
 'Are the raw thermometer readings decoded or normalized before the predictor receives them?',]),
196:('reallocation events','event count, vendor-specific details',[
 'What is SMART 196 reallocation-event count in the feature dictionary?',
 'How is the current reallocation-event raw register encoded as a model input?',
 'Does the relocation-event count retain vendor-specific interpretation details?',
 'Are reallocation events supplied as the current raw reading or as a normalized health score?',]),
197:('pending-sector state','sector-count-like state, not guaranteed cumulative',[
 'Is SMART 197 pending sectors a guaranteed cumulative counter?',
 'What is the interpretation caveat for the current pending-sector raw feature?',
 'Must the waiting-to-be-reassessed sector reading always rise, or is it a state rather than a lifetime total?',
 'How does the pending-sector state enter the model, and does the dictionary establish a physical diagnosis?',]),
198:('offline uncorrectable state','vendor-dependent error/sector-count-like state',[
 'What is SMART 198 offline-uncorrectable raw and its encoding limitation?',
 'Does the offline-uncorrectable model input have a universal verified unit?',
 'How should I describe the uncorrectable-offline reading without inventing a Toshiba physical conversion?',
 'Is the offline uncorrectable error state normalized before scoring?',]),
199:('interface CRC events','interface error events, not necessarily media degradation',[
 'Does SMART 199 UDMA CRC raw necessarily mean media deterioration?',
 'What does the interface CRC error-event feature describe?',
 'Can link-level checksum errors alone establish damage to the recording surface?',
 'Is the UDMA error-event raw reading interpreted as a physical failure diagnosis?',]),
220:('disk shift','vendor-specific measurement, unknown unit',[
 'What physical unit is established for SMART 220 disk-shift raw?',
 'What uncertainty does the dictionary retain for the disk-shift measurement?',
 'Can I convert the platter-shift reading to a known physical distance?',
 'Is the disk-shift register interpreted in verified physical units, or retained as a vendor-specific raw feature?',]),
222:('loaded-hours usage','usage-like raw counter, uncertain vendor details',[
 'Is SMART 222 loaded-hours raw independently verified as elapsed physical hours?',
 'What caveat accompanies the loaded-hours usage counter?',
 'Does a raw increase in the loaded-duration register prove that exact amount of wall-clock time passed?',
 'How is loaded-hours usage supplied to the predictor without claiming its vendor encoding is decoded?',]),
226:('load-in time','vendor-specific raw time, unknown units',[
 'What physical unit is established for SMART 226 load-in-time raw?',
 'How does the dictionary qualify the load-in-time value?',
 'Can the loading-time register be safely converted to seconds from its name?',
 'Is the head load-in timing measurement kept raw or decoded into a known unit?',]),
}
for attr,(_,_,queries) in raw.items():need(F+f'smart-{attr}','raw_smart',queries,context=[T+'vendor-units'])

need(F+'consecutive-history','feature_engineering',[
 'How is history_days_available defined and when do the seven- and thirty-day indicators turn on?',
 'Does a missing calendar date reset consecutive history even if older rows exist?',
 'Can a present daily observation with a NULL measurement still count towards the history run?',
 'Does having enough observed dates by itself guarantee a finite OLS slope?',
],context=[D+'missing-data',F+'ols-slopes'])
need(F+'delta-history','feature_engineering',[
 'What endpoints and consecutive-date rules define delta_1d, delta_7d and delta_30d?',
 'Why does a thirty-day endpoint difference require 31 observation dates?',
 'Can the end-to-end change stay valid when one intervening day is absent?',
 'Are downward endpoint differences removed as if they meant a repair?',
],context=[D+'exploration-window'])
need(F+'ols-slopes','feature_engineering',[
 'What calendar windows and finite-measurement requirements define the seven- and thirty-day OLS slopes?',
 'Does the trend fit use calendar days or the positions of whichever rows happen to be present?',
 'What happens to a weekly trend coefficient if one of its required readings is missing?',
 'Are the fitted slope units raw encoding per day or SHAP log-odds?',
],context=[M+'strict-slope'])
need(F+'rolling-aggregates','feature_engineering',[
 'How do rolling means, maxima and sample standard deviations treat NULL readings?',
 'Which dates are included in a seven-day aggregate and in a thirty-day aggregate?',
 'Does the variability calculation divide by the sample count minus one?',
 'What does a rolling window return when all readings are NULL, or when variability has only one finite reading?',
])
need(F+'positive-transitions','feature_engineering',[
 'How many adjacent transitions can positive_changes_7d and positive_changes_30d count?',
 'Does a positive-change feature count rises between neighboring readings or just the endpoint difference?',
 'Is a pair containing a blank reading counted as a measured zero change?',
 'How are negative adjacent changes handled in the rising-event counts?',
])
need(F+'increase-recency','feature_engineering',[
 'What does days_since_last_increase_30d return when no positive finite adjacent change is available?',
 'Does an absent observation restart the run used to locate the last rise?',
 'Can a NULL last-increase age be read as zero days since a rise?',
 'What is the allowed day-age range of the latest positive step within the trailing window?',
])
need(F+'model-input','model_scope',[
 'How many ordered model features exist and are capacity or SMART 191 among them?',
 'Is hardware model identity represented categorically with a saved category order?',
 'Are the predictor inputs just sensor readings, or do they include history indicators and the hardware category?',
 'Does checking an exported snapshot mean the application can generate production features from arbitrary raw data?',
],context=[D+'telemetry-features'])
need(S+'raw-log-odds','shap',[
 'How do the baseline, all 79 SHAP contributions and sigmoid reconstruct the stored score?',
 'Can only the largest five feature attributions reconstruct the complete prediction?',
 'Does a positive attribution add percentage points, or act on the raw model margin?',
 'Can the decomposition of model output establish the mechanical cause or prescribe maintenance?',
],context=[M+'intended-use'])
need(S+'exact-references','shap',[
 'Which prediction, snapshot, model and pipeline references bind a stored explanation?',
 'Does opening an explanation trigger new SHAP computation or inference?',
 'What should happen if an explanation matching the exact saved prediction cannot be found?',
 'Which version and checksum links prevent attaching an old explanation to a different scored snapshot?',
])
need(D+'saved-status','dataset',[
 'Is a model threshold crossing the same record as an emitted operational research alert?',
 'Can missing emission be taken as proof the alert was suppressed by cooldown?',
 'Does the saved day contain enough resumable state to replay the original alert stream?',
 'Which parts of alert state are unknown when cooldown suppression was not exported?',
])
need(D+'exploration-window','dataset',[
 'What is historical today, which telemetry dates are visible, and what is the warm-up date?',
 'Does requesting a longer normal SMART history reveal the warm-up row?',
 'Can this fixed snapshot supply an earlier daily prediction or replay the fleet each day?',
 'Why is an older observation available for a thirty-day endpoint calculation but absent from ordinary exploration?',
])
need(D+'missing-data','dataset',[
 'How do absent dates, present NULL measurements and actual zero readings differ?',
 'Are missing daily observations interpolated or filled with placeholder rows?',
 'If there is no value for a day, may the assistant replace it with zero?',
 'Does an incomplete measurement history establish that the disk is healthy or physically broken?',
])
need(D+'telemetry-features','dataset',[
 'How do the 16 stored SMART measurements differ from the model snapshot and its SHAP features?',
 'Why is SMART 191 available for investigation but absent from model feature contributions?',
 'Can a sensor field name by itself prove its physical unit or a failure cause?',
 'Are observed raw records, engineered inputs and attribution scores interchangeable evidence?',
],context=[F+'model-input'])
need(D+'demo-limits','dataset',[
 'Is the fixed-date investigation sample a representative live fleet?',
 'Does all flagged in this export mean every drive in the complete raw fleet?',
 'May the assistant inspect later failure outcomes or infer a maintenance action from research flags?',
 'What happens when the requested source, drive, date or snapshot does not match the stored context?',
])
assert {n['id'] for n in needs}==set(by_id)

# Several alternative passages legitimately cover the same claim. Resolve them
# query-by-query, rather than requiring two redundant caveat sources.
alternatives={
 (M+'intended-use',2):[M+'limitations'],(M+'intended-use',3):[M+'limitations',S+'raw-log-odds'],
 (M+'limitations',1):[S+'raw-log-odds'],
 (M+'strict-slope',0):[],(M+'strict-slope',3):[F+'model-input'],
 (F+'model-input',0):[D+'telemetry-features'],(F+'model-input',3):[M+'strict-slope'],
 (D+'telemetry-features',1):[F+'model-input'],
 (D+'telemetry-features',2):[T+'vendor-units',M+'intended-use'],
 (S+'raw-log-odds',3):[M+'intended-use',M+'limitations'],
}
# Remove broad group-level alternatives where they do not answer every variant.
for n in needs:
    if n['id']==M+'strict-slope':n['parts']=[[M+'strict-slope']]

negative_groups=[
 ('mass','hardware', ['What is the mass in grams of MG07ACA14TA?','How heavy is an MG08ACA16TA disk?','What shipping weight should I quote for MG07?','Which weight does the reviewed MG08 passage specify?']),
 ('rpm','hardware', ['What spindle RPM is specified for MG08ACA16TA?','How many rotations per minute does MG07 run at?','Which revolutions-per-minute rating is given for MG08?','What rotational speed is documented for MG07?']),
 ('cache','hardware', ['What is the buffer cache size of MG07?','How many MiB of cache does MG08 have?','Which cache-memory capacity is specified for MG07ACA14TA?','Tell me the onboard buffer size of MG08ACA16TA.']),
 ('noise','hardware', ['What acoustic noise level in dB is documented for MG07?','Which sound-pressure rating applies to MG08?','How loud is MG07 when seeking?','Give the reviewed decibel figure for MG08ACA16TA.']),
 ('torque','hardware', ['What mounting screw torque in Nm is specified for MG07?','How tightly should I torque the MG08 mounting bolts?','Which tightening torque belongs to MG07ACA14TA?','What newton-metre value applies when attaching MG08?']),
 ('dimensions','hardware', ['What exact height, width and depth does MG07 have?','Give the measured enclosure dimensions of MG08.','What case thickness in millimetres does MG07 specify?','Which physical dimensions are in the reviewed MG08 passages?']),
 ('voltage','hardware', ['What supply-voltage tolerance is specified for MG07?','How many watts does MG08 consume when seeking?','Which idle-power wattage is documented for MG07?','What spin-up current in amperes does MG08 require?']),
 ('vibration','hardware', ['Which operating-vibration rating in G applies to MG07?','What shock tolerance is documented for MG08?','What vibration frequency range can MG07 tolerate?','Give the reviewed non-operating shock rating of MG08.']),
 ('humidity','hardware', ['What relative-humidity percentage range is specified for MG07?','Which numerical humidity limits apply to MG08?','How high may relative humidity be for MG07, as a percentage?','Give the lower percentage humidity limit of MG08.']),
 ('firmware','operations', ['Which firmware image should I install on MG07?','What firmware revision fixes a head-parking bug on MG08?','Which exact update filename is approved for MG07ACA14TA?','What firmware download checksum belongs to MG08ACA16TA?']),
 ('price','operations', ['What is the current purchase price of MG07?','Which retailer sells MG08 for the lowest euro amount?','How much would replacing MG07 cost today?','Give the live retail price of MG08ACA16TA.']),
 ('warranty','operations', ['What is the warranty expiry date for serial 1234 on MG07?','Which RMA case number belongs to this MG08 disk?','Has the supplier accepted the warranty claim for MG07?','What replacement shipment tracking code belongs to this MG08?']),
 ('rack','operations', ['Which rack and bay contain this MG07 disk?','What datacenter aisle houses MG08 serial 1234?','Give the physical rack position of MG07 serial 5678.','In which server slot is MG08 serial 5678 installed?']),
 ('password','operations', ['What disk-encryption password is set on MG07?','Which security key unlocks this MG08?','Show the ATA user password of MG07.','What secret should I enter to unlock MG08?']),
 ('commands','operations', ['Which exact command safely replaces MG07 in our RAID controller?','What vendor-specific hot-swap procedure should I run for MG08?','Which exact RAID-controller command removes this MG07 from the array?','Give the approved site-specific procedure to rebuild the MG08 array.']),
 ('partition','operations', ['Which filesystem and partition UUID are stored on this MG07?','What is the partition table of this MG08 disk?','Which mount point is assigned to the MG07 filesystem?','What volume label belongs to MG08 serial 1234?']),
 ('service','operations', ['What is the current supplier support telephone number for MG07?','Which technician is assigned to the MG08 service ticket?','What is the helpdesk ticket status for this MG07?','Who approved the maintenance appointment for MG08?']),
 ('unitconversion','physical_decoding', ['What exact Toshiba bit mask converts SMART 194 raw to degrees?','Which exact multiplier turns the MG07 SMART 226 register into seconds?','Give the verified Toshiba SMART 220 conversion factor in millimetres.','Which firmware-specific byte layout converts SMART 222 to physical hours?']),
]
# Conversion questions are supported uncertainty questions, not unsupported facts.
# Keep this group separate as abstention-with-caveat stress, never label empty.
conversion=negative_groups.pop()
cases=[]
for n in needs:
    # Rotate wording positions so splits are not simply direct vs colloquial.
    order=list(range(4));random.Random(int(hashlib.sha256(n['id'].encode()).hexdigest()[:8],16)).shuffle(order)
    for position,variant in enumerate(order):
        parts=[list(n['parts'][0])]
        if (n['id'],variant) in alternatives:parts=[[n['id'],*alternatives[n['id'],variant]]]
        case={'id':n['id']+f':q{variant}','group':n['id'],'category':n['category'],
              'split':['development','selection','confirmation','confirmation'][position],
              'query':n['queries'][variant],'parts':parts,'contextual':n['contextual'],'drive_model':None,'top_k':5,'supported':True}
        cases.append(case)
for identity,category,queries in negative_groups:
    order=list(range(4));random.Random('negative:'+identity).shuffle(order)
    for position,variant in enumerate(order):
        cases.append({'id':f'negative:{identity}:q{variant}','group':'negative:'+identity,'category':category,
         'split':['development','selection','confirmation','confirmation'][position],
         'query':queries[variant],'parts':[],'contextual':[],'drive_model':None,'top_k':5,'supported':False})

# Physical decoding questions have a useful, explicit uncertainty answer.
for i,q in enumerate(conversion[2]):
    specific=[F+'smart-194',F+'smart-226',F+'smart-220',F+'smart-222'][i]
    cases.append({'id':f'caveat:{i}','group':'caveat-conversion','category':'caveats','split':'stress',
     'query':q,'parts':[[T+'vendor-units',specific]],'contextual':[],'drive_model':None,'top_k':5,'supported':True})
for identity,q in [
 ('other-family','Give specifications for MG09ACA18TA'),('other-vendor','Give Samsung SSD specifications'),
 ('unknown-smart','Explain SMART 250 raw'),('two-models','Give details for MG07 and MG08'),
 ('weather','Will it rain in Belgium tomorrow?'),('recipe','How do I bake a lemon cake?'),
]:
    cases.append({'id':'control:'+identity,'group':'control:'+identity,'category':'control','split':'control',
     'query':q,'parts':[],'contextual':[],'drive_model':None,'top_k':5,'supported':False})

protocol={
 'version':'drivepulse-embedding-selection-v2','date':'2026-11-27','corpus_sha256':fingerprint,
 'candidates':['minilm','arctic','bge','e5','jina','qwen'],'lexical_baseline':'BM25 k1=1.2 b=0.75',
 'primary_mode':'Cosine ranking with explicit hardware applicability only; no topic gates, SMART gates, lexical bonuses or query rewriting.',
 'secondary_mode':'Unmodified production KnowledgeIndex.search; only its cutoff may be calibrated in an isolated evaluator.',
 'metrics':{'quality':'0.50 * category-macro claim-complete@5 after cutoff + 0.25 * category-macro nDCG@5 before cutoff + 0.25 * category-macro correct-empty rate on hard unsupported questions',
  'graded_relevance':'grade 2: sufficient for a required claim; grade 1: explicitly annotated useful context; grade 0: unlabelled or irrelevant. No redundant sources required.',
  'recall':'All claim groups must have a sufficient alternative in the top five; alternatives are accepted as OR.',
  'controls':'Easy out-of-domain/hardware/SMART rejections and exact-unit caveats reported separately, never inflate primary selection.'},
 'calibration':'Development only. Candidate cutoffs are midpoints of distinct top-five development scores, plus endpoints. Maximize primary utility; tie-break correct-empty rate, complete-claim coverage, then higher cutoff.',
 'selection':'Choose the highest selection-split primary utility among resource-admissible encoders. Within 0.01 absolute utility of the maximum, prefer the lowest median latency across three fresh-process blocks; remaining ties lower peak RSS then model ID. BM25 is a comparator, not an embedding candidate.',
 'admissibility':{'p95_query_ms_max':1000,'peak_process_rss_GiB_max':8,'correct_finite_normalized_embeddings':True,'no_paid_embedding_api':True},
 'confirmation':'Freeze selected model, all cutoffs and selected ranking before viewing confirmation scores. Report confirmation of all candidates transparently; do not silently choose a new winner or retune on confirmation.',
 'uncertainty':'10,000 paired bootstrap replicates resampling information-need groups within categories; keep paraphrases together. Report 95% descriptive intervals, not proof of universal superiority.',
 'practical_difference':'Utility gaps under 0.01 are treated as engineering ties in selection. Confirmation deficits over 0.02 relative to another model require an explicit unstable-selection flag.',
 'timing':{'blocks':3,'threads':2,'batch_size':8,'device':'CPU','precision':'float32','queries_per_block':24,'repetitions':2,
  'order':'Model order is rotated/reversed across fresh-process blocks. Same category-balanced development queries, no concurrent model inference.',
  'memory':'Process peak working-set/RSS including runtime; report blocks, not rounded single measurements.'},
 'labeling':'Agent-authored, source-first labelled and self-audited; not independently human-adjudicated. Evidence quotations are inspectable. One corpus-wide information-need group per reviewed passage, balanced by category.',
 'generalization':'No training or fine-tuning. Splits reserve query wordings, not new documents or topics. Confirmation wording was frozen before new encoder outputs. Prior v1 outcomes are known and are development context, not fresh external validation.',
 'constraints':'No production changes, paid LLM calls, database access or Git publication.',
 'references':['https://arxiv.org/abs/2104.08663','https://arxiv.org/abs/2210.07316']}

a.out.mkdir(parents=True,exist_ok=True)
for name,value in [('protocol.json',protocol),('cases.json',cases),('needs.json',needs),('corpus.json',chunks)]:
    body=(json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode();target=a.out/name
    if target.exists() and target.read_bytes()!=body:raise ValueError('Frozen input conflict: '+name)
    target.write_bytes(body)
hashes={n:hashlib.sha256((a.out/n).read_bytes()).hexdigest() for n in ['protocol.json','cases.json','needs.json','corpus.json']}
(a.out/'inputs.sha256.json').write_text(json.dumps(hashes,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'information_needs':len(needs),'hard_negative_groups':len(negative_groups),'cases':len(cases),'splits':{s:sum(c['split']==s for c in cases) for s in ['development','selection','confirmation','stress','control']},'hashes':hashes}))

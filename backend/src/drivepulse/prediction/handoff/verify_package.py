"""Read-only verification of the focused export; no fleet scoring or new SHAP."""
from pathlib import Path
import hashlib,json,sys,math,ast,copy
import numpy as np,pandas as pd,lightgbm as lgb,scipy
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from inference.score_snapshots import load_scorer,new_replay_state,score_snapshots,frames
from inference.runtime import CooldownState
from generation.portable_fixture_oracle import expected_features
def sha(body):return hashlib.sha256(body).hexdigest()
def load(name):
    def reject(value):raise ValueError('Nonstandard JSON number: '+value)
    return json.loads((ROOT/name).read_text(encoding='utf-8'),parse_constant=reject)
manifest=load('manifest.json')
for name,record in manifest['files'].items():
    p=ROOT/name;assert p.is_file(),name;body=p.read_bytes()
    assert sha(body)==record['sha256'],name;assert len(body)==record['bytes'],name
    assert not any(s in name.lower()for s in ['credential','trusted_ca','.databrickscfg'])
    if name.endswith('.py'):ast.parse(body.decode('utf-8'))
versions={'lightgbm':lgb.__version__,'numpy':np.__version__,'pandas':pd.__version__,'scipy':scipy.__version__}
assert versions=={'lightgbm':'4.6.0','numpy':'1.26.4','pandas':'2.1.4','scipy':'1.11.4'},versions
identity=load('models/identity.json');scorer=load_scorer();assert len(scorer.features)==79
obj=scorer.classifiers['LightGBM'];assert obj.num_trees()==246 and obj.pandas_categorical==[scorer.models]
assert identity['sha256']==sha((ROOT/'models/lightgbm_toshiba_cutoff_correct_v1.txt').read_bytes())
policy=load('policy/research_operational_0p5.json');assert policy['model_sha256']==identity['sha256']
assert policy['thresholds']==scorer.contract['thresholds']['operational_0.5']
records=load('fixture/snapshots.json');expected=load('fixture/expected_outputs.json')
assert all(set(r)=={'serial_number','prediction_date','features'}and set(r['features'])==set(scorer.features)for r in records)
state=new_replay_state('2026-01-01',scorer);actual=score_snapshots(records,state,scorer)
score_error=max(abs(a['uncalibrated_score']-e['uncalibrated_score'])for a,e in zip(actual,expected));assert score_error<=1e-12
assert len(actual)==len(expected)
for a,e in zip(actual,expected):
    for k in ['serial_number','prediction_date','threshold','threshold_crossing','emitted_research_alert','suppressed_by_cooldown','model_sha256','research_policy_id','pipeline_version']:assert a[k]==e[k],(k,a,e)
reloaded=load_scorer();reloaded_daily=score_snapshots(records,None,reloaded)
assert max(abs(a['uncalibrated_score']-b['uncalibrated_score'])for a,b in zip(actual,reloaded_daily))<=1e-12
assert all(a['emitted_research_alert']is None for a in reloaded_daily)
state2=new_replay_state('2026-01-01',scorer);batches=[]
for i in range(0,len(records),37):
    batches+=score_snapshots(records[i:i+37],state2,scorer)
    state2=CooldownState.from_dict(json.loads(json.dumps(state2.to_dict())))
assert batches==actual
toy=pd.DataFrame({'serial_number':['synthetic']*4,'prediction_date':['2026-01-31','2026-02-01','2026-02-07','2026-02-08']})
flags=pd.DataFrame({'model':[scorer.models[0]]*4,'operating_point':['operational_0.5']*4,'contract_sha256':[scorer.contract_sha256]*4,'daily_alert':[True]*4})
toy_state=new_replay_state('2026-01-01',scorer);assert toy_state.apply(toy,flags).emitted_alert.tolist()==[True,False,False,True]
before=copy.deepcopy(toy_state.to_dict())
try:toy_state.apply(toy.iloc[:1],flags.iloc[:1])
except ValueError:pass
else:raise AssertionError('Out-of-order accepted')
assert before==toy_state.to_dict()
mapping=load('contracts/raw_telemetry.json')['raw_to_readable'];anchor_checks=0
lookup={(r['serial_number'],r['prediction_date']):r for r in records}
cases=load('fixture/cases.json')
for group in load('fixture/recovered_anchor_histories.json'):
    case=next(c for c in cases if c['case_id']==group['case_id']);r=lookup[(case['serial_number'],case['anchor_date'])]
    e=expected_features(pd.DataFrame(group['observations']),case['anchor_date'],mapping,case['model'])
    for c in scorer.features:
        assert r['features'][c]==e[c]if c=='model'else np.isclose(np.nan if r['features'][c]is None else r['features'][c],e[c],rtol=1e-7,atol=1e-6,equal_nan=True),c
    anchor_checks+=1
for r in load('fixture/authoritative_raw_checks.json'):
    e=expected_features(pd.DataFrame(r['observations']),r['prediction_date'],mapping,r['features']['model'])
    for c in scorer.features:
        assert r['features'][c]==e[c]if c=='model'else np.isclose(np.nan if r['features'][c]is None else r['features'][c],e[c],rtol=1e-7,atol=1e-6,equal_nan=True),c
    anchor_checks+=1
# Independent strict OLS NULL checks on synthetic raw measurements, NOT empirical cases.
raw=pd.DataFrame({'date':pd.date_range('2025-01-01',periods=7)})
for c in mapping:raw[c]=np.arange(7,dtype=float)
answer=expected_features(raw,'2025-01-07',mapping,scorer.models[0]);assert answer['slope_7d__smart_5_reallocated_sectors_raw']==1
raw.loc[3,'smart_5_raw']=np.nan
answer=expected_features(raw,'2025-01-07',mapping,scorer.models[0]);assert np.isnan(answer['slope_7d__smart_5_reallocated_sectors_raw'])
raw.date=pd.to_datetime(['2025-01-01','2025-01-02','2025-01-03','2025-01-05','2025-01-06','2025-01-07','2025-01-08'])
answer=expected_features(raw,'2025-01-08',mapping,scorer.models[0]);assert answer['history_days_available']==4 and np.isnan(answer['slope_7d__smart_5_reallocated_sectors_raw'])
rejected=[]
for kind in ['label_input','wrong_feature','numeric_string','infinity','boolean','bad_history','time_not_date','duplicate_key']:
    r=copy.deepcopy(records[:1])
    if kind=='label_input':r[0]['failure_within_7d']=1
    elif kind=='wrong_feature':r[0]['features']['smart_191_raw']=0
    elif kind=='numeric_string':r[0]['features']['smart_197_pending_sectors_raw']='0'
    elif kind=='infinity':r[0]['features']['smart_197_pending_sectors_raw']=math.inf
    elif kind=='boolean':r[0]['features']['smart_197_pending_sectors_raw']=True
    elif kind=='bad_history':r[0]['features']['history_days_available']=0
    elif kind=='time_not_date':r[0]['prediction_date']+='T01:00:00'
    else:r=r+r
    try:score_snapshots(r,None,scorer)
    except (ValueError,TypeError):rejected.append(kind)
    else:raise AssertionError('Malformed input accepted: '+kind)
missing=copy.deepcopy(records[:1]);missing[0]['features']['smart_197_pending_sectors_raw']=None
assert np.isfinite(score_snapshots(missing,None,scorer)[0]['uncalibrated_score'])
for e in load('documentation/existing_explanation_examples.json'):
    row=lookup[(e['serial_number'],e['prediction_date'])]
    assert sha(json.dumps(row['features'],sort_keys=True,separators=(',',':'),allow_nan=False).encode())==e['snapshot_sha256']
    assert abs(e['baseline_log_odds']+e['contribution_sum']-e['raw_margin'])<1e-8
    score=1/(1+np.exp(-np.clip(e['raw_margin'],-700,700)))
    out=next(r for r in actual if r['serial_number']==e['serial_number']and r['prediction_date']==e['prediction_date'])
    assert abs(score-out['uncalibrated_score'])<1e-12
    assert not any(k in e for k in ['illustrative_group','failure_date','failure_within_7d','days_to_failure'])
# Outcome classifications are inspected ONLY here for fixture coverage, never by the scorer.
outcomes=load('fixture/evaluation_outcomes.json');groups={r['illustrative_outcome_group']for r in outcomes['case_outcomes']}
assert {'quiet_control','detected','genuine_miss','repeated_false_alert'}<=groups
assert any(r['features']['history_days_available']<7 for r in records)
print(json.dumps({'status':'PASS','model_sha256':identity['sha256'],'model_trees':246,'features':79,'verified_manifest_files':len(manifest['files']),'fixture_rows':len(records),'fixture_HDDs':len(cases),'max_saved_score_abs_error':score_error,'model_reload_parity':True,'saved_alert_parity':True,'batch_persisted_state_parity':True,'t_plus8_month_boundary':True,'independent_feature_anchors':anchor_checks,'NULL_slope_and_gap_tests':True,'native_NULL_score_finite':True,'malformed_input_rejections':rejected,'new_model_fits':0,'new_SHAP':0,'raw_case_history_export':'PARTIAL: recovered from saved raw-current features; four original Silver raw anchors included'},indent=2))

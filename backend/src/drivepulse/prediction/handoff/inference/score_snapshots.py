"""Focused adapter over the existing verified FrozenScorer/CooldownState.
No feature construction, training, calibration, explanations or maintenance action.
"""
from pathlib import Path
import json
import math
from datetime import date
import pandas as pd
from .runtime import FrozenScorer, CooldownState

POLICY_ID='Q1_2026_frozen_family_policy:Reference:operational_0.5'
PIPELINE_ID='Gold-v1-strict-slope-NULL-v1'
MODEL_ID='lightgbm_toshiba_cutoff_correct_v1'

def load_scorer():
    return FrozenScorer(Path(__file__).parent/'contract.json',num_threads=4)

def frames(records,scorer):
    if not isinstance(records,list)or not records:raise ValueError('Nonempty snapshot list required')
    for record in records:
        if set(record)!={'serial_number','prediction_date','features'}:raise ValueError('Metadata, labels and explanations must not be mixed into features')
        if not isinstance(record['serial_number'],str)or not record['serial_number'].strip():raise ValueError('Nonempty string serial required')
        if not isinstance(record['prediction_date'],str)or date.fromisoformat(record['prediction_date']).isoformat()!=record['prediction_date']:raise ValueError('ISO calendar date required')
        if not isinstance(record['features'],dict)or set(record['features'])!=set(scorer.features):raise ValueError('Exactly the 79 named inputs are required')
        for name in scorer.features:
            value=record['features'][name]
            if name=='model':continue
            if value is not None and (isinstance(value,bool)or not isinstance(value,(float,int))):raise TypeError('Numeric JSON number or NULL required: '+name)
            if value is not None and not math.isfinite(value):raise ValueError('Finite JSON number or NULL required: '+name)
    # Explicit ordering is part of the model contract; JSON object order is not relied on.
    features=pd.DataFrame([r['features']for r in records],columns=scorer.features)
    for c in scorer.features:
        if c!='model':features[c]=pd.to_numeric(features[c],errors='raise').astype(float)
    metadata=pd.DataFrame([{k:r[k]for k in ['serial_number','prediction_date']}for r in records])
    if metadata.duplicated().any():raise ValueError('Duplicate prediction key')
    return metadata,features

def new_replay_state(initialization_date,scorer=None):
    scorer=scorer or load_scorer()
    return CooldownState(initialization_date,'operational_0.5',scorer.contract_sha256)

def score_snapshots(records,state=None,scorer=None):
    scorer=scorer or load_scorer();metadata,features=frames(records,scorer)
    daily=scorer.score_daily(features,operating_point='operational_0.5')
    if state is not None:
        output=state.apply(metadata,daily)
    else:
        output=pd.concat([metadata.reset_index(drop=True),daily.reset_index(drop=True)],axis=1)
        output['emitted_alert']=None;output['suppressed_by_cooldown']=None
    answer=[]
    for r in output.to_dict('records'):
        answer.append({'serial_number':str(r['serial_number']),'prediction_date':str(pd.Timestamp(r['prediction_date']).date()),
          'model_id':MODEL_ID,'model_sha256':r['model_sha256'],'pipeline_version':PIPELINE_ID,'research_policy_id':POLICY_ID,
          'uncalibrated_score':float(r['uncalibrated_score']),'threshold':float(r['threshold']),
          'threshold_crossing':bool(r['daily_alert']),'emitted_research_alert':None if r['emitted_alert']is None else bool(r['emitted_alert']),
          'suppressed_by_cooldown':None if r['suppressed_by_cooldown']is None else bool(r['suppressed_by_cooldown']),
          'maintenance_recommendation':None})
    return answer

"""Independent calendar-indexed sample verification of the frozen 79 inputs."""
import numpy as np
import pandas as pd

def expected_features(raw,anchor,mapping,model):
    anchor=pd.Timestamp(anchor);p=raw.copy();p['date']=pd.to_datetime(p.date)
    p=p[p.date<=anchor].sort_values('date')
    assert p.date.is_unique and len(p) and p.date.iloc[-1]==anchor
    breaks=p.date.diff().dt.days.ne(1).to_numpy();start=np.flatnonzero(breaks)[-1]
    p=p.iloc[start:].copy();n=len(p)
    answer={'model':model,'history_days_available':min(n,30),'has_7d_history':int(n>=7),'has_30d_history':int(n>=30)}
    strong={5,193,196,197};usage={4,9,12,192,222};errors={198,199}
    for raw_name,name in mapping.items():
        values=pd.to_numeric(p[raw_name]).astype(float);answer[name]=values.iloc[-1]
        ident=int(raw_name.split('_')[1]);change=values.diff()
        if ident in strong|usage|errors:
            for days in [7,30]:answer['delta_'+str(days)+'d__'+name]=values.iloc[-1]-values.iloc[-days-1] if n>=days+1 else np.nan
        if ident in strong|errors:answer['delta_1d__'+name]=change.iloc[-1] if n>=2 else np.nan
        if ident in strong:
            for days in [7,30]:
                tail=values.iloc[-days:]
                slope=np.dot(np.arange(days)-(days-1)/2,tail)/(days*(days**2-1)/12) if n>=days else np.nan
                answer['slope_'+str(days)+'d__'+name]=slope
                answer['positive_changes_'+str(days)+'d__'+name]=int((change.iloc[-days+1:]>0).sum()) if n>=days else np.nan
            increases=p.loc[(change>0)&(p.date>=anchor-pd.Timedelta(days=28)),'date']
            answer['days_since_last_increase_30d__'+name]=(anchor-increases.max()).days if len(increases) else np.nan
        if ident in {3,194}:
            for days in [7,30]:
                tail=values.iloc[-days:]
                for statistic,fn in [('mean',tail.mean),('max',tail.max),('std',lambda:tail.std(ddof=1))]:answer[statistic+'_'+str(days)+'d__'+name]=fn() if n>=days else np.nan
    return answer

def check_anchor_sample(anchors,histories,mapping,features):
    histories=histories.copy();histories['anchor']=pd.to_datetime(histories.anchor);anchors=anchors.copy();anchors['prediction_date']=pd.to_datetime(anchors.prediction_date)
    groups={(str(s),pd.Timestamp(a)):p for (s,a),p in histories.groupby(['serial_number','anchor'])}
    mismatch={c:0 for c in features}
    for row in anchors.to_dict('records'):
        key=(str(row['serial_number']),row['prediction_date']);expected=expected_features(groups[key],row['prediction_date'],mapping,row['model'])
        assert set(expected)==set(features)
        for c in features:
            match=row[c]==expected[c] if c=='model' else np.isclose(float(row[c]) if row[c] is not None else np.nan,float(expected[c]),rtol=1e-7,atol=1e-6,equal_nan=True)
            mismatch[c]+=int(not match)
    assert not any(mismatch.values()),mismatch
    return {'anchors':len(anchors),'method':'Independent pandas calendar/contiguous-run oracle for all79fields','mismatches':mismatch,'future_rows_used':0}

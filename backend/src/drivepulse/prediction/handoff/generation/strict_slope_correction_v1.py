"""Proposed strict NULL correction; never modifies historical Gold or model inputs.
Apply only in a separately versioned follow-up after freezing its comparison protocol.
Missing SMART readings invalidate full-window OLS. Calendar run/history checks remain.
"""
def corrected_slopes(df,raw_to_readable):
    from pyspark.sql import functions as F,Window
    order=Window.partitionBy('serial_number','history_group_id').orderBy('date')
    for ident in [5,193,196,197]:
        raw=f'smart_{ident}_raw';name=raw_to_readable[raw]
        for h in [7,30]:
            window=order.rowsBetween(-h+1,0);column=f'slope_{h}d__{name}'
            df=df.withColumn(column,F.when((F.col('consecutive_history_days')>=h)&(F.count(raw).over(window)==h),F.col(column)))
    return df

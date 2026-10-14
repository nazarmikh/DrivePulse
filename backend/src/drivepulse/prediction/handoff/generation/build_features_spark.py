"""The frozen Spark feature block followed by the separately versioned correction.
Requires validated daily source telemetry; NOT a portable application feature engine.
History must be supplied before selecting prediction dates. No future labels are read.
"""
from pathlib import Path
import json
from .strict_slope_correction_v1 import corrected_slopes

def build_features(validated_raw_history):
    from pyspark.sql import functions as F,Window
    folder=Path(__file__).parent
    contract=json.loads((folder.parent/'contracts'/'raw_telemetry.json').read_text())
    mapping=contract['raw_to_readable']
    required=['serial_number','date','model',*mapping]
    if not set(required)<=set(validated_raw_history.columns):raise ValueError('Missing raw source fields')
    raw=validated_raw_history.withColumn('date_num',F.datediff('date',F.lit('1970-01-01')).cast('long'))
    ns={'labeled':raw,'F':F,'Window':Window,'RAW_TO_READABLE':mapping,
        'STRONG_RAW':['smart_5_raw','smart_193_raw','smart_196_raw','smart_197_raw'],
        'MEASUREMENT_RAW':['smart_3_raw','smart_194_raw'],
        'USAGE_RAW':['smart_4_raw','smart_9_raw','smart_12_raw','smart_192_raw','smart_222_raw'],
        'ERROR_RAW':['smart_198_raw','smart_199_raw']}
    exec(compile((folder/'frozen_gold_feature_block.py').read_text(),'historical_Gold_v1.py','exec'),ns)
    # Source contract is nullable BIGINT: every non-null value is finite. Count guard
    # therefore enforces all-finite, full consecutive-calendar OLS without imputation.
    result=corrected_slopes(ns['history_grouped'],mapping)
    features=json.loads((folder.parent/'contracts'/'feature_schema.json').read_text())['ordered_features']
    return result.select('serial_number',F.col('date').alias('prediction_date'),*[c['name']for c in features])

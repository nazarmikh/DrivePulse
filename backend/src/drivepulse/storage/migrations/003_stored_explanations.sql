-- Existing migrations and historical evidence remain unchanged.
ALTER TABLE feature_snapshots ADD CONSTRAINT snapshot_pipeline_pair UNIQUE (snapshot_id, pipeline_version);
CREATE TABLE prediction_explanations (
    explanation_id text PRIMARY KEY,
    prediction_id text NOT NULL,
    snapshot_id text NOT NULL,
    snapshot_sha256 text NOT NULL,
    model_sha256 text NOT NULL,
    pipeline_version text NOT NULL,
    method text NOT NULL CHECK (method = 'native-lightgbm-tree-shap-v1'),
    output_scale text NOT NULL CHECK (output_scale = 'raw_log_odds'),
    payload_sha256 text NOT NULL,
    record jsonb NOT NULL,
    CHECK (record ?& ARRAY['explanation_id','prediction_id','snapshot_id','snapshot_sha256','model_sha256',
        'pipeline_version','method','output_scale','features','baseline','raw_margin','contract_sha256','model_version']),
    CHECK (jsonb_typeof(record->'baseline') = 'number' AND jsonb_typeof(record->'raw_margin') = 'number'),
    UNIQUE (prediction_id, method),
    FOREIGN KEY (prediction_id, snapshot_id, model_sha256) REFERENCES predictions (prediction_id, snapshot_id, model_sha256),
    FOREIGN KEY (snapshot_id, snapshot_sha256) REFERENCES feature_snapshots (snapshot_id, snapshot_sha256),
    FOREIGN KEY (snapshot_id, pipeline_version) REFERENCES feature_snapshots (snapshot_id, pipeline_version),
    CHECK (jsonb_typeof(record->'features') = 'array' AND jsonb_array_length(record->'features') = 79),
    CHECK (record->>'explanation_id' = explanation_id AND record->>'prediction_id' = prediction_id
        AND record->>'snapshot_id' = snapshot_id AND record->>'snapshot_sha256' = snapshot_sha256
        AND record->>'model_sha256' = model_sha256 AND record->>'pipeline_version' = pipeline_version
        AND record->>'method' = method AND record->>'output_scale' = output_scale)
);
CREATE TRIGGER immutable_evidence BEFORE UPDATE OR DELETE ON prediction_explanations
FOR EACH ROW EXECUTE FUNCTION reject_evidence_mutation();

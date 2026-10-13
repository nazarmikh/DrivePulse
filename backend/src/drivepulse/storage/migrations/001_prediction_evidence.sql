CREATE TABLE sources (
    source_id text PRIMARY KEY,
    kind text NOT NULL CHECK (kind IN ('fixture', 'historical_demo')),
    provenance jsonb NOT NULL
);
CREATE TABLE artifact_versions (
    version_id text PRIMARY KEY,
    kind text NOT NULL CHECK (kind IN ('model', 'pipeline', 'policy', 'package')),
    metadata jsonb NOT NULL
);
CREATE TABLE drives (
    drive_id text PRIMARY KEY,
    serial_number text NOT NULL UNIQUE,
    model text NOT NULL CHECK (model IN ('TOSHIBA MG07ACA14TA', 'TOSHIBA MG08ACA16TA'))
);
CREATE TABLE telemetry (
    telemetry_id text PRIMARY KEY,
    source_id text NOT NULL REFERENCES sources,
    drive_id text NOT NULL REFERENCES drives,
    observation_date date NOT NULL,
    record jsonb NOT NULL,
    UNIQUE (source_id, drive_id, observation_date)
);
CREATE TABLE feature_snapshots (
    snapshot_id text PRIMARY KEY,
    drive_id text NOT NULL REFERENCES drives,
    prediction_date date NOT NULL,
    pipeline_version text NOT NULL,
    snapshot_sha256 text NOT NULL,
    record jsonb NOT NULL,
    UNIQUE (drive_id, prediction_date, pipeline_version)
);
CREATE TABLE source_snapshots (
    source_id text NOT NULL REFERENCES sources,
    snapshot_id text NOT NULL REFERENCES feature_snapshots,
    PRIMARY KEY (source_id, snapshot_id)
);
CREATE TABLE predictions (
    prediction_id text PRIMARY KEY,
    snapshot_id text NOT NULL REFERENCES feature_snapshots,
    model_sha256 text NOT NULL,
    contract_sha256 text NOT NULL,
    uncalibrated_score double precision NOT NULL CHECK (uncalibrated_score >= 0 AND uncalibrated_score <= 1),
    record jsonb NOT NULL,
    UNIQUE (snapshot_id, model_sha256, contract_sha256)
);
CREATE TABLE alert_streams (
    stream_id text PRIMARY KEY,
    source_id text NOT NULL REFERENCES sources,
    configuration jsonb NOT NULL,
    state jsonb
);
CREATE TABLE alert_decisions (
    decision_id text PRIMARY KEY,
    prediction_id text NOT NULL REFERENCES predictions,
    stream_id text NOT NULL REFERENCES alert_streams,
    record jsonb NOT NULL,
    UNIQUE (prediction_id, stream_id)
);
-- Future explanation payloads must reference this exact immutable prediction/snapshot pair.
ALTER TABLE predictions ADD CONSTRAINT prediction_snapshot_pair UNIQUE (prediction_id, snapshot_id);
ALTER TABLE predictions ADD CONSTRAINT prediction_model_snapshot UNIQUE (prediction_id, snapshot_id, model_sha256);
ALTER TABLE feature_snapshots ADD CONSTRAINT snapshot_hash_pair UNIQUE (snapshot_id, snapshot_sha256);
CREATE TABLE explanation_references (
    explanation_id text PRIMARY KEY,
    prediction_id text NOT NULL,
    snapshot_id text NOT NULL,
    model_sha256 text NOT NULL,
    snapshot_sha256 text NOT NULL,
    method text NOT NULL,
    payload_reference text NOT NULL,
    FOREIGN KEY (prediction_id, snapshot_id, model_sha256) REFERENCES predictions (prediction_id, snapshot_id, model_sha256),
    FOREIGN KEY (snapshot_id, snapshot_sha256) REFERENCES feature_snapshots (snapshot_id, snapshot_sha256)
);
CREATE INDEX drive_snapshot_date ON feature_snapshots (drive_id, prediction_date DESC);
CREATE INDEX telemetry_drive_date ON telemetry (source_id, drive_id, observation_date);
CREATE FUNCTION reject_evidence_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'Historical evidence is immutable: %', TG_TABLE_NAME; END;
$$;
CREATE FUNCTION protect_stream_configuration() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.stream_id IS DISTINCT FROM OLD.stream_id OR NEW.source_id IS DISTINCT FROM OLD.source_id
       OR NEW.configuration IS DISTINCT FROM OLD.configuration THEN
        RAISE EXCEPTION 'Alert stream configuration is immutable';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER immutable_stream_configuration BEFORE UPDATE ON alert_streams
FOR EACH ROW EXECUTE FUNCTION protect_stream_configuration();
DO $$
DECLARE name text;
BEGIN
    FOREACH name IN ARRAY ARRAY['sources', 'artifact_versions', 'drives', 'telemetry', 'feature_snapshots', 'source_snapshots', 'predictions', 'alert_decisions', 'explanation_references']
    LOOP
        EXECUTE format('CREATE TRIGGER immutable_evidence BEFORE UPDATE OR DELETE ON %I FOR EACH ROW EXECUTE FUNCTION reject_evidence_mutation()', name);
    END LOOP;
END;
$$;

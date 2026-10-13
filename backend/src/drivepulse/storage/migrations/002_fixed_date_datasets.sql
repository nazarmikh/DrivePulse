-- Additive migration: retain every existing fixture record and migration 001 checksum.
ALTER TABLE telemetry ADD COLUMN observation_scope text NOT NULL DEFAULT 'visible'
    CHECK (observation_scope IN ('visible', 'warmup'));
CREATE TABLE datasets (
    source_id text PRIMARY KEY REFERENCES sources,
    dataset_id text NOT NULL UNIQUE,
    archive_sha256 text NOT NULL,
    manifest_sha256 text NOT NULL,
    demo_date date NOT NULL,
    visible_start date NOT NULL,
    visible_end date NOT NULL,
    warmup_start date NOT NULL,
    warmup_end date NOT NULL,
    CHECK (warmup_start <= warmup_end AND warmup_end < visible_start
           AND visible_start <= visible_end AND visible_end = demo_date)
);
CREATE TABLE dataset_drive_metadata (
    source_id text NOT NULL REFERENCES datasets,
    drive_id text NOT NULL REFERENCES drives,
    observed_date date NOT NULL,
    record jsonb NOT NULL,
    PRIMARY KEY (source_id, drive_id)
);
CREATE TABLE observable_notes (
    note_id text PRIMARY KEY,
    source_id text NOT NULL REFERENCES datasets,
    prediction_id text NOT NULL,
    snapshot_id text NOT NULL,
    record jsonb NOT NULL,
    FOREIGN KEY (prediction_id, snapshot_id) REFERENCES predictions (prediction_id, snapshot_id),
    UNIQUE (source_id, prediction_id)
);
-- Saved status records use alert_decisions, never a reconstructed resumable state.
DO $$
DECLARE name text;
BEGIN
    FOREACH name IN ARRAY ARRAY['datasets', 'dataset_drive_metadata', 'observable_notes']
    LOOP
        EXECUTE format('CREATE TRIGGER immutable_evidence BEFORE UPDATE OR DELETE ON %I FOR EACH ROW EXECUTE FUNCTION reject_evidence_mutation()', name);
    END LOOP;
END;
$$;

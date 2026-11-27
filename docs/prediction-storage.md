# Snapshot scoring and local PostgreSQL storage

> Retrieval storage update (#59): migration 005 adds `knowledge_indexes` and
> `knowledge_chunks` to the same PostgreSQL database. Migrations 001-004 and stored
> prediction/SHAP/chat contracts are unchanged. See [document storage](knowledge-postgres.md).

This is the contract B milestone of issue #7: offline inference on precomputed causal
feature snapshots, immutable scores, separate research-alert decisions, and stored
retrieval. It needs no Databricks credentials, Spark runtime or LLM API calls.

The fixed **15 May 2026** dataset now uses this same storage layer. See
[demo dataset integration](demo-dataset.md) for migration 002, the verified versioned Parquet directory,
preserved exported IDs, saved-status provenance and application/evaluation separation.
The SHA256 record-ID rules below apply to generic snapshot imports; demo imports
preserve their package IDs instead.

The target is recorded failure at t+1 through t+7. Scores are **uncalibrated**, not
failure probabilities or physical diagnoses. Research flags are not maintenance
recommendations. The documented economic decision remains **no additional
model-driven intervention**.

## Frozen handoff

`backend/src/drivepulse/prediction/handoff/` preserves the supplied ZIP contents byte
for byte. `manifest.json` records all 45 SHA256 hashes. The repository adds only a
package `__init__.py` beside them. The extracted artifacts are versioned; no
original ZIP is required in the repository or at runtime. The application
verifies every manifest entry before loading the scorer.

Native LightGBM 4.6.0: 246 trees, 79 ordered inputs. Model version:
`cutoff_correct_h1_20261001_v1`; SHA256:
`3724c4ee1f767f4d4fe617accab20186c28239e86448a543f6a300fe35415061`.
Pipeline: `Gold-v1-strict-slope-NULL-v1`. Supported hardware:
`TOSHIBA MG07ACA14TA` and `TOSHIBA MG08ACA16TA`. `models/identity.json` retains the
Databricks Volume source path; `provenance/` retains the exported cutoff, sampling,
source-identity and verification records. These are historical provenance records,
not a new independent audit of training.

Policy `Q1_2026_frozen_family_policy:Reference:operational_0.5` retains thresholds
0.9745427188595972 (MG07) and 0.9672219389952779 (MG08). Emit at t, suppress t+1
through t+7, next possible emission t+8. Calendar gaps and month boundaries do not
reset state. Cold starts must be explicit; absent state produces null emitted and
suppressed fields. Policy decisions never alter an immutable score.

## Install and verify

From `backend/`, use Python 3.11–3.12 (3.11 is the CI baseline):

```powershell
uv sync --locked --all-extras --python 3.11
.\.venv\Scripts\python.exe -m drivepulse.prediction verify
.\.venv\Scripts\python.exe -m pytest
```

The prediction extra pins LightGBM, numpy, pandas and scipy to the handoff versions.
`verify` checks all hashes, 581 snapshots/eight drives, saved scores/research decisions,
restored state across 37-record batches, 12 independent feature anchors, invalid-input
handling and native NULL scoring. Score absolute tolerance: 1e-12. Feature anchors:
rtol=1e-7, atol=1e-6, matching NULLs. Saved explanation identity is checked without
computing contributions. The original `handoff/verify_package.py` also remains
runnable directly with these pinned dependencies.

## PostgreSQL setup and migrations

From the repository root, set credentials only in the local shell:

```powershell
$env:DRIVEPULSE_POSTGRES_PASSWORD = '<your-local-password>'
docker compose -f compose.postgres.yml up -d --wait
$env:DRIVEPULSE_DATABASE_URL = "postgresql://drivepulse:$($env:DRIVEPULSE_POSTGRES_PASSWORD)@127.0.0.1:5433/drivepulse"
```

Use a URL-safe password or percent-encode it in the URI. Compose pins PostgreSQL
17.11, binds only to 127.0.0.1 and retains data in a named volume. An existing local
PostgreSQL 17 server also works by setting `DRIVEPULSE_DATABASE_URL`. No system or
cloud provisioning is required by the code. `docker compose -f compose.postgres.yml
down` stops the service without removing its data.

Using the backend environment's Python:

```powershell
python -m drivepulse.prediction migrate
python -m drivepulse.prediction import-fixture
python -m drivepulse.prediction import-fixture  # repeat: zero new records
```

Migrations are packaged ordered SQL files, applied transactionally with a lock.
Applied SHA256 checksums are stored; modified applied migrations are rejected. There
is no automatic reset or destructive downgrade. Prediction commands and PostgreSQL
MCP mode read environment variables directly, independently of the LLM settings;
they do not automatically read `.env`. No Anthropic key is needed.

Real PostgreSQL tests require `DRIVEPULSE_TEST_DATABASE_URL`, otherwise they explicitly
skip. Point it at a **local test database**. Each test creates/removes its own random
schema and leaves existing application records alone; the role needs schema-creation
permission:

```powershell
$env:DRIVEPULSE_TEST_DATABASE_URL = '<disposable local test PostgreSQL URI>'
python -m pytest
```

## Input and output contracts

Complete input example:
`backend/src/drivepulse/prediction/handoff/fixture/single_snapshot.json`. This JSON
array contains exactly `serial_number`, `prediction_date` (YYYY-MM-DD) and `features`
per item. The 79 names, order, types, units, history and NULL rules are documented in
`handoff/contracts/feature_schema.json` and `handoff/documentation/feature_dictionary.md`.
Model name belongs inside the vector; other metadata stays outside.

JSON ordering is converted to native model order. Numeric NULL becomes native NaN;
no imputation, clipping, scaling or normalization occurs. Unsupported hardware,
numeric strings/booleans/infinities, nonintegral declared count fields, inconsistent
history flags, duplicate JSON keys, duplicate drive/date keys and extra labels/features
produce explicit errors. Snapshot current raw measurements are DOUBLE; source
telemetry retains its nullable BIGINT contract. Value checks cannot prove causal
provenance; upstream generation must enforce it.

`SnapshotScorer.snapshots(records)` validates. `score(snapshots)` returns score records
with no policy/threshold/cooldown fields. `decisions(...)` applies the frozen policy
separately. `PredictionRepository.import_snapshots(...)` persists both atomically.
`docs/prediction-example.json` shows a complete stored score/snapshot/decision response.

IDs use SHA256 of sorted-key, compact JSON with no NaN and no numeric normalization:

- Drive: `["drive", serial_number]`; hardware must remain stable for that serial.
- Feature checksum: exact feature dictionary.
- Snapshot: `[drive_id, prediction_date, pipeline_version, feature_checksum]`.
- Prediction: `[snapshot_id, model_sha256, inference_contract_sha256]`.
- Stream: source ID, model/contract hashes, pipeline, policy ID/hash and explicit
  initialization date or null.
- Decision: `[prediction_id, stream_id]`.

Score records retain drive/date, model ID/version/hash, contract hash, pipeline,
snapshot ID, uncalibrated score and seven-day horizon. Separate decisions retain
policy ID/hash, threshold, crossing, emitted/suppressed fields and stream ID. Different
initialization contexts can yield separate decisions for the same immutable score.

Tables store source labels/provenance, model/pipeline/policy/package versions, drives,
telemetry, snapshots, source/snapshot associations, scores, streams/state and decisions.
Future explanation references have foreign keys to the exact prediction/snapshot/model
hash and snapshot checksum. No explanation payloads are generated or attached here.
Future failure outcomes have no table in this serving-evidence schema and are rejected
as snapshot or telemetry inputs.

Identical imports read existing scores/decisions instead of rerunning inference or
advancing state twice. Conflicting natural keys reject the whole transaction. New
out-of-order dates are rejected against persisted state. Scores, decisions and state
advancement commit together under a bounded-import lock. Evidence updates/deletes and
stream-configuration changes are rejected by database triggers. Only cooldown state
advances. This intentionally serializes offline imports, not high-volume ingestion.

## Fixture and external imports

`import-fixture` uses the existing 581 snapshots and 220 recovered raw-history rows.
Both are labelled illustrative verification fixtures; recovered history is partial
and not authoritative Silver telemetry. Four authoritative raw anchors are verified
separately. No missing observations are fabricated, and absent snapshot dates do not
establish missing source observations. Future outcome files are never loaded for
scoring, storage or chat retrieval.

```powershell
python -m drivepulse.prediction import snapshots.json --source-id <export-id> --source-kind historical_demo --provenance provenance.json --telemetry telemetry.json
```

Pass `--initialization-date YYYY-MM-DD` only with a justified cold start. Otherwise
emitted alerts remain unknown. Subsequent batches restore the database state for the
same stream. Importing arbitrary externally saved state needs a later explicit
contract; the importer never silently assumes no earlier alerts.

Telemetry input is an array with `serial_number`, `date`, `model` and all 15 nullable
raw SMART columns from `handoff/contracts/raw_telemetry.json`. Optional fields:
`capacity_bytes`, `source_file`, `source_quarter`, `history_origin`, and
`smart_191_raw` for exploration only. Unique key:
source/drive/date. Provenance is a nonempty JSON object, immutable for that source ID.
Missing telemetry is stored as absent, never reconstructed from feature-stream gaps.
`docs/telemetry-example.json` contains one labelled recovered fixture observation
matching the stored prediction example; it is separate from the authoritative
fixed-date dataset documented in [demo dataset setup](demo-dataset.md).

If a future dataset is added, its export must contain the chosen date and bounded drive list, authoritative
telemetry with provenance/completeness limits, corrected causal 79-feature snapshots
with checksums and pipeline identity, and justified alert-state context. Supply all
legitimate prior observations required by the feature contract; delta30 needs 30
preceding calendar days plus current day. Future failure labels/dates belong in
separate evaluation artifacts, outside evidence available at the historical date.

## Stored retrieval and MCP

```powershell
python -m drivepulse.prediction get --drive-id <stored-drive-id> --source-id <source-id> --date YYYY-MM-DD --stream-id <imported-stream-id>
```

Repository reads return the immutable score, exact snapshot, separately nested decision,
source label/provenance and explicit unavailable-explanation status. They never load
a scorer. Multiple versions or alert streams produce ambiguity errors; use
`--prediction-id` or `--stream-id` to choose exact evidence. Telemetry reads
use a calendar window ending at a supplied date and preserve missing observations.

For existing read-only MCP tools configure these explicitly, alongside the database URL:

```powershell
$env:DRIVEPULSE_BACKEND = 'postgres'
$env:DRIVEPULSE_SOURCE_ID = '<imported-source-id>'
$env:DRIVEPULSE_DEMO_DATE = '<explicit-approved-historical-date>'
$env:DRIVEPULSE_ALERT_STREAM_ID = '<stream-id-from-import>'
python -m drivepulse.mcp
```

The packaged dataset fixes historical today at 15 May 2026. Generic PostgreSQL MCP still requires an explicit configured date, prevents
reads beyond it, and never runs inference or SHAP. Prediction responses expose explicit
uncalibrated scores/crossings/emissions, IDs and provenance, in sample mode as well as PostgreSQL
(the legacy `risk_score`/`flagged` fields are gone). SMART
responses retain vendor-encoding uncertainty. Knowledge retrieval, RAG and chat orchestration are implemented in separate modules; see the current [documentation index](README.md).

## Completed #7 scope and deferred work

Issue #7 is closed under the agreed precomputed-snapshot scope. The fixed 15 May 2026
dataset is packaged; stored predictions and all 266 SHAP explanations are available.
Production raw-telemetry feature generation was explicitly excluded, not left as an
unfinished acceptance criterion. Spark/history/slope references remain useful for
future work, but are not an application pipeline. See [demo dataset](demo-dataset.md)
and [stored explanations](stored-explanations.md) for current preparation commands.

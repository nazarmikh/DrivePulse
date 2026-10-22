# Stored native LightGBM explanations

This milestone prepares native TreeSHAP explanations for the **266 stored predictions
dated 2026-05-15** in `DrivePulse_demo_2026-05-15_v2`, including all flagged and
below-threshold comparison drives. It uses stored snapshots and the matching frozen
LightGBM artifact. No telemetry, demo archive, evaluation file, future outcome or
curation label is read during explanation preparation or retrieval.

## Preparation

Use the existing isolated backend environment with the `prediction` extra. Native
contributions need LightGBM **4.6.0**; no separate `shap` package, GPU, paid API or
Databricks connection is required. Set `DRIVEPULSE_DATABASE_URL` to local PostgreSQL
containing the already-imported demo. Credentials stay outside version control.

From `backend/`:

```powershell
.\.venv\Scripts\python.exe -m drivepulse.prediction migrate
.\.venv\Scripts\python.exe -m drivepulse.prediction prepare-explanations --source-id DrivePulse_demo_2026-05-15_v2 --date 2026-05-15
```

The preparation command defaults to this same source/date. It requires all 266
stored prediction/snapshot pairs; unsupported contexts or incomplete batches fail
explicitly. It never reads the ZIP, imports other records or regenerates features.
The existing model loader has an `inference_only=True` verification mode that checks
the eight inference-related manifest entries without reading outcome fixtures.
The default full-package verifier remains available for earlier workflows.

Preparation validates stored IDs, date, exact feature checksum, model ID/version/hash,
pipeline and inference contract. It passes the exact 79 fields in their saved order
with the original two-model pandas categorical encoding. Native
`predict(..., pred_contrib=True)` yields 79 contributions plus the fitted baseline;
`predict(..., raw_score=True)` independently supplies the raw margin for verification.

All explanations must pass before the transaction commits. Repeat preparation
calculates deterministic native explanations again **only in this explicit operation**;
identical persisted payloads and references are no-ops. A differing payload under the
same identity rejects and rolls back the complete batch. Reads never perform that
native calculation.

## Migration and persisted contract

Migration **003_stored_explanations.sql** is additive. Migrations 001/002 are unchanged.
It creates immutable `prediction_explanations`, with exact foreign keys to the
prediction/snapshot/model hash, snapshot content checksum and pipeline version.
A supporting uniqueness constraint on snapshot/pipeline adds no data changes.
The existing `explanation_references` table points to these local stored payloads.
Scores, snapshots, thresholds, operational statuses and cooldown state are unchanged.

Each stored explanation contains:

- Exact prediction, drive, date, snapshot ID/checksum, model ID/version/checksum,
  pipeline version and inference-contract checksum.
- Method `native-lightgbm-tree-shap-v1`, LightGBM version and output scale
  `raw_log_odds`, plus the original categorical order.
- All **79** ordered feature names, original values (including NULLs/category strings),
  feature indexes and signed contribution values.
- Baseline, contribution sum, independent raw margin, stored uncalibrated score,
  reconstructed score, errors and tolerances.
- Interpretation limits and a canonical payload SHA256.

Explanation ID is SHA256 of canonical JSON for
`[prediction_id, snapshot_id, snapshot_sha256, model_sha256, pipeline_version, method]`.
Identity is independent of thresholds and alert decisions. Payload checksum covers the
complete immutable record. Exactly one record is allowed per prediction/method.

## Read-only MCP interpretation

The existing `explain_prediction` tool accepts drive ID, ISO date, optional exact
snapshot ID and `top_n` (1..15). It retrieves the matching stored explanation,
validates references/checksum/input values and returns the requested contributors
ranked by descending absolute value. Ties use original feature index. Signed values
are preserved; direction is `increases_model_output`, `decreases_model_output` or
`no_effect`. Original feature values and applicable SMART IDs accompany each term.

The response includes baseline, total contribution sum, raw margin, uncalibrated
score, output scale, complete feature count (79), returned count and exact references.
`shap-example.json` contains a real stored top-five response from this demo.
Prediction reads expose only availability/ID, without prefetching contribution payloads.
A missing or mismatched explanation returns an explicit unavailable result and never
falls back to another snapshot/model or calculates one during chat.

**Baseline and contributions are raw log-odds**, not probability percentage points
or SMART units. Baseline plus **all 79** contributions reconstructs the raw margin;
sigmoid reconstructs the stored **uncalibrated** score. A returned top-N subset does
not sum to the full margin. Attribution describes model output; it does not establish
physical failure causes, causal effects, failure probabilities or maintenance actions.

## Verification

Every explanation must satisfy absolute raw-margin error <= **1e-8** and absolute
stored-score reconstruction error <= **1e-12**. Stored reads may perform checksum and
scalar reconstruction checks; they never load the model, infer scores or compute SHAP.

Focused PostgreSQL tests use `DRIVEPULSE_TEST_DATABASE_URL` pointing to a **local
test database**. They seed the shipped application dataset in an isolated schema,
then clone stored records for explanation checks. No archive, existing laptop
records or external export is required. No database URL means explicit skips.

```powershell
$env:DRIVEPULSE_TEST_DATABASE_URL = $env:DRIVEPULSE_DATABASE_URL
python -m pytest tests/test_stored_explanations.py tests/test_mcp_server.py tests/test_tools.py
```

Tests cover all 266 reconstructions, original values/references, repeat preparation,
transactional conflict rollback, immutable/foreign-key enforcement, missing payloads,
exact-context top-N ranking/signs and MCP retrieval with native prediction/model
construction disabled. File/archive guards prohibit outcome or curation reads during
preparation. See `shap-verification.md` for actual results.

This adds SHAP preparation and stored retrieval only. It does not implement frontend,
chat orchestration, RAG, feature generation, threshold changes, daily monitoring or
deployment, and it does not make the curated demo representative of a fleet.

SHAP integration tests seed shipped application data into an isolated schema;
no prepopulated laptop database or export archive is required.

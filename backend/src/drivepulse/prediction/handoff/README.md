# DrivePulse focused model handoff

This is a model/documentation export, **not** an application, database or demo fleet. Use **contract B: precomputed feature snapshots** for the first application version. No repository, hosting, user limits or fleet size is selected here.

## Identity and frozen research policy

- Historical shared cutoff-correct LightGBM, **246 trees / 79 ordered inputs**, seed42.
- Native checksum: `3724c4ee1f767f4d4fe617accab20186c28239e86448a543f6a300fe35415061`.
- Active saved research policy: `Q1_2026_frozen_family_policy:Reference:operational_0.5`.
- MG07 threshold **0.9745427188595972**; MG08 **0.9672219389952779**. Selected on January1вЂ“March24 2026 predictions/outcomes through March31; frozen before the original Q2 evaluation. These are NOT economic-policy thresholds or the old global May/July thresholds.
- Corrected serving representation: `Gold-v1-strict-slope-NULL-v1`. Original model and historical feature source remain unchanged; the separately verified slope guard is included.

These scores are **uncalibrated**, not real failure probabilities. A threshold crossing is a research flag, not a physical diagnosis or replacement instruction. The economic recommendation remains **no additional model-driven maintenance intervention**.

## Contents

- `models/`: exactly one native model plus identity/category/runtime metadata.
- `contracts/`: ordered79 input dictionary; contract A raw source and contract B snapshot schema.
- `generation/`: unmodified authoritative historical Spark block, verified slope correction, wrapper and reused small pandas verification oracle.
- `inference/`: existing verified local runtime plus focused JSON/snapshot adapter; no model/preprocessing fit.
- `policy/`: one saved family-specific research policy and original calibration/freeze hashes.
- `fixture/`: small selected historical scoring streams; expected outputs; anchor-history checks; separate future evaluation outcomes.
- `documentation/`: model card, feature dictionary, history/NULL semantics and explanation guidance.
- `provenance/`: selected reference training metadata/counts/cutoff proof, source checksums and existing verification records. No training sample or unrelated model.
- `manifest.json`: file sizes and SHA256. `verify_package.py` performs integration checks without altering artifacts.

## Environment and commands

Verified on the existing isolated Python3.10 runtime (exact version in `models/environment.json`), LightGBM4.6.0, numpy1.26.4, pandas2.1.4, scipy1.11.4. CPU inference; no GPU, Spark, scikit-learn, joblib or SHAP package is needed to score precomputed JSON snapshots. Install pinned dependencies in an isolated environment; do not change global Python to accommodate this package.

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe verify_package.py
.\.venv\Scripts\python.exe score_json.py fixture\single_snapshot.json
```

Without cooldown state, the JSON scorer reports crossings but returns **null emitted flags**, rather than pretending it knows preceding alerts. For the complete fixture, explicit January1 initialization reproduces the saved Q1 research streams:

```powershell
.\.venv\Scripts\python.exe score_json.py fixture\snapshots.json --cold-start-date 2026-01-01
```

Call `inference.score_snapshots.score_snapshots(records, state)` from Python. Persist `state.to_dict()` between replay batches and restore via `CooldownState.from_dict`. Keep separate state per model/policy/initialization. Emit at t, suppress t+1 through t+7, next possible emission t+8. No monthly reset; calendar gaps do not end cooldown. Preserve processed-date state for idempotent ordering. A real replay initialization cannot silently discard earlier alerts.

## Contract A versus B

**A** needs validated source date, serial, model and15 nullable raw SMART BIGINT fields, with legitimate prior context. It is for future offline snapshot preparation only. Capacity may be display metadata; failure labels/outcomes are separate and are not prediction inputs. At least30 preceding calendar days plus current day are needed for delta30; long history is not mandatory and missing windows stay NULL. Missing source dates are not filled.

**B** is exactly the79 named model inputs in `contracts/feature_schema.json`, with aligned serial/date metadata outside the feature vector. JSON numeric null becomes native NaN; no imputation, clipping, scaling or normalization. Numeric strings, infinities, fractional count features, unsupported models and inconsistent history flags are rejected. JSON key order is explicitly converted to native model order. Category order is preserved from the native artifact. Value checks cannot prove causal provenance; upstream snapshot generation must enforce it.

## Source-history limitation and transparent fixture recovery

New notebook runs are temporarily disabled, and a targeted read-only warehouse query could not be processed. No raw ZIP or full fleet was read. Eight selected outcome-case anchor histories were instead recovered losslessly from saved current raw-value snapshots and checked with the existing independent calendar oracle. Missing eligible-snapshot dates are NOT proof of missing Silver observations; short-run verification relies on its already-saved history flag. Four additional small **authoritative saved Silverv3 raw-history anchors** are included and independently reproduce all79 fields. A fresh direct Silver source-history export for every outcome case remains blocked and is NOT claimed completed. See `fixture/source_history_provenance.json`.

The outcome-case fixture is illustrative, not a statistical evaluation or replay fleet. Its selected prediction streams have the same explicit January1 cold start as the saved original verification. Future labels/failure dates/group meanings exist **only in `fixture/evaluation_outcomes.json`**. Runtime verification never uses that file to produce scores or alerts. Do not show later outcomes as knowledge available at a historical replay date.

## Explanations

Existing explanation examples are reused, not newly computed. Native model contributions are in **raw log-odds**, not SMART units or calibrated probability points. Contributions plus fitted baseline reconstruct the raw margin; sigmoid reproduces the model score. Feature attribution is not physical failure diagnosis or evidence of maintenance. A future explanation must reference the same model checksum, pipeline version, serial/date and exact snapshot checksum as the score. Do not attach a saved explanation to another date or a refreshed feature vector. No new SHAP, RAG or chat functionality is implemented.

## Separate next work

Repository integration and bounded replay-fleet preparation remain separate tasks. Prepare corrected causal snapshots and explicit replay-state initialization; do not export the database or insert future labels into prediction inputs. No deployment or business alert budget is approved by this handoff.

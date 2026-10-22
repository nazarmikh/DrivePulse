# Review-fix verification — 2026-10-13

> Historical packaging verification. Issue #7 is now closed under the agreed
> precomputed-snapshot scope; raw-feature adaptation is outside version one.
> See [current dataset guide](demo-dataset.md). Original results below are unchanged.

Branch `feat/7-hdd-model-integration`, HEAD `88d003d`. No staging, commits, pushes,
branch changes, frontend edits, Databricks changes or paid API calls.

## Reproducible directory setup

The shipped versioned dataset contains exactly seven original application Parquet
files and a sanitized integrity manifest. Five model/contracts/policy references
resolve to existing handoff files, without duplicate artifacts. Every current file
size and SHA256 is verified before decoding; Arrow schemas, identifiers, references,
NULLs, real zeros and historical boundaries are verified during integration.

All 22 original archive-entry sizes/checksums were verified offline. Seven application
files and all five referenced artifacts match the export byte-for-byte. The original
export under `C:\Users\Hecos\DrivePulseExports` remains unchanged; its ZIP SHA256 is
`c4afeb0812c8efb96c376c4c2bec398e69e2fe579897f687f35f6c1c1500c603`.
The repository-root demo ZIP was removed only after replacement validation.
Historical archive/manifest hashes retain their provenance meaning; the current
unpacked manifest hash is independently recorded in source provenance.

A wheel built from a separate backend copy includes the dataset and all three SQL
migrations. Installed-wheel CLI setup, using only wheel resources and an empty
isolated PostgreSQL schema, verified 266 source-feature comparisons, migrated twice,
imported twice and prepared explanations twice without supplying an archive path.
Source tests ran after the root ZIP was removed.

Initial import: 266 drives, snapshots, scores, separate saved decisions, metadata
records and notes; 7,779 visible and 261 warm-up observations (8,040 total). Repeat
import: zero writes in every category. Saved emitted alerts: 31. Missing visible
drive-days: 201. Maximum score parity error: `1.1102230246251565e-16` (atol `1e-12`).

SHAP: 266 explanations, 21,014 feature contributions and 266 baselines. Maximum
raw-margin reconstruction error: `1.2434497875801753e-14` (atol `1e-8`); maximum
stored-score error: `4.440892098500626e-16` (atol `1e-12`). Repeat preparation:
zero inserts, 266 unchanged. Contributions remain raw log-odds, not diagnoses.

## Tests and database lifecycle

Run from `backend/`, with `[prediction,demo,dev]` installed and
`DRIVEPULSE_TEST_DATABASE_URL` pointing to a local database:

```powershell
python -m pytest -q --tb=short
```

Demo and SHAP tests create and seed isolated schemas; no prepopulated public schema,
export ZIP or external laptop dataset is required. Final full backend suite: **76 passed, zero skipped**, in 135.54 seconds.
The full process timeout was 1,800 seconds. Tests cover all data/reference/type checks, parity, repeats, conflict
rollback, all three migration hashes, preservation of earlier evidence/statuses,
stored SHAP reconstruction, exact-context ranking and retrieval with inference
prohibited, evaluation isolation and historical date boundaries.

No existing migration changed and no new migration is required. ZIP-era immutable
source provenance differs from directory provenance: importing over it intentionally
conflicts. Reproduce setup in a fresh schema/database; do not rewrite old evidence.

The model handoff ZIP remains untouched. It is historical provenance only: runtime
and tests use the already-packaged handoff files. No other runtime/test temporary
archive dependency was found. `.gitignore` was preserved, and generated untracked
`frontend/next-env.d.ts` remains untouched.

## Issue scope

Related to #7. Exported-snapshot scoring, demo storage and stored SHAP are implemented.
SHAP was explicitly approved after the original issue excluded it. Production
raw-telemetry-to-feature generation remains unimplemented; the fixture oracle only
verifies snapshots. Daily ingestion/replay, frontend/chat, RAG and deployment are
outside this verified branch scope. No GitHub issue or PR was modified.

Current unpacked manifest SHA256: `3e3c0089d316e8ee8e6fbc51ae777e945a5c932847bb14c22403dd617e49e7a1`.

The task-owned PostgreSQL 17.11 server used loopback port **54723**. It was stopped
after verification, and temporary connection credentials were removed. Existing
user services were not changed.

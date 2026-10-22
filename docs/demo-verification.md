# Demo integration verification — 2026-10-13

> Historical report; original counts and limitations describe its recorded run.
> Current setup uses the packaged versioned directory without an external ZIP.
> Issue #7 is closed under the agreed snapshot scope; see [dataset setup](demo-dataset.md).

This records the historical initial milestone. Current directory setup, full-suite
checks and reproducibility supersede it in [review-fix verification](review-fix-verification.md).

Current checkout was inspected before editing: branch `feat/7-hdd-model-integration`,
previous local milestone commit `4e24a21`. Existing `.gitignore` changes, the supplied
archives and untracked `frontend/next-env.d.ts` were preserved. No frontend edits or
Git staging/commit/push/branch/worktree operations were performed.

Environment: isolated Python 3.10.19, LightGBM 4.6.0, numpy 1.26.4, pandas 2.1.4,
scipy 1.11.4, pyarrow 17.0.0 and psycopg 3.3.6. No Databricks modifications, cloud
provisioning, model fitting, new SHAP or paid API calls were performed.

Verified archive SHA256:
`c4afeb0812c8efb96c376c4c2bec398e69e2fe579897f687f35f6c1c1500c603`.

- All **22** manifest file hashes/sizes match. Model, feature contracts and policy
  match the existing frozen model handoff byte for byte.
- All **266** independently recomputed source-feature snapshots match with rtol=1e-7,
  atol=1e-6 and matching NULLs. The verification oracle remains development tooling.
- Native score maximum absolute error: **1.1102230246251565e-16**, below 1e-12.
- **246** threshold crossings and **20** below-threshold comparisons match the package.
  **31** saved emissions are imported from recorded operational status, not replayed.
- Initial public CLI import stores **266** snapshots, scores, decisions, observed drive
  metadata records and observable notes; **7,779** visible plus **261** warm-up
  telemetry observations (**8,040** total). All exported snapshot/prediction IDs and
  model/pipeline/policy references are retained.
- Repeat CLI import inserts **zero** records in every category. Tests prohibit score
  calculation and policy replay on identical repeats.
- Real PostgreSQL tests preserve every integer/NULL/zero measurement and every
  missing date; the visible window retains **201** absent drive-days. Standard MCP
  reads exclude warm-up even when requesting a longer window.
- Migration 001 is unchanged. Migration 002 upgrades a populated old schema without
  changing old evidence and re-applies safely through checksum tracking.
- A conflicting saved score fails after telemetry insertion and rolls back all
  source, dataset, telemetry, snapshot, score and decision writes. Altered archive
  provenance under the existing dataset identity is rejected.
- Application outcome files/columns, known outcome/curation provenance keys and
  evaluation-only references are rejected. Private evaluation payload/manifest
  curation sentinels do not enter source provenance or stored evidence.
- Real MCP-client tests retrieve separate selected drives with exact date/snapshot
  context, source metadata/notes and SMART 191. Mismatched snapshots return missing
  evidence; future dates are rejected. Reads do not create an inference scorer.
- Explanations remain unavailable, with exact prediction/snapshot/checksum references.
  Saved-status streams have no reconstructed resumable cooldown state.
- Full source backend suite: **60 passed, zero skipped**. Final installed-wheel
  verification reproduces the same source-feature and score results.
- Installed-wheel migration checks confirm SQL resources 001/002 are packaged and
  can upgrade and re-run against an isolated local PostgreSQL schema.

Tests used a new, password-protected **PostgreSQL 17.11** cluster bound only to
**127.0.0.1:64512**, without registering a system service or changing existing
services. It was stopped after verification; temporary connection credentials were
removed. No Docker repairs or existing database resets were attempted.

Issue #7 remains open because production raw-to-feature adaptation is still required
and was explicitly excluded from this milestone. The bounded authoritative demo is
now imported; full-fleet completeness, new explanations and a resumable historical
operational-state handoff are not claimed. See `demo-dataset.md` for commands,
contracts and evidence boundaries.

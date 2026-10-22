# Snapshot/storage milestone verification — 2026-10-13

> Historical report. Issue #7 is now closed under the precomputed-snapshot
> scope. The authoritative packaged demo and stored SHAP are integrated; raw-feature
> adaptation is outside version one. See [current dataset setup](demo-dataset.md)
> and [stored explanations](stored-explanations.md). Old pending-export notes below describe that run.

Issue #7 was read through the authenticated local GitHub client. It remains open;
raw-feature adaptation is still required. No frontend or Git branch/staging changes
are part of this milestone.

Verified on Windows, isolated Python 3.10.19, LightGBM 4.6.0, numpy 1.26.4,
pandas 2.1.4, scipy 1.11.4 and psycopg 3.3.6. PostgreSQL 17.11 ran in an isolated,
password-protected loopback cluster without a system service. Docker Desktop could
not start because of a local engine initialization error. Compose configuration
validation passed; starting the Compose service itself was not verified here.

- All 45 manifest file sizes/checksums match the original supplied ZIP.
- Native model: 246 trees, 79 inputs; category/feature order verified.
- All 581 snapshots across eight fixture drives reproduce saved scores exactly:
  maximum absolute error 0.0, allowed tolerance 1e-12.
- Frozen thresholds, crossings, emitted/suppressed alerts and persisted 37-row batches
  reproduce the saved fixture. Calendar cooldown boundary t+8, unknown state and
  invalid batch rollback are tested.
- Twelve independent feature anchors match with rtol=1e-7, atol=1e-6 and matching
  NULLs. The original handoff verifier also passes its slope-NULL/gap checks.
- Final backend suite: **51 passed, zero skipped** with real PostgreSQL tests enabled.
- Public CLI: migrations applied twice safely; fixture import stores 581 snapshots,
  581 scores, 581 separate decisions and 220 labelled recovered telemetry rows.
  Identical repeat imports insert zero records and do not rerun inference.
- Conflicting snapshots/telemetry reject atomically. Out-of-order imports leave scores
  and cooldown state unchanged. Database triggers protect immutable evidence.
- Stored repository/MCP reads do not create a scorer. Historical context prevents
  future-date reads. Missing explanation evidence is explicit. Explanation references
  require exact snapshot/model hashes.
- Built and installed the final wheel; packaged inference reproduces the same fixture.
  Installed-wheel migrations/import/retrieval also pass against PostgreSQL.
- JSON contract examples are taken from actual labelled fixture scoring/storage;
  no telemetry values or missing dates are invented.
- No Databricks changes, model fitting, new SHAP, paid API calls, cloud provisioning,
  staging, commits, pushes or branch/worktree changes were performed.

See `prediction-storage.md` for reproducible commands, contracts, tolerances, source
limitations and remaining raw-feature work. The chosen demo date/fleet and authoritative
telemetry export remain pending. External alert-state restoration needs an explicit
handoff contract; current imports restore their own persisted stream state, or require
a justified explicit cold start, or leave emitted alerts unknown.

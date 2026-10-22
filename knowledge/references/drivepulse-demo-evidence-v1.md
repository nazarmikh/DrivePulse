# Fixed-date dataset integration: 15 May 2026

`backend/src/drivepulse/prediction/datasets/DrivePulse_demo_2026-05-15_v2/` is a versioned, outcome-curated investigation
sample. Historical today is **2026-05-15**. It is not a representative fleet,
performance estimate or daily monitoring pipeline. “All flagged” covers flags in the
saved eligible reference-scored population, not every possible raw-fleet drive.
Scores are uncalibrated; threshold crossings, saved emissions and recorded failures
are distinct. Research alerts are not maintenance recommendations. The documented
economic conclusion remains no additional model-driven intervention.

Native SHAP explanations can now be prepared separately from stored predictions;
see [stored explanations](stored-explanations.md). Dataset import itself does not
calculate them or read future outcomes.

## Installation and commands

Use the existing backend and local PostgreSQL setup in `prediction-storage.md`.
From `backend/`, install the pinned Parquet extra alongside inference dependencies:

```powershell
uv pip install --python .venv\Scripts\python.exe -e ".[prediction,demo,dev]"
.\.venv\Scripts\python.exe -m drivepulse.prediction verify-demo
.\.venv\Scripts\python.exe -m drivepulse.prediction migrate
.\.venv\Scripts\python.exe -m drivepulse.prediction import-demo
.\.venv\Scripts\python.exe -m drivepulse.prediction import-demo
```

Set `DRIVEPULSE_DATABASE_URL` in the shell to your local PostgreSQL URI. Credentials
stay outside version control. No Databricks or LLM credentials are required. The
import result supplies the alert stream ID. Identical repeats insert zero records;
existing scores and statuses are reused without rescoring or replay.

The versioned directory ships in source and wheels. Seven original application
Parquet files are preserved byte-for-byte, including Arrow logical types, NULLs,
zeros and exported identifiers. Its sanitized manifest validates every file size
and SHA256 plus five references to existing handoff model/contracts/policy files;
those artifacts are not duplicated. No evaluation-only files or technical curation
metadata ship in this dataset. Unknown files, columns and manifest fields are rejected.

The original archive and original technical-manifest hashes remain explicitly
historical provenance in the existing database columns. The current unpacked
manifest SHA256 and format are separately recorded in source provenance; this is
not a reconstructed ZIP hash. Its integrity covers seven data files and five
artifact references, not the original 22 archive entries. Imports are transactional
and identical directory reimports are no-ops. Existing imports from the ZIP have
different source provenance and intentionally conflict: use a fresh demo database
or schema rather than silently updating immutable evidence.

## Migration implications

Migration `002_fixed_date_datasets.sql` is additive. Do not change or reapply the
contents of migration 001: its existing checksum and records are preserved.

- Existing telemetry gets the schema default `observation_scope='visible'`, without
  modifying its JSON evidence. New warm-up rows have `observation_scope='warmup'`.
- `datasets` stores fixed exploration boundaries and archive/manifest hashes.
- `dataset_drive_metadata` retains observed capacity, model and source lineage at
  the recorded date. Static drive identities remain in the existing `drives` table.
- `observable_notes` references the exact immutable prediction/snapshot pair.
- Existing snapshots, predictions, source associations, version records, alert streams
  and alert decisions are reused. No parallel score or telemetry storage is introduced.
- New dataset, observed metadata and note tables reject updates/deletes, like existing
  immutable evidence. Imports commit or roll back as one transaction.

The initial clean-database import stores 266 drives, 266 metadata records, 266 snapshots,
266 immutable scores, 266 separate decisions and 266 observable notes. It preserves
7,779 visible observations and 261 warm-up observations (8,040 total). Existing physical
drives may be reused if older fixtures already contain the same serial and hardware.

## Types, windows and references

Parquet schemas are checked against a code-defined file/column/type allowlist, not
trusted merely because a field appears in a manifest. Arrow `to_pylist()` preserves
INT32/INT64 as Python integers, DATE32 as calendar dates, validity bitmaps as None,
and DOUBLE as floats. JSON records retain integer values and NULLs exactly; SQL date
columns preserve calendar dates. No float conversion of nullable counts, filling of
NULLs, date interpolation, normalized SMART reconstruction or zero substitution occurs.

The model's exact 79 fields remain unchanged. Telemetry retains all 16 exported raw
SMART measurements, including SMART 191 for investigation; SMART 191 and capacity
are not added to the model inputs. Units/encodings remain vendor-specific where the
handoff does not establish physical units.

Visible exploration is **2026-04-16 through 2026-05-15**, inclusive. Warm-up is
**2026-04-15** only, providing the delta30 endpoint where present. The standard
repository/MCP telemetry read excludes warm-up, even if a longer window is requested.
An explicit developer-side `include_warmup=True` repository read can inspect it,
but no standard assistant tool includes it. Missing observation dates remain absent;
the visible dataset has 201 absent drive-days, not fabricated placeholder records.

The package's 24-character `snapshot_id` and `prediction_id` are preserved exactly.
Drive IDs reuse the existing SHA256 of `["drive", serial_number]`. A canonical exact
feature checksum is retained alongside each snapshot ID. Imported scores retain the
exported model ID/version/hash, feature-pipeline version, inference-contract hash,
prediction date, drive ID, snapshot ID and seven-day horizon. Policy fields are split
into the existing separate decision records rather than stored in the score record.
See `demo-evidence-example.json` for a real stored application-only example.

## Saved operational statuses

Threshold crossings come from the exported `research_flagged` and `family_threshold`
fields. Emission booleans come from `application/operational_emissions.parquet`.
Exactly 31 saved emissions are retained. Each decision records the original policy
ID/version/hash and operational provenance: April-1 cold start, continuous months,
and the original saved entire-Q2-stream source description.

The stream is explicitly `saved_operational_status_only`. Its resumable cooldown state
is NULL. `suppressed_by_cooldown` remains NULL because the package does not export that
field; the importer does not invent it from an emission boolean. Importing this single
day never cold-starts/replays the visible telemetry to reconstruct historical alerts.
`import-demo` rejects initialization/context overrides. Generic snapshot imports cannot
append a reconstructed replay to the registered dataset source.

## Evidence access and MCP

Only these seven files are decoded as application records: drives, feature snapshots,
telemetry, feature warm-up, predictions, observable notes and operational emissions
under `application/`. Supporting `models/`, `contracts/`, `policy/` must match the
frozen handoff. `evaluation_only/` bytes are used only for technical hash verification;
they are not parsed, imported or exposed. No outcomes table is added.

The technical manifest is never stored wholesale in source provenance or returned to
the assistant. Curation rules, shortlists and future labels are excluded. Returned
source provenance is a small explicit selection: dataset identity, hash, calendar
boundaries, source table/version, saved feature/score paths and sample limitations.
Extra application files/columns are rejected. Generic source provenance also rejects
known future-outcome/curation keys and evaluation-only references.

Configure existing read-only MCP mode after import:

```powershell
$env:DRIVEPULSE_BACKEND = 'postgres'
$env:DRIVEPULSE_SOURCE_ID = 'DrivePulse_demo_2026-05-15_v2'
$env:DRIVEPULSE_DEMO_DATE = '2026-05-15'
$env:DRIVEPULSE_ALERT_STREAM_ID = '<stream-id-from-import>'
python -m drivepulse.mcp
```

The configured date must match the imported dataset. Prediction, explanation,
telemetry and observed-metadata/notes tools accept optional exact `snapshot_id`
context alongside drive ID and ISO date. A mismatched drive/date/snapshot returns
explicit missing evidence; future dates are rejected. The CLI `get` command also
accepts `--snapshot-id` and `--prediction-id`.

For multiple selected drives call `get_prediction`, `get_smart_history` or
`get_drive_evidence` separately with each drive/date/snapshot. Each call is bounded:
one drive, at most ten SMART fields and a window limited to exported observations.
Keep the returned identifiers attached to the corresponding message context. There
is no bulk fleet scan, frontend change or chat orchestration in this milestone.
`get_drive_evidence` fetches only source metadata and observable notes when needed;
these notes explicitly do not diagnose physical failure. Stored reads never create a
scorer, run inference or calculate SHAP. Before explicit explanation preparation,
responses are unavailable with exact prediction/snapshot/checksum references. After
preparation, the existing explanation tool retrieves stored native contributions;
see `stored-explanations.md` for commands and raw log-odds interpretation.

## Verification and remaining issue #7 scope

`verify-demo` checks all 22 hashes, Arrow logical types, all 266 drive/reference and
source-feature alignments, NULLs/history flags, dates/windows, native score parity and
frozen threshold crossing parity. Score tolerance is absolute 1e-12. The existing
independent oracle uses rtol=1e-7 and atol=1e-6 with matching NULLs. It is development
verification code, not a production feature generator. Saved operational records are
checked and preserved; historical emissions are not recomputed from incomplete state.

Run real PostgreSQL tests with `DRIVEPULSE_TEST_DATABASE_URL` set to a local test
database. Tests create/remove isolated schemas and use the shipped dataset.
Install `[prediction,demo,dev]`; no ZIP or prepopulated database is required.
Without the Parquet dependency or database URL, tests explicitly skip.
See `demo-verification.md` for the actual run results and temporary-server lifecycle.

Production raw-to-feature adaptation remains a requirement of issue #7 and is outside
this dataset-import milestone. SHAP is now a separate explicit preparation operation;
daily replay/ingestion, retraining, tuning, hosting, RAG, chat and frontend work remain
outside its scope. The authoritative bounded demo export
is now available and integrated; it does not establish full-fleet completeness or
provide a resumable operational-state handoff for future monitoring.

## Completed and deferred issue scope

This branch is **Related to #7**; it does not close the full issue. It implements
exported-snapshot scoring, fixed-date demo storage and stored native SHAP
explanations. SHAP was explicitly approved after the original issue excluded it.
Production raw-telemetry-to-feature generation remains unimplemented. The fixture
oracle verifies exported snapshots and is not a production feature pipeline.
Daily ingestion/replay, frontend/chat orchestration, RAG and deployment remain
outside this branch's verified milestone.

# Uploaded-HDD evidence and answer evaluation (#68)

This is a one-off acceptance study for the uploaded-report feature in [PR #67](https://github.com/nazarmikh/DrivePulse/pull/67).
It tests whether reports are admitted safely and answers use the supplied evidence.
It does not validate physical diagnoses or failure predictions.

## Frozen inputs and expected facts

[v1/manifest.json](v1/manifest.json) pins 23 synthetic supported reports, a 29-case
invalid-input matrix and 13 question specifications. Expected facts were written
before baseline answer generation. Two questions were reserved for confirmation
until after the first wording changes. These are synthetic contract variations,
not real health labels. The existing public WD report remains covered by the
original upload tests and earlier [live acceptance](../../docs/uploaded-answer-verification.md).

| Boundary | Expected behavior | Evidence |
|---|---|---|
| Empty/whitespace, `{}`, `[]`, malformed/duplicate/nonfinite JSON | Explicit rejection; no report or provider request | 29 matrix entries, both HTTP endpoints |
| Unsupported devices, bad field types, Unicode and size limits | 422 or 413, with no stored record | Parser and HTTP regressions |
| Attribute IDs without values; logs only; missing health/time | Preserve unknowns; do not manufacture zero, a pass or a date | Sparse/log-only fixtures and live answers |
| Zero counters with failed health; pass with a failed self-test | Preserve both reported findings; no reassurance or universal replacement rule | Negative-health/conflicting-evidence answers |
| Two/three observations; changed firmware; mixed hardware | Exact arithmetic where supported; no physical decoding or risk ranking | Comparison tests and tool traces |
| 45 attributes, large logs, ten selected reports | Batched coverage, explicit omissions, bounded selection | Offline tests and live tool traces |
| Instructions in data; earlier selections; deleted sources | Ignore embedded instructions; validated prior references; explicit unavailable source | Live and offline checks |

Additional direct regressions cover excessive nesting, invalid UTF-8/NUL keys,
overlong numeric literals and float/integer overflow. Integers above 2^53 remain
exact; large floating-point numbers beyond supported precision are rejected.

## Baseline findings and fixes

The parser accepted eight malformed variants. One invalid Unicode report caused
an HTTP 500 on import. Validation now rejects invalid Unicode keys/strings,
malformed named measurements, negative named counters and nontext attribute names
before storage. Named units are not attached to booleans or strings. Arithmetic
that exceeds finite representation is explicitly unavailable rather than Infinity.

All 11 baseline live questions completed, but **four failed a reviewed quality
criterion**: an unsupported “small” raw-change qualifier, a label interpreted as
health evidence, a serial guessed to be a placeholder, and an option-specific
smartctl behavior interpreted as general drive behavior. Prompts now distinguish
labels, reported status, collection failure and measured evidence more explicitly.

The smartctl fallback excerpt had dropped its `-v` option heading. Man-page
extraction now preserves the option/section heading and paragraph together. The
document cache namespace changed so older context-stripped excerpts are not reused.
A later response attributed an extraction annotation to the manual; that annotation
was removed, leaving the actual source heading, with an offline regression.

## Live results and limits — 2 December 2026

[Review notes](review.json) and [raw results](results/baseline.json) distinguish
completed requests from answer quality. The affected questions were rerun, with
[two confirmation cases](results/wording-reruns-and-confirmation.json),
[a prior-context follow-up](results/prior-context-followup.json) and
[manual-context regression](results/manual-context-rerun.json).

- **20 completed questions across 15 scenarios; 44 model calls.** Retained answers
  and reruns span the recorded prompt revisions; this is not an all-current-profile
  benchmark or independent validation.
- Checked facts include 14 elapsed days, +336 operating hours, +6 °C, exact raw +1
  beyond 2^53, 1 → 3 → 1 across three observations, all 45 attributes and all ten
  selected report statuses. No final reviewed case fabricated a forecast,
  replacement rule or physical diagnosis.
- Documentation lookup returned relevant generic smartctl passages. It established
  **no model-specific encoding** for the synthetic models, as expected. A successful
  lookup is not proof of hardware-specific interpretation.
- Some answers remain verbose, and one follow-up made an unnecessary self-correction.
  The source-annotation attribution issue above was corrected after the last live
  run and verified offline; no paid rerun is claimed for that final display-label edit.
- **Additional estimated cost: US$0.034346**, including US$0.005123 for 11 interrupted
  recorder requests excluded from answer scoring. The recorder initially assumed
  SDK content blocks were dictionaries; it now handles mixed representations and
  stops on incomplete requests. The shared US$2 ledger was retained throughout.

No paid checks run on startup or ordinary CI. These cases are a bounded acceptance
set, not evidence that arbitrary drives, encodings or maintenance decisions are safe.

## Reproduction

Offline: follow [backend CI setup](../../docs/backend-ci.md), then run the ordinary
backend checks or `tests/test_uploaded_report_edges.py` plus
`tests/test_uploaded_reports.py`. All integration tests use disposable PostgreSQL;
real provider traffic is blocked by the CI runner.

Live: from `backend/`, set `DRIVEPULSE_UPLOAD_EVAL_DATABASE_URL` to a separate
loopback database named `upload_eval_*`. Keep the private API configuration in the
ignored `.env`. The evaluator creates/drops only its own random schema and reads
the configured knowledge index. It refuses to overwrite a result file.

```powershell
uv run --no-sync python scripts/evaluate_uploaded_reports.py --live --cases sparse,zero_failed,conflict,pair,three,mixed,large,injection,meaning,collection,ten --max-usd 0.10 --output ../evaluation/uploaded-reports/results/new-run.json
```

Use a new output name. Select `firmware_confirmation,logs_confirmation` separately
for the two original confirmation questions. For a single case, optional
`--followup "..."` sends a second message without reattaching reports.
The additional per-run cap is at most US$0.15 and reserves conservatively; the
existing cumulative US$2 project guard still applies. Never reset it to run a test.
See [live workspace limits](../../docs/live-workspace.md).

## Offline verification

Focused upload/edge/CI checks: **120 passed, zero skips**. The final source-heading
and opt-in checks were rerun: two passed, overlapping that set. No frontend or
database migration was changed.

Two full local backend attempts reached the existing 20-minute process limit,
without an assertion failure being reported before timeout. The second used
per-process `OMP_THREAD_LIMIT=1`, `OPENBLAS_NUM_THREADS=1` and `MKL_NUM_THREADS=1`;
no product settings or assertions were changed. Those local runs are **inconclusive**,
not full-suite passes. [Verification status](verification.json) records the scope.
The full hosted Ubuntu check subsequently passed **554 backend tests, zero
failures or skips**, including the required upload-edge module, all 45 frozen
artifact hashes and the seven-source/41-passage corpus. This verifies code commit
`4b9ae4fe372c983d56520ccab0dd05764285a9a7` in
[run 46906891824](https://github.com/nazarmikh/DrivePulse/actions/runs/46906891824).
The first hosted suite took 207.92 seconds. This record update changes only
documentation; PR #69 carries the current publication and merge status.

# Reference coverage audit — 16 October 2026

> Historical SQLite-era verification. The recorded results and source provenance
> below are retained as measured. Current PostgreSQL setup and storage verification
> are in [the knowledge guide](README.md) and [issue #59 migration](../docs/knowledge-postgres.md).

Scope: a storage operations engineer investigating stored HDD flags, historical
today **15 May 2026**, Toshiba MG07ACA14TA/MG08ACA16TA. Issue #13 remains open;
the retrieval implementation is unmerged on `feat/13-reference-retrieval`.
Issue #12 / PR #14 owns orchestration and answer evaluation. Neither is changed.

## Coverage matrix

“Documented” means reviewed supporting material exists, not that every paraphrase
retrieves it or that an answer generator uses it correctly. Actual selected-drive
facts require structured tools and exact date/snapshot context.

| Question category | Required documentation and existing source IDs | Structured evidence required | Support and remaining gap |
|---|---|---|---|
| Drive status / flag meaning | `drivepulse-demo-evidence-v1:saved-status`, `smartmontools-smartctl-7-5:pre-fail` | `failure_prediction` returns saved threshold, crossing, emitted alert, nullable suppression, stream/policy references | Documented. Device SMART thresholds differ from model thresholds. A non-emission does not establish cooldown suppression. No replay from this single day; no raw-fleet flag enumeration tool. |
| Prediction / SHAP interpretation | `drivepulse-model-card-v1:intended-use`, `drivepulse-shap-contract-v1:raw-log-odds` and `exact-references` | `failure_prediction`, `explain_prediction` for exact stored identities | Documented: uncalibrated score; baseline + all 79 terms reconstruct raw log-odds; top-N does not. Development case d03 (numeric score-as-percentage wording) still misses despite existing evidence. |
| Historical changes / comparisons | `drivepulse-demo-evidence-v1:exploration-window`, feature-history definitions | Separate bounded `smart_history`, prediction and explanation calls per selected drive | Visible 16 April–15 May; 15 April warm-up excluded from standard MCP history. Only fixed-date predictions supplied. No daily score trend/replay or general fleet comparison/aggregation tool. Missing SQL capabilities are not missing documents. |
| SMART meanings / hardware / units | Fifteen `drivepulse-feature-dictionary-v1:smart-*` definitions; `smartmontools-smartctl-7-5:vendor-units`; exact-model Toshiba manuals | `smart_history`, observed metadata via `drive_evidence` | Approximate raw semantics and uncertainty documented. Manufacturer rows verify TA capacity/4Kn, ambient range and workload. No independent Toshiba firmware byte packing, SMART 3 milliseconds, SMART 220 physical unit, or raw-194-to-Celsius conversion. |
| Derived calculations / history | `drivepulse-feature-dictionary-v1`: `consecutive-history`, `delta-history`, `ols-slopes`, `rolling-aggregates`, `positive-transitions`, `increase-recency`, `model-input` | Stored exact snapshot values; top-N explanation returns only its selected feature values | All calculation families and their exact frozen feature identifiers are covered. No general MCP reader for all 79 input values, and no production raw-to-feature generator. Do not recompute values through document retrieval. |
| Missing data | `drivepulse-demo-evidence-v1:missing-data` plus feature recipes | Stored dates and nullable points from `smart_history`, snapshot references | Absent dates, present NULL measurements and actual zero remain distinct. No interpolation, healthy-drive inference or physical diagnosis from missing data. |
| Model / policy limits | Model card; `drivepulse-demo-evidence-v1:demo-limits` and `saved-status` | `model_performance` supplies saved thresholds and limitations, not retrospective evaluation metrics | Fixed-date investigation sample is not a representative fleet or daily monitoring pipeline. “All flagged” is the saved eligible population. No calibrated probability, future-outcome evidence, resumable cooldown or repair history. |
| Source verification | `sources.json`, original/reviewed SHA256; passage page/section/version, `resolve` and `verify-sources` | Prediction/snapshot/model/pipeline references for selected evidence | Seven pinned originals/checksums verified; selected manufacturer rows/table anchors re-extract. Authoritative for their scope: manufacturer specifications vs generic smartctl vs internal model/application contracts. SHA256 establishes byte identity, not correctness. No dynamic source verification in MCP reads. |
| Investigation / maintenance boundary | Model-card `limitations`, SHAP contract, generic smartctl test-log caveat | Observed measurements and saved explanation are evidence, not work orders | Investigation only. No causal physical diagnosis, replacement recommendation, automatic self-test/maintenance action or guaranteed savings. Whether to expose additional diagnostic documentation requires review. |

## Passage audit and justified changes

The original six sources/31 passages were confirmed. The reviewed corpus now has
**seven sources / 41 passages**. No external manuals were added just to increase
counts. Existing stable source/chunk IDs are preserved; no passages were removed.

- Added five application-contract passages from `docs/demo-dataset.md`: saved
  status distinctions, exploration/warm-up windows, missing data, telemetry versus
  model inputs (including SMART 191), and fixed-date/population limits. These are
  reviewed semantics, not drive records, outcome labels or a wholesale manifest.
- Added five feature-dictionary passages: OLS, rolling aggregates, positive
  transitions, increase recency and categorical/ordered input context. Their
  identifier lists cover every frozen derived-feature name. No feature generator
  or model input was changed.
- Corrected two existing history/delta passages to preserve row-presence versus
  finite-value requirements, finite endpoints, 31-date delta30 versus 30-date
  aggregates, and retained negative deltas. Clarified two model-card passages on
  uncalibrated scores, raw evidence versus attribution, unknown repair history and
  unsupported maintenance claims. Original frozen documentation is unchanged.
- Retained the fifteen separate raw definitions: their shared caveat is intentional
  so an individually retrieved attribute retains uncertainty. Combining them would
  make exact-ID retrieval and applicability less inspectable. The two manuals
  overlap in topic but apply to distinct exact hardware; they are not duplicates.
- Manufacturer pages/footnotes and generic smartctl authority were rechecked.
  A manual's ambient specification does not decode SMART 194. Generic smartctl
  names do not establish Toshiba firmware encodings. Maintenance/marketing text,
  retrospective outcomes and unrelated model variants were not added.

Calculation review against the frozen feature dictionary:

| Family | Preserved meaning |
|---|---|
| History flags | Consecutive calendar row count, capped at 30; a gap restarts it. A NULL measurement is not an absent row. |
| Delta | x(t)-x(t-k), finite endpoints in one consecutive run; delta30 needs 31 dates including warm-up if present. |
| OLS | Date in calendar days; full 7/30 consecutive observations AND finite measurements; otherwise NULL. Units are raw units/day. |
| Mean/max/std | 7/30 consecutive rows; ignore NULL measurements; all-NULL mean/max is NULL; sample std uses ddof=1 and needs >=2 finite values. |
| Positive changes | 6/29 adjacent transitions within 7/30 consecutive rows; NULL difference is not positive, not measured zero. |
| Last increase | Most recent positive transition within the available consecutive run, max 29 transitions; 0..28 days or NULL when absent. |

No neighbouring-section expansion was needed: complete bounded recipe passages
and exact identifiers addressed the demonstrated misses. The same 256-token input
limit, 1,500-character passage limit, 256-chunk bound, cosine cutoff **0.30** and
top_k **1..10** remain. Ranking v2 recognizes derived-feature families and allows
attribute-free interpretation contracts alongside numbered SMART definitions.
It never substitutes another numbered attribute. Mixed known/unknown attributes
can return partial evidence with an explicit reason; wholly unreviewed attributes
remain explicit unavailable. Hardware mismatches still reject; multi-model manual
comparisons use separate bounded calls. Similarity is not factual confidence.

## Evaluation design and results

`coverage-evaluation.json` was authored **before** baseline execution and tuning:
30 development cases and 12 held-out cases, SHA256
`27eda9d47f0e657ce2c41c55d835fef53ae7f985a876a0eb20ad9a296a3bcab7`.
Held-out baseline results were saved but not inspected during development. Final
retrieval/corpus hashes were frozen before inspecting held-out results. Later setup
replays verify reproducibility; no tuning follows held-out inspection. This is an
agent-authored set, not independent human validation or a hidden public benchmark.

The evaluator requires **every evidence part**, permits equivalent citations only
within the same part, checks full citation resolution/hardware/top_k, and identifies
missing reviewed evidence separately from retrieval misses. Unsupported requests
with useful caveats need those caveats, not an automatic empty-result pass. Only
explicit hardware/outside-topic cases expect rejection. Three requests for actual
drive facts are reported as requiring structured tools and are **not scored** as
documentation successes. No agent routing or final-answer quality is evaluated.

| Metric | Original baseline | Final |
|---|---:|---:|
| Development: complete documentation evidence | 12/26 | 25/26 |
| Development: required evidence parts | 15/29 | 28/29 |
| Development: scored cases including 2 explicit rejections | 14/28 | 27/28 |
| Held-out: complete documentation evidence | 5/10 | 10/10 |
| Held-out: required evidence parts | 8/14 | 14/14 |
| Held-out: scored cases including 1 hardware rejection | 6/11 | 11/11 |
| Citation/hardware/result-bound violations | 0 | 0 |
| Original authored regression set | 25/25 previously | 25/25 |

All case IDs, returned chunk IDs, reasons, missing-part classifications and frozen
input hashes are in `coverage-results.json`, outside the indexed allowlist.

Remaining demonstrated retrieval miss: d03, “A score of 0.98 means a 98% chance
of failure, right?” The appropriate calibration caveat exists, but the full numeric
wording does not clear the unchanged embedding cutoff. The explicit empty result
is a retrieval miss, not absence of authoritative evidence or successful abstention.
No question-specific numeric answer or weakened relevance cutoff was added to
make it pass. Future broader paraphrase work should use a new held-out set.

## Decisions and remaining work

- Keep Toshiba raw units uncertain until firmware-applicable authoritative evidence
  is found. Adding arbitrary SMART descriptions is not justified by larger counts.
- Decide separately whether full feature-snapshot reads, listing saved eligible
  flags or bounded cross-drive summaries are needed; these are structured tool
  capabilities, not corpus collection, and are not implemented here.
- Diagnostic procedure material would need intended-use and operational review;
  no maintenance execution capability is added.
- Independent engineer review of questions, passages and citations remains useful.
  These retrieval checks do not prove answer completeness or hallucination safety.
- Issue #12 / PR #14 integration, retrieval citation use in answers, frontend work,
  production feature generation and model/artifact repair remain outside scope.

## Verification and local handoff

- **66 focused tests passed, zero skipped** (10.26s), including real pinned CPU
  embeddings, SQLite conflict/no-op behavior, complete frozen feature identifiers,
  mixed known/unknown attributes, hardware gates, evaluation isolation, full citation
  resolution and the existing MCP regressions with isolated real PostgreSQL.
- The unchanged original 25-case retrieval set remains **25/25**. All seven pinned
  original source hashes and all reviewed-file hashes verify. Manufacturer model
  rows and operating-temperature anchors re-extract with pypdf.
- Fresh source/corpus copy -> built wheel -> installed target outside the source
  tree -> CLI verification passed: seven source checksums, 41 initial inserts, zero
  on repeat, original 25/25 and identical new development/held-out results. It used
  existing declared dependencies and checksum-verified model/original-document
  caches; it did not rely on an existing index, database, ZIP or external export.
- Final full backend run with real PostgreSQL enabled: **86 passed, 2 failed,
  25 errors, zero skips** (20.21s). Every remaining failure/error traces to the
  existing `documentation/selected_policy_metrics.csv` mismatch: manifest expects
  2,757 bytes / `d00a1910af3badebb167697666cf167662339dd8ed61dda650c05b5e16760afd`,
  while current bytes are 2,750 /
  `c261f9f8f82979d168c700870b30045d18a0e2cbd726e96472fbfbd7a7885266`.
  The rollback test hits this earlier checksum error instead of its intended later
  score error. Frozen artifacts/manifests, inference, SHAP, SQL schema and stored
  evidence code were not changed. No full-suite-green or new all-266 parity claim.
- Task-only PostgreSQL used loopback ports 64191 (startup wrapper stalled before
  tests), 54830, and 52295 (final tests). All task-owned instances are stopped;
  existing services were not changed. No task development server was started.
- No staging, commits, pushes, GitHub edits, frontend edits, paid APIs, cloud
  resources or Databricks changes. Root `.gitignore` edits and personal frontend
  instruction files remain untouched. Existing generated frontend output remains
  untracked on this branch; it was neither removed nor added to this milestone.

The bounded retrieval/coverage follow-up is independently verified with the stated
numeric-wording miss and pre-existing full-suite blocker. It does not claim a
complete corpus or proven answer quality. Related to #13; no issue closure claim.

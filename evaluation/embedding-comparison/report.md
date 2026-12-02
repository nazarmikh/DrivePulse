> Historical pilot result. The [expanded investigation](expanded-study/report.md)
> supersedes its provisional model recommendation; the measurements below are retained.

# DrivePulse embedding comparison — 27 November 2026

Related to [issue #61](https://github.com/nazarmikh/DrivePulse/issues/61).
Measured against checkout `2ad97e2` (PostgreSQL retrieval consolidation, PR #60).
No application behavior, database records or private configuration was changed.

## Decision

**Keep MiniLM-L6-v2 and the existing 0.30 cutoff for the current application.**
All four candidates ran successfully on the developer laptop. Larger models are
technically feasible, but this bounded comparison does not establish a sufficient
full-pipeline quality improvement to justify replacing the existing encoder.

Arctic is a credible low-cost alternative for a later experiment. Qwen improves
unfiltered ranking on this small set but takes about 55 times MiniLM's median query
time in the measured configurations. Jina trades fewer unsupported-result sets for
lower expected-evidence coverage here and has a noncommercial license. None of
these observations establishes that one model is universally best or worst.

## Method and provenance

- Original seven-source, 41-passage reviewed corpus, fingerprint
  `e538bfa34753b56d3a86085a7aa177821e678fa1ab0be01c3691a1256514193c`.
- 107 development cases: 78 supported, 29 unsupported. This includes all previously
  inspected regression/coverage/routing cases and 20 newly authored development
  cases. Previously held-out questions were explicitly treated as development.
- 36 new, agent-authored reserved cases: 24 supported, 12 unsupported. Test queries
  use different wording on the same reviewed corpus; there is no independent human
  validation or claim of unseen-domain generalization.
- Protocol, passage records and expected evidence groups were hashed before the
  first candidate retrieval results. All four models' development-selected settings
  were frozen together before scoring any test result. Test-driven tuning was not
  performed; later diagnosis did not alter labels or settings.
- Each model/mode uses the same cutoff grid, from 0.00 to 0.94 in steps of 0.02.
  Selection maximizes the mean of supported-case completeness and unsupported-case
  rejection, with the predeclared tie-breaks. This is an engineering objective, not
  a calibrated statistical confidence estimate.
- Dense mode is original-query cosine ranking without metadata filtering. Hybrid
  mode calls the actual `KnowledgeIndex.search` implementation with cached
  embeddings and an in-memory row provider. It preserves production topic/hardware
  gates, query rewriting, lexical/SMART/recipe bonuses and result bounds. Only its
  experimental cosine cutoff varies. No PostgreSQL connection is made.
- All new test calls use top five. Existing development calls use top three or five
  as originally specified. Multi-call development cases score the evidence union.

## Main test results: full hybrid pipeline

| Model | Dev-selected cutoff | Complete supported cases | Required evidence parts | MRR@5 | Unsupported queries returning candidates |
| --- | ---: | ---: | ---: | ---: | ---: |
| MiniLM | 0.30 | **20/24** | **22/26** | **0.896** | 3/12 |
| Arctic XS | 0.58 | 20/24 | 21/26 | 0.854 | 3/12 |
| Jina v5 Nano retrieval | 0.40 | 17/24 | 18/26 | 0.729 | **2/12** |
| Qwen3 0.6B | 0.38 | **20/24** | **22/26** | **0.896** | 3/12 |

Complete coverage requires every labelled evidence part to appear. It is **not
answer accuracy**: no LLM was run. Unsupported nonempty results are retrieval
candidate false positives, not measured generated hallucinations. Hardware/unknown
SMART guard rejections are included and must not be attributed solely to embeddings.

Two incomplete test cases demand overlapping caveat sources. For example, the
SHAP scale passage already rejects physical-cause/maintenance interpretations,
but the strict label also requires the model-card limitations passage. Their
partial status is preserved rather than retrospectively changing the test gold.

## Dense retrieval: calibration and ranking are different

The predeclared, development-calibrated dense mode returned complete evidence for
16/24 MiniLM, 14/24 Arctic, 9/24 Jina and 13/24 Qwen cases. Unsupported nonempty
counts were 4/12, 2/12, 1/12 and 0/12 respectively. Some high cutoffs reject useful
evidence as well as unrelated passages; those figures do not isolate ranking.

A **post-hoc descriptive diagnostic**, with no cutoff or metadata rules, gave:

| Model | Complete supported cases in top five | Required parts | MRR@5 |
| --- | ---: | ---: | ---: |
| MiniLM | 21/24 | 23/26 | 0.854 |
| Arctic XS | 22/24 | 24/26 | 0.917 |
| Jina v5 Nano retrieval | 21/24 | 23/26 | 0.896 |
| Qwen3 0.6B | 22/24 | 24/26 | 0.938 |

This supports a modest ranking benefit from Arctic/Qwen on these questions. It
does not make unthresholded retrieval a deployable abstention policy: every
unsupported query then receives candidates. This diagnostic was not used to
retune settings after test inspection.

## Laptop resource measurements

Windows 11 Pro, Lenovo 21KH, Intel Core i7-13700H (14 cores / 20 logical
processors), 31.53 GiB installed RAM. All models use CPU, float32 and two inference
threads. Documents/queries are batched eight at a time for preparation; latency is
60 individual query encodings, comprising 20 fixed development queries repeated
three times after warmup. No network or database I/O is included in query timings.

| Model | Runtime | Median / p95 query | Peak process RSS | Model/config files | Load | Embed 41 passages |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| MiniLM | ONNX Runtime | 9.7 / 14.9 ms | 0.22 GiB | 86.7 MiB | 0.95 s | 2.56 s |
| Arctic XS | ONNX Runtime | 8.1 / 11.8 ms | 0.21 GiB | 86.9 MiB | 0.46 s | 1.39 s |
| Jina v5 Nano | ONNX Runtime | 48.8 / 62.7 ms | 0.64 GiB | 826.3 MiB | 1.55 s | 12.22 s |
| Qwen3 0.6B | PyTorch SDPA | 538.1 / 692.3 ms | 3.68 GiB | 1,151.5 MiB | 31.26 s | 55.72 s |

RSS is process resident memory/high-water working set, not a minimum machine-RAM
requirement or total system use. File sizes exclude shared Python packages.
Framework, mmap/page-cache behavior and background load influence costs. Cold
process/model initialization is included in load time; filesystem caches were not
purged. These are observed local configurations, not a controlled architecture-only
speed benchmark or a guarantee for other laptops.

## Remaining retrieval limitations

- **Wording:** the below-cutoff/guarantee-of-health paraphrase retrieved no passage
  for MiniLM at its frozen cutoff. Do not claim perfect semantic generalization.
- **Topic exclusion:** the saved explanation/version/snapshot question activates
  dataset-context filtering, which can exclude the relevant SHAP contract. A better
  embedding cannot rank a passage after a rule has removed it.
- **Strict/multipart coverage:** some questions need more than a top-five subset
  from one call. One test asks both vendor-unit caution and the specific loaded-hours
  feature; another asks both attribution interpretation and maintenance limitations.
- **Unsupported facts:** MiniLM returned candidates for questions about current
  purchase price, spindle RPM and casing colour, although these facts are absent
  from the reviewed passages. Returned candidates must be checked for actual support.
  This experiment does not establish whether the agent would abstain correctly.

These findings justify a bounded later review of topic filtering, evidence labels
and unsupported-query handling. They were not fixed or tuned using this test set.
A new held-out set is needed to evaluate subsequent changes honestly.

## Verification and reproducibility

- All downloaded files have exact pinned revisions, sizes and SHA256 values in
  `models.json`; published LFS hashes were checked during download. No custom
  model Python was executed. Downloads use verified HTTPS.
- All 41 experimental MiniLM document vectors match the previously verified
  application baseline within `1e-6`; maximum absolute difference `7.45e-8`.
- Single-versus-padded-batch maximum difference: zero for all three ONNX models,
  `1.73e-7` for Qwen. All saved document/query vectors are finite and unit length.
- Maximum tokenized input including prompts: 143 MiniLM, 143 Arctic, 136 Jina,
  152 Qwen. No input was truncated.
- Seven focused tests pass: frozen-input mutation rejection, cache misses,
  multi-part evidence scoring, stable dense ranking/unsupported cases, real hardware
  gates, real query rewriting and no database access from the memory wrapper.
- The final reproducibility check rescored development/test from the saved vectors
  and compared the resulting metrics and passage lists; no model inference required.
- Application source, manifests, corpus, dependencies and private files are not
  changed. The full backend suite is not rerun for these separate research assets.
  There are no frontend changes or paid API calls.

See [README.md](README.md) for commands. `recorded/` contains per-case results,
encoding metadata and hashes, calibration-grid metrics, frozen settings and the
machine-readable summary. The large model files, environment and vector caches
remain local in ignored/scratch experiment output.

# Stored SHAP verification — 2026-10-13

> Historical SHAP verification. The older Python version and migration count
> below describe that run. Current setup supports Python 3.11–3.12 and applies all
> packaged migrations; see [stored explanations](stored-explanations.md).

This records the historical initial milestone. Current directory setup, full-suite
checks and reproducibility supersede it in [review-fix verification](review-fix-verification.md).

Verified on `feat/7-hdd-model-integration`, retaining HEAD `4e24a21` and all pre-existing
uncommitted demo work. SHAP changes add migration 003; migrations 001/002 and the
frontend are unchanged. No staging, commits, pushes, branch/worktree operations,
Databricks changes, paid APIs or deployment were performed.

Used isolated Python 3.10.19, native LightGBM 4.6.0 and the already-pinned numerical
dependencies. A temporary PostgreSQL 17.11 server reused the agent-owned verification
cluster containing the stored demo, on loopback **127.0.0.1:58112**. It was stopped
after verification; its temporary connection credentials were removed. Existing user
services were not changed. No archive, evaluation-only data, future outcomes or
curation labels were read during SHAP preparation/tests.

- **266 explanations** prepared, including all 246 threshold crossings and 20
  below-threshold comparisons. No flag filter controls the preparation query.
- **79 feature contributions plus one baseline** per explanation, with the original
  feature values/order and original hardware categorical encoding.
- Maximum baseline-plus-contribution versus native raw-margin error:
  **1.2434497875801753e-14**, allowed absolute tolerance **1e-8**.
- Maximum sigmoid reconstruction versus stored uncalibrated score error:
  **4.440892098500626e-16**, allowed absolute tolerance **1e-12**.
- Exact prediction/snapshot/checksum/model/pipeline references and full payload
  checksums verified. Foreign keys and immutability triggers enforce stored references.
- Repeat public preparation verifies 266 explanations and inserts **zero** payloads
  or references. Conflicting content rejects the entire transaction, including earlier
  attempted inserts; no partial explanatory batch remains.
- Missing known-prediction explanations and wrong snapshot/date/model/contract/pipeline
  contexts are rejected or explicitly unavailable. Incomplete stored batches fail.
- MCP top-N tests cover 1, 5 and 15 contributors, absolute ranking, stable ties, signs,
  values, baseline, complete/returned counts and raw-log-odds output semantics.
- Retrieval tests disable both model construction and `Booster.predict`; stored MCP
  reads still work and absent explanations do not trigger calculation.
- Preparation file/archive guards prohibit outcome/curation reads. Only eight
  inference-related handoff entries are verified by the explanation loader.
- **38 focused tests passed**, with no skips, covering SHAP and existing MCP/sample
  tool behavior. Broader outcome-fixture verification was intentionally not run in
  this SHAP-only task.
- Final installed-wheel checks verify all three packaged migrations, safe repeated
  preparation, exact stored top-5 retrieval and availability without prefetching terms.

All contribution/baseline values use **raw log-odds**. They are not probability
percentage points, SMART units, physical failure diagnoses or maintenance instructions.
Top-N is only a subset; reconstruction requires all 79 terms. No frontend, chat/RAG,
feature generation, threshold or operational-state changes are included.

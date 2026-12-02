# Reference retrieval verification — 14 October 2026

> Historical SQLite-era verification. The recorded results and source provenance
> below are retained as measured. Current PostgreSQL setup and storage verification
> are in [the knowledge guide](README.md) and [issue #59 migration](../docs/knowledge-postgres.md).

> Historical report. On 22 October 2026, the frozen CSV blocker recorded below
> is resolved by merged PR #16; the current corpus is seven sources / 41 passages.
> See [current setup](README.md), [coverage audit](coverage-audit.md) and
> [backend CI](../docs/backend-ci.md). Original results below are preserved unchanged.

Verified on `feat/13-reference-retrieval`, created from fetched `origin/main` at
`f8891c2`. The existing frontend branch/commit `2e3f053` was preserved. No staging,
pushes, PR/issue edits, Databricks modifications or cloud provisioning during verification.
The implementation was subsequently committed locally as `b7ec427`.

## Completed retrieval checks

- Six reviewed original source hashes verify, including both manufacturer PDFs,
  the pinned smartmontools 7.5 manual, model card, feature dictionary and explanation
  interpretation contract. Selected exact-model table rows and operating-temperature
  table anchors re-extract successfully with pypdf. Table citations retain both the
  main page and capacity/workload footnote pages.
- The final reviewed corpus has **31 passages**, with publisher/version, source
  references, page/section, hardware, identifiers, units and uncertainty preserved.
- Real MiniLM CPU embeddings have **384 dimensions**, finite normalized vectors,
  a pinned model revision/artifact hashes and identical document/query settings.
- Initial import inserts 31 chunks. Identical repeat inserts **zero**, verifies
  existing records and does not re-embed. Changed source/settings conflict; tests
  verify transaction contents remain unchanged. Corrupt vectors/passages are rejected.
- **25/25 authored retrieval cases** pass: 20 supported expected-passage cases within
  top three plus five explicit unsupported/mismatch cases. Most positives use the
  first passage. These are authored coverage cases, not an independent held-out
  benchmark or evidence of answer quality/hallucination reduction.
- **55 focused tests passed, zero skipped**, in the final focused run, covering actual CPU
  embeddings, repeat/conflict behavior, hardware relabelling rejection, strict bounds,
  exact identifiers, resolvable source/chunk IDs, isolation from outcome/credential
  files, empty-result reasons, MCP retrieval and isolated PostgreSQL integration.
- Integrated MCP calls against a populated real PostgreSQL demo and the document
  index pass. All **266 stored prediction** reads and **266 stored explanation**
  reads match the undecorated backend exactly; bounded telemetry reads match for
  two drives. These checks perform no new inference or SHAP preparation.
- ONNX/LightGBM coexistence failed in the initial shared Windows process. A bounded
  local stdio embedding worker resolved it; the dedicated coexistence test and the
  combined PostgreSQL/MCP checks pass. The worker is packaged in the wheel and
  terminates with its owner.
- A wheel built and installed from a separate backend copy prepared a **fresh**
  independent index from the shipped reviewed corpus: 31 initial inserts, zero on
  repeat, and 25/25 expected retrieval cases. Verified model cache artifacts were
  reused rather than redundantly downloaded. The index did not rely on the original
  populated index or database. Explicit model download URLs/hashes are reproducible.

## Full regression limitation — not a full backend pass

Final full-suite attempt with real isolated PostgreSQL enabled: **75 passed,
2 failed, 25 errors, zero skips**, in 13.95 seconds. The failures/errors originate
from the existing frozen artifact mismatch:

`backend/src/drivepulse/prediction/handoff/documentation/selected_policy_metrics.csv`

- Manifest expects 2,757 bytes and SHA256
  `d00a1910af3badebb167697666cf167662339dd8ed61dda650c05b5e16760afd`.
- Both the `origin/main`/HEAD Git blob and working file have 2,750 bytes and SHA256
  `c261f9f8f82979d168c700870b30045d18a0e2cbd726e96472fbfbd7a7885266`.
- A read-only audit found this as the only mismatch among all frozen manifest files.
  The affected existing fixtures cannot initialize `SnapshotScorer`; one rollback
  test expects a later score-parity error but instead sees this checksum error.
- Frozen artifacts, prediction/SHAP code, storage implementation and migrations
  were deliberately left unchanged. Restoring agreement between the authoritative
  CSV bytes and manifest is separate model/artifact work, outside this task.

The retrieval-specific milestone is independently verified; the branch is **not
claimed full-suite green**. The user accepted a local retrieval commit with this
pre-existing limitation documented; the frozen artifact remains outside scope.

A final installed-wheel check from a new independent corpus/index directory passed:
model artifact validation, 31 initial inserts, zero repeat inserts, and 25/25
retrieval cases. This used the installed package outside the backend source tree
and reused only the checksum-verified embedding model cache. No PostgreSQL server
was needed or started for this final package check.

## Operational and scope handoff

Temporary PostgreSQL 17.11 used loopback **127.0.0.1:53517**, then **127.0.0.1:65252** for final corpus-byte checks from the prior agent-owned
verification cluster. Temporary schemas were cleaned; the server was stopped and
its generated connection file removed. Existing user services were not changed.
The document SQLite index, model cache and original-download cache are generated
under ignored `knowledge/processed/`; they are not repository deliverables.

Model, telemetry and explanation behavior remains delegated to the existing backend.
Only knowledge search gained the optional hardware filter, citation metadata and
local-index wiring. PostgreSQL tables and migrations did not change.

Remaining coverage: independently documented Toshiba SMART raw byte encodings,
firmware/service-specific procedures, additional reviewed sources/derived-feature
questions and broader independent retrieval evaluation. Unknown units remain unknown.
Issue #12 owns answer generation/agent-loop evaluation; no such quality claim is made
here. Source IDs and expected passages are ready in `evaluation-questions.json`.

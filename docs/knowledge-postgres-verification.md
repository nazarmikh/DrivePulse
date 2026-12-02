# PostgreSQL retrieval verification - 27 November 2026

Issue: [#59](https://github.com/nazarmikh/DrivePulse/issues/59). Verification ran in
the existing `DrivePulse-live-workspace` checkout, based on
`9731b9c3740770a29f29f0d49fbe5bdf66dafb6a`. The verified implementation is prepared
for publication on `feat/59-postgres-retrieval`.

Environment: Windows, Python 3.11.16, PostgreSQL 17.11 in Docker, pinned MiniLM
ONNX/tokenizer artifacts and the existing locked backend dependencies. No resolved
package version changed. The retrieval extra now explicitly declares the already
used PostgreSQL driver, with the corresponding two lock-metadata entries.

## SQLite/PostgreSQL parity

Before changing storage, a one-off script captured the existing SQLite index and
91 distinct calls from the original retrieval, coverage and routing case files.
After PostgreSQL ingestion:

- All **41 reviewed passage records** were equal, including IDs, source metadata,
  caveats, references and content checksums.
- All **41 embedding byte strings and embedding checksums** matched exactly.
- All **91 complete search results** were equal, including passage order, scores,
  unsupported-question reasons, hardware metadata and corpus fingerprint.
- Corpus/encoder/chunking configuration matched, apart from the intentionally
  changed storage-engine identifier.
- First ingestion inserted 41 passages; identical repeat inserted zero.
- All seven pinned original-source checks passed; all 45 frozen model artifacts
  passed the strict backend verification.

The current authored retrieval set remains 25/25, routing 23/23, development
documentation coverage 27/28, and reported held-out documentation coverage 11/11.
These are existing authored cases, not a new independent evaluation or evidence of
improved answer quality. The existing coverage gap is unchanged by storage migration.

## Automated backend verification

**392 tests passed; zero failures, errors or skips**, in 771.76 seconds. The strict
`backend/scripts/check_backend.py` runner verified artifacts/corpus, required module
coverage and enabled the outbound socket safeguard. PostgreSQL tests created and
dropped unique disposable schemas; no production/application database URL or
provider key was passed to pytest.

The new required `test_knowledge_postgres` module covers explicit index identities,
legacy configuration errors, version isolation, missing records, checksum/vector
corruption, read-only queries, rollback after a partial write, concurrent duplicate
preparation, CLI ingestion/search/source resolution, worker cleanup, error
redaction and migration preservation of existing chat messages. The migrated
retrieval/chat tests retain hardware gates, source integrity, context limits,
streaming/lifecycle, evidence isolation and stored source reconstruction checks.

Earlier focused runs also passed: 90 retrieval/startup checks and 80 additional
PostgreSQL/chat checks. The full run above is the final authoritative suite result.

## Packaged installation and HTTP integration

An offline wheel build included migration 005. A separate extracted-wheel import
was verified to load from the wheel rather than the editable source checkout. In
a fresh disposable PostgreSQL schema, it passed repeated migrations (all five),
45 frozen artifact checks, initial/repeated ingestion (41/0), specification search
and stable citation resolution. `uv lock --check --offline` passed.

The actual `drivepulse.chat.workspace.prepare` and `check` functions also passed
against a fresh disposable application database. Initial preparation stored 41
passages; repeating the complete preparation inserted zero passages. Readiness
confirmed 266 predictions, 266 stored explanations and 41 passages. The shared
spending ledger remained byte-identical and no paid call was made.

A one-off actual TCP test started the real chat CLI with an explicitly scripted
provider and the PostgreSQL index. It fetched real drive summaries, submitted one
selected-drive message, retrieved three reviewed document sources plus one stored
prediction source, streamed the answer, inspected all four source cards and reopened
the stored chat with identical citations. The task server stopped and its unique
schema was removed. This tested wiring, not natural-language model quality; no
real LLM was used.

## Existing local application upgrade

The private live-workspace configuration originally referenced the old SQLite file.
Only that index setting was replaced with `DRIVEPULSE_KNOWLEDGE_INDEX_ID=reviewed-v3`.
All other parsed configuration values, including credentials, were preserved.

The existing `drivepulse-live-workspace` PostgreSQL volume was started on its
configured loopback port 5434. Migration 005 was applied and the reviewed corpus
was explicitly ingested. Content hashes and row counts for all **18 existing
application tables** matched before/after the RAG upgrade. This included **20 saved
conversations**, 35 user messages, 36 attempts, 3,803 events, 266 predictions, 266
stored explanations and 8,040 telemetry/warm-up observations.

Readiness verified **266 predictions, 266 explanations and 41 passages**; the
MG07 overview returned its three reviewed manual passages. Re-ingestion inserted
zero. The shared cumulative-spending ledger's bytes remained unchanged, including
its pre-test checksum. No paid provider call, credential disclosure, data reset,
threshold change, production feature generation or frontend edit occurred.

## Reproduce

From `backend/`, using a prepared Python 3.11/3.12 environment and pinned model
artifacts:

```powershell
uv sync --locked --all-extras --python 3.11
$env:DRIVEPULSE_TEST_DATABASE_URL = '<disposable loopback PostgreSQL URI>'
$env:DRIVEPULSE_TEST_EMBEDDING_DIR = '<absolute path to knowledge/processed/model>'
python scripts/check_backend.py
```

For an existing application, use the explicit upgrade commands in
[PostgreSQL document storage](knowledge-postgres.md) and the
[live-workspace guide](live-workspace.md). Tests and evaluation do not run on normal
backend startup.

## Boundaries

Linux execution and hosted GitHub Actions have not been run for these unpublished
changes. Existing Windows checks and actual PostgreSQL behavior passed; the CI
workflow continues to discover the full suite and now requires the new module.
Real-provider answer quality, latency and billing were deliberately not re-evaluated
for a storage-equivalent change. Known corpus/SMART-encoding limitations remain.

The separate spending ledger retains SQLite in shared Git metadata; it is not an
application RAG database and was deliberately not migrated or reset. Legacy SQLite
document files, old verification measurements, frozen corpus references, prior
migrations, model artifacts and frontend instruction files remain preserved.

The temporary verification PostgreSQL container and the local PostgreSQL service
started for the upgrade were stopped after verification, restoring the initial
stopped service state. Their data volumes were retained. The HTTP smoke-test
server and its schema were removed. No frontend or live-provider service was started.

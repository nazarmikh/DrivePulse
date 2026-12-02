# Reviewed reference corpus and local retrieval

This module supplies bounded reviewed passages to the existing `search_knowledge`
MCP tool. Since issue #59, passages, metadata and embeddings are stored in the same
PostgreSQL database as structured evidence and chats. NumPy still performs the
bounded exact cosine scan; no pgvector extension is required. The application
agent loop uses this module, but ingestion does not run an LLM, score drives or
calculate SHAP.
The historical demo date remains 15 May 2026; document reviews occurred 14–16 October 2026.

## Reviewed coverage

`sources.json` records seven stable sources: publisher, URL or local reference,
version/revision, original SHA256, reviewed-file SHA256, hardware, topics and reuse
constraints. `documents/` contains 41 short reviewed passages/table rows with stable
chunk IDs, exact SMART identifiers, units, caveats, and one-based PDF page/section
references. These files are **selected transcriptions and reviewed paraphrases**,
not full-text copies of manuals. They preserve uncertainty instead of filling gaps.

| Source ID | Supporting scope | Authority and limitations |
|---|---|---|
| `toshiba-mg07-manual-r02` | MG07ACA14TA capacity/sector row (p.3), ambient operating range (p.2), workload (p.3) | Manufacturer manual Rev.02, Nov 2020; no vendor SMART raw decoding inferred |
| `toshiba-mg08-manual-r03` | MG08ACA16TA capacity/sector row (p.3), ambient operating range (p.2), workload (p.3) | Manufacturer manual Rev.03, Jul 2021; exact TA variant, not TE/512e or SAS |
| `smartmontools-smartctl-7-5` | Raw vs normalized units, Pre-fail/threshold caveats, diagnostic self-test logs | Tool-author manual, release 7.5 pinned commit; generic ATA guidance, not Toshiba firmware encoding |
| `drivepulse-model-card-v1` | Intended use, research limitations, strict consecutive-history slope contract | Internal model documentation; not a manufacturer encoding specification; outcome/performance tables excluded |
| `drivepulse-feature-dictionary-v1` | Fifteen raw SMART features, units/encoding uncertainty, history, delta, OLS, rolling aggregate, transition-count and recency rules | Internal approximate vendor-aware semantics; not physical diagnosis or independently verified raw-unit decoding |
| `drivepulse-demo-evidence-v1` | Fixed-date window/warm-up, missing rows/NULLs/zeros, telemetry/model distinction and saved alert statuses | Internal application contract only; no individual drive records or future outcomes indexed |
| `drivepulse-shap-contract-v1` | Raw log-odds, baseline/all-79 reconstruction, exact stored references | Internal interpretation contract only; no stored per-drive scores, explanations or measurements indexed |

The precise original URLs and reuse constraints are in the manifest. Toshiba PDFs
are publicly downloadable, but an explicit redistribution license was not identified;
full PDFs stay in the ignored local cache. The smartmontools original manual is
GPL-2.0-or-later. Internal references retain research limitations. Consult original
terms before redistributing complete documents. MiniLM weights are Apache-2.0.

### Explicit gaps

- Toshiba-specific SMART raw byte packing/units are not established by these manuals.
  Milliseconds for SMART 3, firmware temperature packing for SMART 194, and other
  approximate units must remain uncertain. SMART 220 units are explicitly unknown.
- Ambient operating specifications do not decode drive SMART temperature readings.
- No mechanical screw-torque procedure, firmware service manual, replacement decision,
  proven financial benefit, drive-specific future outcome or calibrated probability
  is supplied by this corpus. Other models/variants are outside reviewed applicability.
- A no-relevant-evidence result means the configured bounded search did not support
  the question, not that no source exists anywhere. Query wording outside the reviewed
  topic aliases may still return no results below the unchanged similarity cutoff.
  Missing a keyword alone no longer prevents semantic search.

## Reproducible local setup

From `backend/`, use an isolated Python 3.11–3.12 environment. No LLM/API key, Databricks,
cloud resource, GPU, PostgreSQL extension or paid embedding service is required.
PostgreSQL must be running, with `DRIVEPULSE_DATABASE_URL` set privately to the
application database (or a disposable database for tests). Apply migrations first:

```powershell
uv sync --locked --all-extras --python 3.11
# Set DRIVEPULSE_DATABASE_URL privately; never put real credentials in committed files.
.\.venv\Scripts\python.exe -m drivepulse.prediction migrate
$env:DRIVEPULSE_KNOWLEDGE_INDEX_ID = 'reviewed-v3'
.\.venv\Scripts\python.exe -m drivepulse.knowledge setup-model --corpus ..\knowledge
.\.venv\Scripts\python.exe -m drivepulse.knowledge verify-sources --corpus ..\knowledge
.\.venv\Scripts\python.exe -m drivepulse.knowledge ingest --corpus ..\knowledge --index-id reviewed-v3
.\.venv\Scripts\python.exe -m drivepulse.knowledge ingest --corpus ..\knowledge --index-id reviewed-v3
.\.venv\Scripts\python.exe -m drivepulse.knowledge evaluate --corpus ..\knowledge --index-id reviewed-v3
.\.venv\Scripts\python.exe -m drivepulse.knowledge search --corpus ..\knowledge --index-id reviewed-v3 --query "What sector format does MG07ACA14TA use?" --drive-model "TOSHIBA MG07ACA14TA" --top-k 3
.\.venv\Scripts\python.exe -m drivepulse.knowledge resolve --corpus ..\knowledge --index-id reviewed-v3 --chunk-id "toshiba-mg07-manual-r02:model-table"
```

`setup-model` is the only embedding download operation. It fetches two pinned files
(about 91 MB total) from Hugging Face, verifies SHA256 before atomic installation,
and refuses conflicting cached content. Serving/query operations are local-only.
The internal demo/SHAP originals are frozen, byte-verified snapshots in
[references/](references/README.md), recovered without changing their recorded
hashes. Current mutable setup guides are not the originals used for ingestion.
This prevents routine documentation edits or checkout newline conversion from
invalidating provenance. Full source verification still checks all seven originals;
there is no checksum bypass.

`verify-sources` explicitly downloads original public references into
`knowledge/processed/originals/`, verifies their pinned hashes, and re-extracts/checks
manufacturer model-table rows and ambient table anchors with pypdf. It also validates
local source hashes. A changed upstream document requires a new manual review; it
is not silently substituted. Normal ingestion uses the shipped reviewed passages,
so document hosting availability is not a runtime dependency.

Only seven manifest IDs and their exact reviewed files can be ingested; there is no
repository crawl. Export manifests, evaluation-only outcomes, curation labels,
credentials, conversation histories and structured telemetry/prediction/SHAP records
are excluded. Adding coverage requires an explicit allowlist/review change, source
metadata, corrected reviewed-file checksums and versioned expected-passage cases.
`.gitattributes` preserves these checksummed corpus bytes across Windows/Linux Git
checkouts. Never reformat the documents without updating reviewed hashes/version.

## Embedding, chunking and store contract

- Model: `sentence-transformers/all-MiniLM-L6-v2`, revision
  `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`, **384 dimensions**. Artifact URLs/hashes
  and license are recorded in `embedding-model.json` and enforced in code.
- Runtime: ONNX Runtime 1.23.2 on CPU, tokenizers 0.22.1, numpy 1.26.4. Queries and
  documents use the same tokenizer, attention-mask mean pooling, L2 normalization,
  and no prompt prefix. Inputs over 256 tokens are rejected, not silently truncated.
- Chunking version: `reviewed-section-row-v1`. Each short reviewed section/complete
  table row is one chunk; boundaries do not detach identifiers, units or caveats.
  No overlap or free-form automatic table splitting. Maximum 256 chunks, 1,500 text
  characters per passage. Current corpus has 41 chunks.
- Index version: `postgres-f32-cosine-hybrid-v2`. PostgreSQL stores each passage, metadata,
  content checksum, little-endian float32 vector and vector checksum. Corpus and
  embedding settings are recorded in immutable configuration. Preparation is one
  transaction; identical re-ingestion verifies records without re-embedding and
  inserts zero. Conflicting content/settings are rejected; build a new explicit
  `--index-id`/version rather than overwriting historical index content.

`knowledge_indexes` stores the immutable configuration/checksum and expected chunk
count per index ID. `knowledge_chunks` stores the reviewed JSONB record, content
checksum and little-endian float32 vector/checksum, keyed by `(index_id, chunk_id)`.
Migration 005 is additive; existing migrations and evidence tables are unchanged.
Preparation locks one index identity and commits all rows atomically. Read paths
use a read-only consistent transaction and validate configuration, counts, content,
vector dimensions, finiteness, normalization and checksums.

For 41 chunks, Python exact-vector scanning plus identifier/lexical ranking remains
inexpensive. Centralizing storage removes the SQLite file-path/setup dependency;
it does not change retrieval quality. Larger corpora would require revisiting the
bounded scan/concurrency tradeoff, not silently lifting the limit.

A private local stdio worker isolates ONNX native libraries from LightGBM: the
combined Windows environment failed ONNX initialization after LightGBM loaded.
The worker uses the same Python environment, has no network server, receives only
bounded document/query strings, and shuts down with its owner. Requests have a
30-second timeout and CPU threads are bounded. Structured evidence never enters it.

Retrieval applies reviewed-topic, exact SMART-identifier and hardware gates, then a
fixed cosine cutoff of 0.30 and hybrid ranking (0.8 cosine + 0.2 lexical overlap;
exact SMART requests receive an identifier boost). This cutoff and score are
retrieval heuristics, **not factual confidence**. Maximum `top_k=10`, query length
1..512 characters. Unknown/mismatched hardware and unreviewed attributes produce
explicit reasons. Use separate bounded calls per hardware model for comparisons;
results from one model must not be relabelled as applicable to another.

## MCP integration and teammate handoff

```powershell
$env:DRIVEPULSE_KNOWLEDGE_INDEX_ID = 'reviewed-v3'
$env:DRIVEPULSE_EMBEDDING_DIR = (Resolve-Path ..\knowledge\processed\model).Path
python -m drivepulse.mcp
```

This attaches the PostgreSQL document index to either the labelled sample evidence
backend or the PostgreSQL evidence backend. Even sample-plus-retrieval now needs a
prepared PostgreSQL database. Structured evidence still requires its existing explicit
source/date/stream configuration. Without an index ID, existing backends return
`knowledge_retrieval_not_configured`; startup does not ingest or generate embeddings.
An invalid configured index fails explicitly rather than pretending retrieval works.

The existing tool remains `search_knowledge(query, top_k=5)`; optional `drive_model`
adds exact hardware context. Each passage returns `source_id`, stable `chunk_id`,
`title`, `publisher`, `version`, `url` or `local_reference`, `page`, `section`, text,
`hardware`, reuse constraints and a ranking `score` with explicit semantics. Results
include `no_relevant_results`, reason, corpus fingerprint and searched hardware.
`resolve` maps a chunk ID back to its exact indexed supporting passage and metadata.
Retrieval evaluation does not assess answer generation. The agent retains stable
chunk IDs in citations and model-specific context per call.

## Verification

See the [original verification report](verification.md) and the
[current coverage audit and verification](coverage-audit.md#verification-and-local-handoff). Run focused real-embedding tests after
setup (no automatic download/skip when model files are missing):

```powershell
uv sync --locked --all-extras --python 3.11
python -m pytest tests/test_knowledge_retrieval.py tests/test_knowledge_coverage.py tests/test_knowledge_postgres.py tests/test_mcp_server.py tests/test_tools.py -q
```

For every document-storage/retrieval integration test, set `DRIVEPULSE_TEST_DATABASE_URL` to a
local disposable-test database. Full existing model/database tests additionally need
`[prediction,demo,dev]`. An absent database URL produces an explicit integration
skip; that is not a full pass. Tests seed and clean an isolated schema and do not
modify production/application records.

## Coverage audit follow-up

See [coverage-audit.md](coverage-audit.md) for the nine-category coverage matrix,
passage decisions, calculation review, known misses and deferred product decisions.
The new 42-case authored set and its development/held-out results are in
`coverage-evaluation.json` and `coverage-results.json`; neither is indexed.

The previous v1 and v2 corpus fingerprints are deliberately not overwritten.
The #47 provenance repair left all 41 passage texts and embedding inputs unchanged.
The current corpus is selected with PostgreSQL index ID `reviewed-v3`; the storage
engine version is `postgres-f32-cosine-hybrid-v2`. Re-ingestion inserts zero when
configuration and content match. A different corpus/model requires a new explicit
index ID. Old SQLite files and historical evaluation reports are preserved.

From `backend/`, evaluate evidence coverage (not generated answers):

```powershell
python -m drivepulse.knowledge evaluate-coverage --corpus ..\knowledge --index-id reviewed-v3 --split development
python -m drivepulse.knowledge evaluate-coverage --corpus ..\knowledge --index-id reviewed-v3 --split held_out
```

Held-out cases must remain unused during future tuning; because this set is now
reported, a new untouched subset is needed for a subsequent retrieval experiment.
The numeric score-as-probability wording in development case d03 remains a
documented retrieval miss; an empty result is not evidence the caveat is absent.


## Query routing and empty results (24 November 2026)

Recognised topics retain their existing candidate filtering. General hardware
requests such as "Provide details for MG07" search the reviewed capacity, sector
format, ambient-temperature and workload topics. MG07 and MG08 are shorthand only
for the two exact supported models; conflicting, multiple or unsupported models
still produce explicit boundary results.

If wording matches no topic, retrieval runs semantic search over the eligible
reviewed passages instead of returning before embeddings. An explicit model name
is used to filter hardware but is removed from the relevance wording on this
fallback path: sharing a model number alone must not make a price, weight or
screw-torque query match an unrelated specification. General overviews use a
specification query because those questions explicitly request the available
hardware facts.

The 0.30 minimum remains a cosine-similarity cutoff, not a threshold on the final
hybrid ranking score. Result count/size bounds, source allowlist, exact SMART
identifier checks and embedding model were unchanged by the routing follow-up.
The later #59 storage consolidation requires migration 005 and explicit PostgreSQL
ingestion; the corpus and embedding inputs still remain unchanged.

Fallback results are labelled candidate evidence. They can be related without
answering the requested fact: for example, the warranty query can return workload
or model-limitation passages, which do not establish warranty coverage. The agent
must check direct support, may make at most one more specific search within its
existing tool budget, and must distinguish an empty search from absent documents.
It must not substitute prediction-model settings for a hardware overview.

[Routing checks and trade-off review](../docs/retrieval-routing.md) records the
bounded verification. These checks run explicitly, never on normal application
startup. No reviewed source or frozen artifact was rewritten.

## Transition from SQLite (#59)

See [PostgreSQL storage migration](../docs/knowledge-postgres.md) for the complete
upgrade and verification. Stop the backend you intend to upgrade, apply migrations,
remove the legacy `DRIVEPULSE_KNOWLEDGE_INDEX` path setting, set
`DRIVEPULSE_KNOWLEDGE_INDEX_ID=reviewed-v3`, and explicitly ingest the reviewed
corpus into the existing database. Retain `DRIVEPULSE_EMBEDDING_DIR` as a local
filesystem path. Restart and check readiness. Startup rejects legacy paths rather
than silently disabling retrieval, writing an empty index or falling back to SQLite.

Rebuilding 41 document vectors uses the pinned CPU model and costs no API tokens.
No conversations, prediction evidence, stored SHAP or old SQLite files are deleted.
The independent private spending ledger still uses SQLite outside application
storage; this migration does not reset, move or replace the shared allowance.

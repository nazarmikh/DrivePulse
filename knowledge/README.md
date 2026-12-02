# Reviewed reference corpus and local retrieval

`search_knowledge` retrieves from seven reviewed sources and 41 passages stored
in the same PostgreSQL database as structured evidence and chats. The default
retriever is **BM25**: lexical term matching with term-frequency saturation and
document-length normalization. It needs no embedding model, GPU, external search
service, PostgreSQL extension or paid model call.

The [encoder and BM25 comparison](../evaluation/embedding-comparison/expanded-study/report.md)
supports this choice for the small technical corpus. [Integration results and
limits](../docs/bm25-retrieval.md) describe the actual serving profile separately.
This remains RAG: retrieved passages ground the answer; RAG does not require vectors.
Optional legacy MiniLM indexes remain readable with their original configuration.

The historical demo date remains 15 May 2026. No outcomes, drive measurements or
individual prediction/SHAP records are indexed as documentation.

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
terms before redistributing complete documents. Optional legacy MiniLM weights are Apache-2.0.

### Explicit gaps

- The reviewed manuals do not establish Toshiba-specific SMART raw byte packing
  or units. Attribute names and ambient operating specifications do not decode
  firmware measurements; SMART 220 units are explicitly unknown.
- No screw-torque procedure, replacement recommendation, proven financial benefit,
  future drive outcome or calibrated probability is provided. Other hardware
  models and variants are outside reviewed applicability.
- A returned passage is candidate evidence, not proof of the requested fact.
  An empty bounded search is not proof that no documentation exists anywhere.
- BM25 can miss vocabulary-changing paraphrases. The scalar cutoff also trades
  recall against unsupported results. No automatic semantic fallback is enabled.

## Reproducible setup

Use Python 3.11–3.12 from `backend/`, with PostgreSQL running and
`DRIVEPULSE_DATABASE_URL` configured privately. No LLM key is needed:

```powershell
# Full development environment, including optional legacy regression dependencies:
uv sync --locked --all-extras --python 3.11
python -m drivepulse.prediction migrate
$env:DRIVEPULSE_KNOWLEDGE_INDEX_ID = 'reviewed-bm25-v1'
python -m drivepulse.knowledge ingest --corpus ../knowledge --retriever bm25
python -m drivepulse.knowledge ingest --corpus ../knowledge --retriever bm25
python -m drivepulse.knowledge search --query 'Provide details for MG07' --top-k 3
python -m drivepulse.knowledge resolve --chunk-id 'toshiba-mg07-manual-r02:model-table'
```

The second ingest verifies all records and inserts zero. BM25 preparation and
serving do not download or load an encoder. A runtime-only installation can use
`.[api,prediction,demo,retrieval]`; `embeddings` is optional. `--all-extras` installs
it intentionally for development/legacy regression coverage.

`scripts/live-workspace.ps1 prepare` applies migrations, imports stored demo
evidence and SHAP and explicitly prepares the configured index. Set both
`DRIVEPULSE_KNOWLEDGE_INDEX_ID=reviewed-bm25-v1` and
`DRIVEPULSE_KNOWLEDGE_RETRIEVER=bm25` in the private backend file. The keyless
`scripts/local-demo.ps1 start` also prepares this index, while its scripted
provider remains deterministic and does not autonomously choose search tools.
Lower-level MCP/chat serving never prepares an index implicitly.

## Ranking and applicability

- BM25 settings: **k1 = 1.2**, **b = 0.75**. Tokenization is case-folded ASCII
  alphanumeric terms. Each document combines source title, section and passage;
  repeated query terms count once. Corpus statistics use all 41 passages before
  hardware filtering. Equal scores are ordered by stable chunk ID.
- General queries require a positive score at least **7.514875904697736**, frozen
  by the comparison's fresh confirmation. This is a BM25 ranking cutoff, not the
  legacy cosine cutoff, a probability or factual confidence. Scores can exceed 1.
- MG07/MG08 aliases resolve only to the two exact reviewed Toshiba models.
  Conflicting, multiple or unsupported hardware requests return explicit empty
  results. Exact SMART identifiers exclude passages about other attributes.
  These boundaries remain; broad topic-word gating is removed.
- A hardware name normally filters applicability without adding relevance by
  itself. A general hardware overview searches capacity, sector format, ambient
  temperature and workload. Narrow supported specification/SMART-definition
  lookups can retain a positive exact-topic/identifier match below the general
  cutoff, so short queries such as `SMART 197` still work. These compatibility
  rules are recorded in the immutable production profile and tested separately
  from the research ranker.
- Results default to **5**, maximum **10**; queries contain **1–512 characters**.
  Empty results state the boundary or lack of sufficiently ranked evidence.
  The agent checks direct support and may refine a search within existing budgets.

Source references, `score_semantics`, text, page/section, hardware and stable chunk
IDs are returned through the existing tool contract. The backend builds clickable
source cards from those exact records. `resolve` checks the persisted passage,
including its checksum; citation IDs are unchanged by the retrieval engine switch.

## PostgreSQL storage and upgrades

`knowledge_indexes` stores immutable corpus/profile configuration, its checksum
and expected passage count. `knowledge_chunks` stores reviewed JSONB and content
checksums under `(index_id, chunk_id)`. The default index ID is `reviewed-bm25-v1`,
engine `postgres-bm25-reviewed-v1`; embedding and embedding checksum are NULL.
No fabricated vectors or additional database are introduced.

Migration 005 introduced these tables. Additive migration 006 permits a null
embedding/checksum pair while retaining validation for existing vectors. Existing
migrations, stored evidence, chats, the `reviewed-v3` vector index and its bytes
are preserved. Preparation holds an index-specific transaction lock. Identical
ingestion is a no-op; partial/corrupt/conflicting content fails explicitly. Use
a new index identity for changed corpus or ranking configuration.

Serving reads use consistent read-only transactions and verify configuration,
counts and passage checksums. There is no runtime migration, index creation,
network search, inference, SHAP preparation or automatic evaluation. See
[storage upgrade](../docs/knowledge-postgres.md) for transition steps.

## Source integrity and chunking

The allowlist accepts only the seven manifest source IDs and their reviewed
files, never a repository crawl. Chunking remains `reviewed-section-row-v1`:
structure-aware sections/whole table rows, no overlap, at most 1,500 text
characters per passage and 256 passages total. IDs, units and caveats remain
together. No reviewed source text or checksum changed for BM25 integration.

The [frozen internal originals](references/README.md) retain byte-exact hashes.
Mutable setup guides are separate from those source records. `.gitattributes`
protects checksummed bytes. `verify-sources` is an explicit optional download/audit
operation: it fetches pinned public originals, checks their hashes and re-extracts
manufacturer table anchors. Normal ingestion uses the shipped reviewed passages;
document hosting is not a runtime dependency. A changed original needs review,
not a checksum bypass.

## Optional legacy MiniLM

Retained format `postgres-f32-cosine-hybrid-v2` uses pinned
`sentence-transformers/all-MiniLM-L6-v2`, 384 dimensions, normalized mean pooling
and the original 0.30 cosine gate plus hybrid ranking. Its model identity/hashes
are in `embedding-model.json`; artifacts are optional for BM25. A separate stdio
worker isolates ONNX from LightGBM on Windows.

```powershell
# Install the optional embeddings extra first; this command downloads pinned files:
python -m drivepulse.knowledge setup-model --model-dir ../knowledge/processed/model
python -m drivepulse.knowledge ingest --corpus ../knowledge --retriever minilm --index-id reviewed-v3 --model-dir ../knowledge/processed/model
```

To serve that legacy index, select its ID and set `DRIVEPULSE_EMBEDDING_DIR` to the
verified model directory. Startup dispatches by the persisted profile; it never
silently reinterprets existing vectors as BM25. Ingestion into an existing index
with different settings is rejected. No automatic hybrid or semantic fallback is
part of the BM25 profile.

## Verification

Run `evaluate` for the original 25 cases and `evaluate-coverage --split development`
or `--split held_out` for evidence-part coverage. These sets are already inspected;
they are regression checks, not fresh unseen validation. See the
[current integration results](../docs/bm25-retrieval.md). They evaluate retrieved
evidence, not generated answer correctness or hallucination reduction.

For strict offline verification use [backend checks](../docs/backend-ci.md), a
disposable PostgreSQL database and the optional verified legacy encoder files.
BM25-focused tests are `tests/test_bm25_retrieval.py`. Tests run only when invoked.

Earlier [retrieval verification](verification.md), [coverage audit](coverage-audit.md),
[coverage results](coverage-results.json), [routing review](../docs/retrieval-routing.md)
and [PostgreSQL parity record](../docs/knowledge-postgres-verification.md) retain
their original methods/results. They are historical records, not current BM25
measurements. Subsequent tuning requires a new untouched validation subset.

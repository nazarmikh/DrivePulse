# PostgreSQL document retrieval

Application evidence, chats and reviewed documents share PostgreSQL. No pgvector
extension is needed. Retrieval is computed locally over the bounded 41-passage
corpus; PostgreSQL provides persistent records and transactional integrity.

## Tables and profiles

| Table | Purpose |
|---|---|
| `knowledge_indexes` | Explicit immutable index/profile configuration, checksum and expected passage count |
| `knowledge_chunks` | Stable chunk ID, reviewed JSONB text/source metadata, checksum and optional vector/checksum pair |

Migration 005 introduced the tables. Additive migration 006 allows both vector
fields to be NULL for lexical indexes, or both non-null for vector indexes.
Existing vectors, constraints, evidence, chats and migrations 001–005 remain
unchanged. No destructive conversion is performed.

The new default `reviewed-bm25-v1` has engine `postgres-bm25-reviewed-v1` and no
embeddings. Existing `reviewed-v3` indexes retain engine
`postgres-f32-cosine-hybrid-v2` and require the optional MiniLM files when selected.
The serving loader reads the persisted profile before choosing the implementation.

Preparation locks one index identity and imports all 41 passages in one
transaction. Repeat ingestion verifies content and inserts zero. Conflicting
settings, corrupt records or partial content fail; choose a new ID/version rather
than overwriting history. Read-only consistent transactions check configuration,
passage count and checksums; legacy paths also validate vector bytes and shape.

## Fresh setup or existing PostgreSQL upgrade

Stop the backend you intend to upgrade. Keep its private database URL. From
`backend/`, after installing locked dependencies:

```powershell
python -m drivepulse.prediction migrate
$env:DRIVEPULSE_KNOWLEDGE_INDEX_ID = 'reviewed-bm25-v1'
python -m drivepulse.knowledge ingest --corpus ../knowledge --retriever bm25
python -m drivepulse.knowledge ingest --corpus ../knowledge --retriever bm25
python -m drivepulse.knowledge search --query 'Provide details for MG07' --top-k 3
python -m drivepulse.knowledge resolve --chunk-id 'toshiba-mg07-manual-r02:model-table'
```

The second import inserts zero. No encoder setup/download is needed. For the live
workspace, update its private file with this index ID and
`DRIVEPULSE_KNOWLEDGE_RETRIEVER=bm25`; run `scripts/live-workspace.ps1 prepare` and
`check`, then restart the backend. Old model-directory settings are ignored for
BM25 and may be removed. A deliberately omitted index ID disables retrieval.

For pre-#59 setups, remove obsolete `DRIVEPULSE_KNOWLEDGE_INDEX` SQLite path
configuration. Old SQLite files remain untouched; the allowlisted reviewed corpus
is re-ingested into PostgreSQL. No general SQLite-file import is performed.

The keyless local-demo launcher now prepares a BM25 index explicitly. Its scripted
provider remains a deterministic test provider, not a real question-planning LLM.
Other serving commands never implicitly prepare or repair an index.

## Sources, backups and allowance

Seven sources, 41 reviewed passages, corpus fingerprint, stable citation IDs and
source-card fields are unchanged. Saved chat citations remain inspectable through
their exact stored references. No frontend migration is required.

Back up PostgreSQL and retain the reviewed corpus and private settings. Optional
legacy deployments also retain their pinned model artifacts. Rebuilding an index
requires its matching explicit profile/version; it must not silently replace an
older identity.

The independent private US$2 spending ledger still uses SQLite under shared Git
metadata. It is not the RAG database. This change does not reset, move or rewrite
the allowance or make paid calls.

## Verification records

[BM25 integration](bm25-retrieval.md) records the current checks and retrieval
limits. The [issue-59 verification record](knowledge-postgres-verification.md)
preserves the earlier SQLite/PostgreSQL vector-parity results. Those measurements
remain historical; they do not imply BM25 parity with vector ranking.

# PostgreSQL document retrieval (#59)

PostgreSQL now stores the reviewed RAG index alongside application evidence and
conversations. SQLite is no longer used for document ingestion, search or source
resolution. The existing seven sources, 41 reviewed passages and pinned MiniLM
embeddings are unchanged. Python/NumPy still performs bounded exact cosine search
and the existing hybrid ranking; this change does not add pgvector or ANN search.

## Storage and versioning

Migration `005_knowledge_index.sql` adds two tables:

| Table | Contents |
| --- | --- |
| `knowledge_indexes` | Explicit index ID, immutable corpus/embedding/engine configuration, its checksum and expected passage count |
| `knowledge_chunks` | Index ID and stable chunk ID, reviewed text/source metadata as JSONB, content checksum, float32 embedding as BYTEA and embedding checksum |

`reviewed-v3` is the current index identity. The engine identifier is
`postgres-f32-cosine-hybrid-v2`; the chunking and embedding model identities remain
unchanged. Different corpus or embedding settings require a new explicit index ID.
The same chunk IDs can coexist in different versions without sharing rows.

Ingestion validates the allowlisted corpus before writing. A PostgreSQL transaction
and advisory lock serialize preparation of one index identity. The first import
inserts all passages atomically; identical repeats verify the stored records and
vectors and insert zero without re-embedding. Conflicting configuration, partial
records, checksums or invalid vectors are explicit errors, not repair opportunities.
Serving uses read-only consistent transactions and never migrates, downloads,
ingests or chooses another index implicitly.

Migrations 001-004, model artifacts, datasets and existing prediction/SHAP/chat
records are unchanged. The document tables are logically separate from drive
evidence, although both now use the same PostgreSQL instance and database.

## Fresh setup

Start PostgreSQL using [local database setup](prediction-storage.md) or the
[live-workspace guide](live-workspace.md). From `backend/`, with the database URL
set privately in this shell:

```powershell
uv sync --locked --all-extras --python 3.11
# Set DRIVEPULSE_DATABASE_URL privately; do not commit real credentials.
python -m drivepulse.prediction migrate
python -m drivepulse.knowledge setup-model --corpus ../knowledge
$env:DRIVEPULSE_KNOWLEDGE_INDEX_ID = 'reviewed-v3'
$env:DRIVEPULSE_EMBEDDING_DIR = (Resolve-Path ../knowledge/processed/model).Path
python -m drivepulse.knowledge ingest --corpus ../knowledge --index-id reviewed-v3
python -m drivepulse.knowledge evaluate --corpus ../knowledge --index-id reviewed-v3
python -m drivepulse.knowledge search --corpus ../knowledge --index-id reviewed-v3 --query 'Provide details for mg07' --top-k 3
```

The pinned model download is free and needs no LLM key. If verified model files
already exist, setup verifies and reuses them. Normal ingestion/search is local.
The CLI needs a migrated PostgreSQL database, including for sample-backend RAG.
Optional `--model-dir` overrides the embedding-directory environment variable.

## Upgrade an existing SQLite setup

1. Stop the backend process you intend to upgrade. Keep its PostgreSQL database,
   volume, database URL and model directory. Do not remove or reset application data.
2. Replace the old `DRIVEPULSE_KNOWLEDGE_INDEX=<SQLite path>` configuration with
   `DRIVEPULSE_KNOWLEDGE_INDEX_ID=reviewed-v3`. The latter is an identity, not a path.
   Remove the old variable from the shell as well as the private configuration file.
3. Apply migrations and explicitly ingest using the commands above. This rebuilds
   the 41 document vectors using the same pinned local encoder. It does not need
   the old SQLite file or an LLM call. Old SQLite files remain untouched.
4. Run `python -m drivepulse.knowledge resolve --corpus ../knowledge --index-id reviewed-v3 --chunk-id 'toshiba-mg07-manual-r02:model-table'`.
5. Restart the backend with the same database/source/date/stream settings and the
   new index ID. For the complete live workspace, `scripts/live-workspace.ps1
   prepare` applies migrations and prepares evidence/indexes; `check` verifies
   predictions, stored SHAP, corpus fingerprint and real document retrieval.

Chat, MCP and evaluation entry points all use the database URL, explicit index ID
and model directory. Configuring an obsolete SQLite path fails with an upgrade
instruction rather than silently turning documentation off. An omitted index ID
still means retrieval is deliberately unavailable. The keyless scripted launcher
does not enable or prepare retrieval and remains a deterministic test provider.

The browser API, source-card fields and stable source IDs are unchanged. Stored
chat sources retain their excerpts and provenance. No frontend migration is needed.

## Allowance and operational boundaries

The private cumulative-spending guard deliberately retains its SQLite ledger under
shared Git metadata. It is not the RAG database. Moving or resetting application
storage must not reset the US$2 allowance. This issue does not move, rewrite, clear
or replace that ledger, change prices, expose API keys or make paid model calls.

For application deployment, back up PostgreSQL and retain the reviewed corpus,
embedding manifest/artifacts and private configuration. A prepared index can be
recreated from the reviewed corpus; regenerating it must use the same version or
an explicitly new identity. Historical SQLite reports describe prior verification,
not current launch commands. Frozen provenance snapshots remain byte-identical.

## Verification

See [the issue-59 verification record](knowledge-postgres-verification.md) for the
actual environment, exact SQLite/PostgreSQL parity, test results, package checks
and local-configuration readiness. Those checks are explicit offline operations;
normal startup never runs evaluation questions or a paid-provider acceptance suite.

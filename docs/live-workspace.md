# Local live workspace (#50)

The approved workspace can explicitly use either the scripted provider or Anthropic.
The existing `scripts/local-demo.ps1` remains keyless and scripted. It never enables
live mode. This separate path is local only: no authentication or user isolation.

## Setup

Use a Git checkout for live mode. The launcher locates the shared spending
ledger using the checkout’s Git metadata. The extracted submission ZIP supports
the [scripted demo](local-demo.md). To use Anthropic, use a checkout of the matching
revision and keep using that checkout’s existing ledger.

From the repository root, install locked dependencies as in `local-demo.md`.
Copy `backend/.env.live.example` to the ignored `backend/.env`. Paste the key only
in `ANTHROPIC_API_KEY` there. Never put it in a frontend file or a `NEXT_PUBLIC_*`
variable. The supplied live-workspace commands load this file explicitly; the
lower-level chat CLI still reads shell variables rather than automatically loading it.
`DRIVEPULSE_KNOWLEDGE_INDEX_ID=reviewed-bm25-v1` selects an immutable PostgreSQL BM25 index, not a file. `DRIVEPULSE_KNOWLEDGE_RETRIEVER=bm25` selects its preparation profile. Use a private local
PostgreSQL URL. This development worktree uses a separate database on port 5434;
old scripted-demo chats and volumes are left untouched.

BM25 preparation needs no embedding artifacts, model download or paid call. Optional legacy MiniLM indexes require the `embeddings` extra and pinned model files; see [knowledge setup](../knowledge/README.md).

For a separate persistent local PostgreSQL volume, start Docker Desktop, set the
same private password in both database settings, then run from the repository root:

```powershell
docker compose --env-file backend/.env --project-name drivepulse-live-workspace -f compose.postgres.yml up -d --wait
```

This uses the existing Compose file and never removes volumes. Choose another
port if 5434 is occupied and update both settings together. With PostgreSQL ready:

```powershell
.\scripts\live-workspace.ps1 prepare
.\scripts\live-workspace.ps1 check
```

Preparation applies existing migrations, repeat-safely imports the packaged demo,
explicitly prepares all 266 stored SHAP explanations and ingests the reviewed
corpus into the same PostgreSQL database under the configured index ID. It does not change model thresholds, generate new
features, or read evaluation-only outcomes. Re-running preserves chats and rejects
conflicting evidence. `check` is read-only for evidence and exercises real retrieval;
it initializes the private allowance ledger if absent and reports only key presence.

For an existing pre-#59 configuration, replace `DRIVEPULSE_KNOWLEDGE_INDEX` with
`DRIVEPULSE_KNOWLEDGE_INDEX_ID=reviewed-bm25-v1`, set `DRIVEPULSE_KNOWLEDGE_RETRIEVER=bm25`, retain the database URL, then run `prepare` and `check` above. Legacy PostgreSQL vector indexes and SQLite index files are
preserved; the reviewed corpus is re-ingested locally without paid calls. Existing
evidence, SHAP and chats are not reset. See [migration details](knowledge-postgres.md).

## Run after adding the key

Open two terminals in the repository root:

```powershell
# Terminal 1; starts no model request until a question is submitted.
.\scripts\live-workspace.ps1 backend
# Terminal 2
.\scripts\live-workspace.ps1 frontend
```

Open http://127.0.0.1:3002/workspace (or the configured port). The workspace must
say **Live AI · paid API usage · shared project allowance**. Frontend and backend must explicitly agree on
`anthropic`; a mismatch fails before generation. HTTP requests and SSE reconnects
send the same expected-provider header. A UI configured for scripted mode will
not silently spend money if its backend changes. Stop each foreground service
with Ctrl+C in its terminal. Neither command stops Docker or deletes databases.
Frontend environment overrides can conflict with this setup: do not add frontend
`.env*` files; reconcile existing ones before using these commands.

## Project allowance: US$2 total for future calls

All paid entry points in this implementation use **one cumulative counter**:
website chat, manually launched chat API, direct evaluation and chat-service
evaluation. Scripted/fake tests cost zero. The counter never resets per chat,
run, restart, branch, worktree or calendar month.

The counter lives under the repository's shared Git metadata at
`<git-common-dir>/drivepulse-budget/ledger.sqlite3`. Git worktrees share that
location. It is outside tracked project files and survives changing branches. A
separate clone on another computer has a different Git metadata directory and starts
its own independent US$2 counter. It does not inherit this checkout's spent balance.
Using the same API key does not synchronize those local counters: both computers can
charge the same provider account. A combined cross-computer allowance requires one
authoritative shared backend/ledger or separately verified provider billing controls.
Do not describe this local guard as a global cap across the team.
The previous private zero-call allowance was preserved during migration; no
spending was discarded. Old per-worktree `DRIVEPULSE_SPEND_LEDGER` and
`DRIVEPULSE_SPEND_LIMIT_USD` settings cannot fork, disable or increase it.
Do not delete this metadata, replace the repository or use legacy unguarded code
as a way to reset the allowance.

Each call reserves a conservative amount **before** contacting Anthropic using
UTF-8 payload bytes plus 16,384 framing units and maximum output, at the higher
Haiku 5.5 rates ($0.50 input / $2.50 output per million tokens). It settles from
provider-reported usage at the applicable $0.10/$0.50 or $0.50/$2.50 tier.
Both SDK clients disable automatic retries; explicit retries use the same counter.
Prices were checked on 23 November 2026. Images, hosted tools, caching, direct SDK
streaming in the evaluation client and unpriced models are rejected before a call.

Only one paid call may be in flight. A closed cancelled/failed stream keeps its
entire reservation against the remaining allowance; unknown usage is never
reported as free. Later explicit calls may use only the unreserved balance.
A crash or inconsistent/missing final usage leaves an unfinished reservation and
blocks further calls until reviewed. Exhaustion preserves the question and partial
answer with a spending-limit error.

```powershell
.\scripts\live-workspace.ps1 budget
```

### Billing boundary

This is a hard stop on the application's **conservative accounting**, not a
provider-side guarantee that an invoice can never exceed US$2. It cannot control
other computers/clones, old unguarded branches or external programs using the key.
For billing protection, the account owner should use a dedicated DrivePulse
Anthropic workspace/key and configure a US$2 workspace spend limit in the
[Claude Console](https://platform.claude.com/settings/spend-limits).
[Anthropic's workspace limits](https://platform.claude.com/docs/en/manage-claude/workspaces)
are monthly; they do not by themselves establish a lifetime US$2 cap. The local
counter remains cumulative across month boundaries. A normal inference key does
not grant organization billing-administration access. No provider-side limit was
configured or verified by this implementation. Other clients' usage and taxes
cannot be inferred from this local counter.

## Verification boundary

Offline tests use fake providers in both expected browser modes, local HTTP/SSE
and disposable PostgreSQL. A browser saying live mode under a test harness is a
**transport-contract test**, not proof of model quality or a paid API run. The
test server rejects real SDK construction and non-loopback network access.
The [live acceptance record](live-acceptance.md) covers bounded live HTTP answer
reviews and the manual Stop, retry and reload check. Restart recovery during a
live request and provider billing reconciliation were outside that check.

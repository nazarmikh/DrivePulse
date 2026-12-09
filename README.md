# DrivePulse

DrivePulse is an academic HDD investigation assistant. It brings stored model
outputs, SMART telemetry, feature contributions and reviewed documentation into
a chat workspace for investigating one drive or comparing selected drives.

**Current state:** a working local frontend, PostgreSQL-backed chat API, stored
historical evidence, MCP tools, local reference retrieval and offline/real-provider
evaluation tooling. The default local demo uses explicitly labelled **scripted test responses**.
An opt-in [live workspace](docs/live-workspace.md) connects the browser to Anthropic;
bounded real-provider HTTP reviews and the manual Stop, retry and reload check
are recorded in the [live acceptance guide](docs/live-acceptance.md).

## Try the local demo

Start with [local demo setup](docs/local-demo.md). It documents Windows prerequisites,
locked dependency installation and the private configuration file. After that first-run
setup, run from the repository root:

```powershell
.\scripts\local-demo.ps1 start
.\scripts\local-demo.ps1 status
.\scripts\local-demo.ps1 stop
```

The submitted source ZIP can run this scripted demo after extraction. For live
Anthropic mode, use a Git checkout so the launcher can find the shared spending
ledger.

Open the workspace URL printed by the launcher. It starts the scripted stack and
uses the packaged dataset; no Databricks access, temporary ZIP or LLM key is needed.
Persistent database volumes and saved chats are preserved. Stop affects only
launcher-owned resources. Manual commands are in the [frontend integration guide](docs/frontend-chat-integration.md).

## What is implemented

- Next.js homepage, documentation and responsive chat workspace with optional multi-drive selection.
- PostgreSQL conversations, messages, generation attempts and replayable HTTP/SSE events.
- Streaming, explicit Stop, retry, chat reopening/deletion and bounded full history.
- [Automatic chat titles](docs/chat-titles.md) for new chats after the first completed live answer.
- Packaged fixed-date telemetry, exact feature snapshots, stored predictions and separately prepared native SHAP explanations.
- Bounded MCP access to stored evidence and reviewed reference passages, with exact context and source references.
- Fleet discovery across the demo: per-family score rankings, combined flag/history/SMART-change filters, counts and verified follow-up references; see [fleet investigation](docs/fleet-discovery.md).
- Local BM25 document retrieval; PostgreSQL holds reviewed passages, structured evidence and chats. No embedding download is needed for normal retrieval.
- Offline integration tests and GitHub backend checks with disposable PostgreSQL; a separate real-provider evaluation runner.

The scripted browser flow exercises persistence, streaming, selection and stored
prediction sources. It does **not** demonstrate live reasoning, comprehensive
investigation or document-grounded answers. Intentional live backend runs use an
Anthropic key and cost money; see [evaluation](evaluation/README.md).

## Historical evidence and limits

The packaged historical demo dataset is derived from [Backblaze Drive Stats](https://www.backblaze.com/cloud-storage/resources/hard-drive-test-data).

Historical today is **15 May 2026**. The curated sample contains **266 Toshiba
MG07ACA14TA/MG08ACA16TA drives**, 7,779 visible observations from 16 April through
15 May, and 261 separate warm-up observations. Gaps and NULLs are preserved. The
sample is not a representative fleet or a basis for estimating production accuracy.

- The seven-day LightGBM model uses 79 precomputed features. The application has no production raw-telemetry feature pipeline or daily monitoring loop.
- Scores are **uncalibrated model outputs**, not failure probabilities. Threshold flags, saved alert emissions and recorded failures are distinct.
- SHAP describes model contributions in raw log-odds, not physical failure causes or maintenance decisions. Chat reads do not recompute predictions or SHAP.
- Reference coverage is bounded; vendor-specific SMART encodings may be unknown. Missing evidence must stay explicit.
- Evaluation-only future outcomes and curation details are kept outside assistant tools, prompts and retrieval.

This is a loopback local demo without authentication or per-user access boundaries.
People with access to the service can access saved chats. Public deployment,
authentication and public usage controls are not implemented. There is no ticket,
inventory, warranty or automated maintenance workflow.

## Repository map

| Path | Purpose |
| --- | --- |
| `frontend/app`, `frontend/components` | Pages and shared interface |
| `frontend/lib/chat` | HTTP chat adapter and explicit test fixtures |
| `backend/src/drivepulse/chat/api` | Persistent chat service and streaming lifecycle |
| `backend/src/drivepulse/mcp` | Investigation tools and bounded evidence access |
| `backend/src/drivepulse/prediction`, `storage` | Frozen artifacts, packaged evidence, imports, explanations and migrations |
| `backend/src/drivepulse/knowledge`, `knowledge/` | PostgreSQL document indexes, reviewed corpus, BM25 retrieval and coverage evaluation |
| `backend/src/drivepulse/evaluation`, `evaluation/` | Assistant evaluation and numeric-check mutation harness |
| `scripts/` | Windows local-demo lifecycle helpers |
| `docs/` | Current setup/contracts and dated verification records |

Document storage was consolidated in [issue #59](docs/knowledge-postgres.md). The separate private spending ledger remains outside application storage so database resets cannot reset the allowance.

Current interface captures are in [shared screenshots](docs/screenshots/README.md).

See the [documentation index](docs/README.md) for setup, evidence contracts, tests
and historical reports. Python **3.11–3.12** is supported; CI uses 3.11.16. The
Windows launcher supports Node 22/24 and the exact pnpm version in
`frontend/package.json`. Backend dependencies are locked in `backend/uv.lock`.

## Evaluation status

Chat-service evaluation, tool-result consistency, prompt tuning, numerical-check
tightening and harder questions landed through #37, #40 and #42. Opt-in live
workspace integration landed in #50. The [live acceptance record](docs/live-acceptance.md)
describes what was exercised before #51 closed and the remaining limits. A passing
numeric or citation check does not establish answer correctness.

The approved homepage refresh, automatic drive search and interaction refinements
landed in PR #46. The original palette is retained.

User-provided ATA/SATA HDD reports can be investigated in **Your HDD reports** mode on the shared `/workspace` page. See [uploaded reports](docs/uploaded-reports.md) for smartctl JSON, report histories and automatic official documentation lookup. Uploaded evidence receives no research prediction or SHAP.

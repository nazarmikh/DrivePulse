# DrivePulse backend

The Python backend provides a persistent local chat HTTP API, MCP investigation
tools, packaged historical evidence, local document retrieval and evaluation.
`main.py` is a legacy placeholder; the active HTTP entry point is
`python -m drivepulse.chat.api`.

## Install and choose a mode

Use Python **3.11–3.12**; CI uses 3.11.16. From `backend/`, with uv installed:

```powershell
uv sync --locked --all-extras --python 3.11
```

This installs the `api`, `prediction`, `demo`, `retrieval`, `embeddings` and `dev` extras from
`uv.lock`. Activate `.venv` when using bare `python` below, or use
`.venv/Scripts/python.exe` explicitly on Windows (`.venv/bin/python` elsewhere).

| Operation | Credentials and configuration |
| --- | --- |
| Local scripted website | No LLM key. Follow [local demo startup](../docs/local-demo.md); the launcher forces scripted mode. |
| Live local website | Explicit opt-in through [live workspace setup](../docs/live-workspace.md); loads private `backend/.env`, verifies evidence and enforces the test allowance. |
| Manual chat HTTP API | Reads shell variables, including database/source/date/stream and `DRIVEPULSE_CHAT_PROVIDER`. Defaults to `anthropic` if mode is omitted; set `scripted` explicitly for the browser demo. |
| Offline imports, SHAP preparation, PostgreSQL MCP | Read shell variables directly; no LLM key or automatic `.env` loading. |
| Direct agent evaluation | Uses `Settings`, which loads `.env` from the working directory; live runs require a key and cost money. |

The keyless browser setup expects scripted mode. Opt-in [live workspace setup](../docs/live-workspace.md) explicitly matches Anthropic mode with private configuration and a persistent test allowance. This is an explicit boundary, not an automatic fallback.

For manual HTTP setup, see [chat API](../docs/chat-api.md) and
[frontend integration](../docs/frontend-chat-integration.md). Keep private
credentials out of Git and browser configuration. `backend/.env.example` describes
variables but is not automatically loaded by every entry point.

## Stored evidence and retrieval

[Fleet discovery](../docs/fleet-discovery.md) adds the eighth research MCP tool, `find_drives`: deterministic filters, per-family score/change rankings and bounded pages, with verified chat follow-ups. It reads stored evidence only and needs no new migration or model run.


- [Snapshot storage](../docs/prediction-storage.md): frozen LightGBM artifacts, contracts, PostgreSQL migrations and generic snapshot imports.
- [Demo dataset](../docs/demo-dataset.md): packaged 266-drive evidence for 15 May 2026, exact references and visible/warm-up separation.
- [Stored explanations](../docs/stored-explanations.md): explicit native SHAP preparation for all 266 predictions and subsequent stored reads.
- [Knowledge retrieval](../knowledge/README.md): seven reviewed sources, 41 passages, model-free BM25 and PostgreSQL index preparation. The optional `embeddings` extra retains legacy MiniLM regression support.

Imports and preparation are explicit repeat-safe operations. Reads do not load a
scorer, infer new predictions or calculate SHAP. The fixed-date demo uses
precomputed 79-feature snapshots; production raw-feature generation and daily
ingestion are outside the agreed version-one scope. Model issue #7 is closed.
Scores are uncalibrated, contributions are raw log-odds, and research flags do not
establish failure or justify maintenance. Future outcomes are excluded from application evidence.

`python -m drivepulse.mcp` serves sample data by default. Set
`DRIVEPULSE_BACKEND=postgres` and the exact stored context for actual historical
evidence; see the dataset guide. The server uses stdio independently of the chat API.

## Evaluation and checks

From the repository root, in a separate shell used only for offline dry runs:

```powershell
# Settings currently requires a nonempty key even for --dry-run; no client is called.
$env:ANTHROPIC_API_KEY = 'offline-dry-run-placeholder'
backend/.venv/Scripts/python.exe -m drivepulse.evaluation --dry-run
backend/.venv/Scripts/python.exe -m drivepulse.evaluation --backend postgres --dry-run
```

Dry runs list cases and estimates without model calls. Intentional live runs need
configured evidence/index and an Anthropic key. Current defaults are
`claude-haiku-5-5` and `low` effort, as implemented in #42. Both direct and
chat-service evaluation are supported; see [evaluation](../evaluation/README.md),
[effort comparison](../docs/effort-comparison.md) and [chat-path evaluation](../docs/chat-path-evaluation.md).
Later bounded real HTTP reviews are in [answer presentation review](../docs/answer-presentation-review.md);
the [live acceptance record](../docs/live-acceptance.md) summarizes the manual lifecycle checks and their limits.

For complete offline checks use [backend CI reproduction](../docs/backend-ci.md),
with disposable PostgreSQL and verified embedding files. The strict runner rejects
skips, errors and missing required coverage. A plain `python -m pytest` can skip
database cases without their prerequisites, so it is not equivalent to that check.
No provider key or paid API is used in offline verification.

## Source map

| Module | Responsibility |
| --- | --- |
| `chat/`, `chat/api/` | Agent loop, providers and persistent HTTP service |
| `config.py` | Settings for direct live-provider use |
| `mcp/` | Tool contracts, server and sample/stored backends |
| `knowledge/` | Corpus validation, BM25/legacy retrieval, PostgreSQL document indexes |
| `prediction/` | Snapshot validation/scoring, packaged demo and explicit explanation preparation |
| `storage/` | PostgreSQL repositories and additive migrations |
| `evaluation/` | Direct runner, citations/numbers and mutation tests |

See the [documentation index](../docs/README.md) for current contracts and historical verification.

## Uploaded HDD evidence

The same HTTP entry point mounts /uploads with isolated conversations and report tools. Additive migration 007 preserves existing evidence. See [upload contracts and setup](../docs/uploaded-reports.md). No new API key or prediction model is required.

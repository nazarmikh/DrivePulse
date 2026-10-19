# Backend

Python source lives in `src/drivepulse/`:

- `main.py`: application entry point.
- `config.py`: environment configuration.
- `api/`: HTTP endpoints.
- `chat/`: LLM interaction and orchestration.
- `rag/`: document ingestion and retrieval.
- `mcp/`: MCP server and tool definitions.
- `storage/`: PostgreSQL prediction evidence, migrations and stored retrieval.
- `prediction/`: offline snapshot scoring and frozen handoff artifacts.

Place backend tests in `tests/`. The original `main.py` remains a placeholder; the local persistent chat HTTP service
runs via `python -m drivepulse.chat.api`. MCP and offline prediction commands run independently.
`pyproject.toml` defines the package metadata and source layout.

## Configuration

Copy `.env.example` to `.env` and set `ANTHROPIC_API_KEY`. The assistant uses
Claude Haiku 5.5 (`claude-haiku-5-5`) by default; change `LLM_MODEL` to use another
model. `config.py` loads and validates the settings and fails at startup with a clear
message if the key is missing. `chat/llm.py` builds the Anthropic client from them.
Keep local secrets out of version control.

## MCP tools

`src/drivepulse/mcp/` holds the investigation tools. Tool logic is in `tools.py`,
MCP wiring in `server.py`, and data access behind the `ToolBackend` protocol in
`backends.py`. `SampleBackend` serves clearly marked sample data. The optional
`PostgresBackend` reads
stored historical predictions and telemetry. See [snapshot scoring and storage
setup](../docs/prediction-storage.md) for dependencies, local PostgreSQL, migrations,
verification, import/retrieval commands and explicit historical MCP context.
Offline prediction commands do not require an Anthropic key or Databricks credentials.

The fixed-date **15 May 2026** demo is imported through that same storage layer.
See [demo dataset setup and evidence boundaries](../docs/demo-dataset.md) for the
`demo` dependency extra, additive migration 002, verified versioned-directory import, saved statuses,
warm-up separation and exact drive/date/snapshot MCP context.

For explicit native LightGBM SHAP preparation and stored MCP explanation retrieval,
see [stored explanations](../docs/stored-explanations.md). Migration 003 persists all
79 signed contributions plus the baseline against exact prediction/snapshot references;
chat reads do not calculate explanations.

## Evaluation runner

`chat/agent.py` is the agent loop that lets the model call the MCP tools, and
`evaluation/` runs the question set (`evaluation/questions.json`) through it and scores
tool selection. Run it from the repository root with the backend virtual environment:

```bash
backend/.venv/Scripts/python -m drivepulse.evaluation --dry-run               # list questions, estimate cost, no API calls
backend/.venv/Scripts/python -m drivepulse.evaluation --ids single-01 multi-01
backend/.venv/Scripts/python -m drivepulse.evaluation --effort low
```

Real runs call the Anthropic API with the key from `.env` and cost money. Transcripts, a
summary and a `review.md` checklist for the abstention and grounding checks are written to
`evaluation/results/<timestamp>/` (git-ignored).

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"   # Windows; use .venv/bin/python elsewhere
.venv/Scripts/python -m pytest                     # run the tests
.venv/Scripts/python -m drivepulse.mcp             # run the MCP server over stdio
```

This branch is Related to #7, not a closure of the full issue. It supports exported
snapshot scoring, fixed-date demo storage and stored SHAP (subsequently explicitly
approved). Production raw-telemetry feature generation remains deferred.


Reviewed reference retrieval is available as an optional CPU-only integration.
See [knowledge setup and contracts](../knowledge/README.md) and
[verification and upstream regression limitation](../knowledge/verification.md).


For persistent local conversations, detached HTTP streaming, exact selected context,
Stop/retry/recovery and bounded full history, see [the chat HTTP contract](../docs/chat-api.md).

The chat defaults support a bounded two-drive investigation using stored predictions,
top-N SHAP, both 10+6 SMART batches over the visible 30 days, and applicable reviewed
documents. Defaults: 12,288 UTF-8 bytes/result, 65,536 evidence bytes, 12 tool calls,
128,000 conservative context-estimate units; 8,000 cumulative reported output tokens,
32,768 visible output bytes and 180 seconds remain unchanged. Full history is retained
and rejected explicitly if oversized. These are measured workflow bounds, not a new
two-drive selection cap or an exact tokenizer count. See the contract for reserves,
provider-capacity verification, offline reproduction and unverified live behavior.


Backend CI uses locked Python dependencies and mandatory isolated PostgreSQL tests.
See [local reproduction, caches and workflow limits](../docs/backend-ci.md).

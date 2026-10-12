# Backend

Python source lives in `src/drivepulse/`:

- `main.py`: application entry point.
- `config.py`: environment configuration.
- `api/`: HTTP endpoints.
- `chat/`: LLM interaction and orchestration.
- `rag/`: document ingestion and retrieval.
- `mcp/`: MCP server and tool definitions.
- `storage/`: conversation persistence.

Place backend tests in `tests/`. The entry point and configuration module are
placeholders; select a framework and add dependencies before running the application.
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
`backends.py`. `SampleBackend` serves clearly marked sample data until the real
retrieval and prediction integrations exist.

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"   # Windows; use .venv/bin/python elsewhere
.venv/Scripts/python -m pytest                     # run the tests
.venv/Scripts/python -m drivepulse.mcp             # run the MCP server over stdio
```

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

Copy `.env.example` to `.env` when configuration is needed. Keep local secrets out
of version control.

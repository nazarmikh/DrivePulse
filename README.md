# DrivePulse

DrivePulse is a planned HDD investigation assistant: a chat application that helps users explore drive health using model predictions, explanations, telemetry history, and technical documentation.

The project builds on the Backblaze predictive-maintenance work. Its intended role is to bring evidence from that work into a conversational investigation flow, with a Python backend, document retrieval, and tools exposed through the Model Context Protocol (MCP).

**Status: initial repository scaffold.** The application and its integrations are not implemented yet. The capabilities below describe the intended direction; the current contents are listed separately.

## Intended investigation flow

A user asks about a drive or a model result. The assistant retrieves the relevant evidence and explains what it supports, where it came from, and what remains uncertain.

Planned evidence includes:

- **Predictions:** drive failure-risk estimates and the context needed to interpret them.
- **Explanations:** SHAP feature contributions associated with a prediction.
- **Telemetry:** SMART measurements and their history for the selected drive.
- **Model information:** evaluation results and limitations relevant to an investigation.
- **Technical documents:** retrieved reference material with source attribution.

For example, a future investigation could start with: "Why was this drive flagged, how have its SMART measurements changed, and what documentation helps explain those changes?"

Answers should distinguish model estimates, observed measurements, and information retrieved from documents. A feature contribution should not be presented as proof of a physical failure cause, and missing evidence should be stated explicitly.

## Current state

The repository currently provides:

- A frontend directory structure for pages, components, chat, authentication, and shared utilities. These directories contain placeholders.
- Python backend package metadata and placeholder entry-point and configuration files.
- Backend directories reserved for HTTP endpoints, chat orchestration, document retrieval, MCP tools, and conversation storage.
- A knowledge directory with an empty source list and space for reference documents.
- An evaluation directory with an empty question list and space for generated results.
- Environment-file examples and ignore rules for local secrets, dependencies, and generated artifacts.

There is no runnable chat interface, HTTP API, MCP server, document index, prediction integration, persistence layer, authentication implementation, or evaluation runner in this repository yet. No backend tests have been added. The `docs/` directory is currently empty.

The related predictive-maintenance work is separate from this scaffold. Its models, datasets, and results have not been verified or integrated here.

## Planned architecture

The browser interface will send questions to the Python backend. The backend will coordinate the LLM, retrieve supporting documents, and use MCP tools to obtain structured investigation evidence. It will return an answer with the evidence and sources needed to assess it.

| Area | Intended responsibility |
| --- | --- |
| Frontend | Present the conversation, supporting evidence, and source references. |
| Backend API | Receive requests and coordinate the investigation flow. |
| Chat orchestration | Manage LLM interaction and tool use. |
| Document retrieval | Ingest reference material and retrieve relevant passages. |
| MCP tools | Provide access to predictions, explanations, telemetry, and model information. |
| Storage | Persist conversations and investigation records. |
| Evaluation | Check whether answers use the right evidence, cite sources, and handle uncertainty. |

The frontend and backend frameworks, LLM provider, retrieval technology, storage solution, MCP transport, and deployment approach remain undecided.

## Repository layout

```text
DrivePulse/
|-- frontend/                  Interface scaffold and package metadata
|   |-- src/app/               Pages and layouts
|   |-- src/components/        Reusable interface components
|   |-- src/features/chat/     Chat interface
|   |-- src/features/auth/     Authentication interface
|   `-- src/lib/               API client and shared utilities
|-- backend/
|   |-- src/drivepulse/
|   |   |-- api/               HTTP endpoints
|   |   |-- chat/              LLM orchestration
|   |   |-- rag/               Document ingestion and retrieval
|   |   |-- mcp/               MCP server and tool definitions
|   |   `-- storage/           Conversation persistence
|   `-- tests/                 Reserved for backend tests
|-- knowledge/
|   |-- sources.json           Reference-source list; currently empty
|   |-- documents/             Reference documents
|   `-- processed/             Generated text and indexes; ignored by Git
|-- evaluation/
|   |-- questions.json         Evaluation cases; currently empty
|   `-- results/               Generated evaluation outputs; ignored by Git
`-- docs/                      Reserved for architecture and decisions
```

Component notes: [frontend](frontend/README.md), [backend](backend/README.md), [knowledge](knowledge/README.md), and [evaluation](evaluation/README.md).

## Development status

There are no application installation or launch instructions yet. `frontend/package.json` contains metadata only, and `backend/pyproject.toml` declares no application dependencies. The Python entry point and configuration module contain only placeholder docstrings.

Environment examples are available at `backend/.env.example` and `frontend/.env.example`. They do not define required variables yet. Add configuration requirements when services are selected, keep private credentials in local environment files, and keep private API keys out of browser-exposed configuration.


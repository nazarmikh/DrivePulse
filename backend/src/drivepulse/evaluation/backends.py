"""Backend selection for evaluation runs, configured from the environment like the MCP server."""

import os
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from drivepulse.mcp.backends import SampleBackend, ToolBackend

POSTGRES_VARIABLES = (
    "DRIVEPULSE_DATABASE_URL",
    "DRIVEPULSE_SOURCE_ID",
    "DRIVEPULSE_DEMO_DATE",
    "DRIVEPULSE_ALERT_STREAM_ID",
)


class BackendConfigError(ValueError):
    """Raised when the environment does not describe a usable backend."""


@dataclass
class OpenBackend:
    backend: ToolBackend
    mode: str  # "sample" or "postgres"
    retrieval: bool  # whether the reviewed document index is attached


@contextmanager
def open_backend(mode: str, environ=None):
    """Build the evidence backend (and the document index when configured) for a run."""
    environ = os.environ if environ is None else environ
    if mode == "sample":
        backend = SampleBackend()
    elif mode == "postgres":
        missing = [name for name in POSTGRES_VARIABLES if not environ.get(name)]
        if missing:
            raise BackendConfigError(
                "The postgres backend needs these environment variables: " + ", ".join(missing)
            )
        from drivepulse.mcp.postgres import PostgresBackend

        backend = PostgresBackend(
            environ["DRIVEPULSE_DATABASE_URL"],
            source_id=environ["DRIVEPULSE_SOURCE_ID"],
            demo_date=environ["DRIVEPULSE_DEMO_DATE"],
            stream_id=environ["DRIVEPULSE_ALERT_STREAM_ID"],
        )
    else:
        raise BackendConfigError(f"Unknown backend {mode!r}; use sample or postgres")

    embedder = None
    index_path = environ.get("DRIVEPULSE_KNOWLEDGE_INDEX")
    if index_path:
        from drivepulse.knowledge.backend import RetrievalBackend
        from drivepulse.knowledge.embedding import Embedder
        from drivepulse.knowledge.index import KnowledgeIndex

        model_dir = environ.get("DRIVEPULSE_EMBEDDING_DIR") or str(Path(index_path).parent / "model")
        embedder = Embedder(model_dir)
        backend = RetrievalBackend(backend, KnowledgeIndex(index_path, embedder))
    try:
        yield OpenBackend(backend, mode, retrieval=embedder is not None)
    finally:
        if embedder is not None:
            embedder.close()

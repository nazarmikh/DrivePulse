"""Backend selection for evaluation runs, configured from the environment like the MCP server."""

import os
from contextlib import contextmanager
from dataclasses import dataclass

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

    from drivepulse.knowledge.configuration import configured_index, load_index
    from drivepulse.knowledge.backend import RetrievalBackend
    index = None
    try:
        settings = configured_index(environ)
        index = load_index(*settings) if settings else None
        if index is not None:
            backend = RetrievalBackend(backend, index)
    except ValueError as error:
        raise BackendConfigError(str(error)) from None
    try:
        yield OpenBackend(backend, mode, retrieval=index is not None)
    finally:
        if index is not None:
            from drivepulse.knowledge.configuration import close_index
            close_index(index)

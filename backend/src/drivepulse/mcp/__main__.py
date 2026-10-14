"""Run read-only investigation tools using sample or explicitly scoped stored data."""

import os
import sys

from drivepulse.mcp.backends import SampleBackend
from drivepulse.mcp.server import build_server

if __name__ == "__main__":
    mode = os.environ.get("DRIVEPULSE_BACKEND", "sample")
    if mode == "sample":
        backend = SampleBackend()
        print("drivepulse MCP: serving SAMPLE data, not real telemetry", file=sys.stderr)
    elif mode == "postgres":
        from drivepulse.mcp.postgres import PostgresBackend
        required = ["DRIVEPULSE_DATABASE_URL", "DRIVEPULSE_SOURCE_ID", "DRIVEPULSE_DEMO_DATE", "DRIVEPULSE_ALERT_STREAM_ID"]
        missing = [name for name in required if not os.environ.get(name)]
        if missing:
            raise SystemExit("Missing PostgreSQL context configuration: " + ", ".join(missing))
        backend = PostgresBackend(os.environ[required[0]], source_id=os.environ[required[1]],
                                  demo_date=os.environ[required[2]], stream_id=os.environ[required[3]])
        print("drivepulse MCP: reading stored historical evidence", file=sys.stderr)
    else:
        raise SystemExit("DRIVEPULSE_BACKEND must be sample or postgres")
    knowledge_path = os.environ.get("DRIVEPULSE_KNOWLEDGE_INDEX")
    if knowledge_path:
        from pathlib import Path
        from drivepulse.knowledge.backend import RetrievalBackend
        from drivepulse.knowledge.embedding import Embedder
        from drivepulse.knowledge.index import KnowledgeIndex
        model_dir = os.environ.get("DRIVEPULSE_EMBEDDING_DIR", str(Path(knowledge_path).parent / "model"))
        backend = RetrievalBackend(backend, KnowledgeIndex(knowledge_path, Embedder(model_dir)))
        print("drivepulse MCP: reviewed local document index enabled", file=sys.stderr)
    build_server(backend).run()

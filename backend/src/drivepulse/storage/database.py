"""Versioned SQL migrations with checksum validation, in one PostgreSQL transaction."""
import hashlib
from pathlib import Path

import psycopg
from psycopg.rows import dict_row


def connect(url):
    return psycopg.connect(url, row_factory=dict_row)


def migrate(url):
    with connect(url) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(7017001)")
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name text PRIMARY KEY, sha256 text NOT NULL)")
        for path in sorted((Path(__file__).parent / "migrations").glob("*.sql")):
            body = path.read_bytes()
            checksum = hashlib.sha256(body).hexdigest()
            existing = conn.execute("SELECT sha256 FROM schema_migrations WHERE name = %s", (path.name,)).fetchone()
            if existing:
                if existing["sha256"] != checksum:
                    raise ValueError(f"Applied migration changed: {path.name}")
                continue
            conn.execute(body.decode("utf-8"))
            conn.execute("INSERT INTO schema_migrations VALUES (%s, %s)", (path.name, checksum))

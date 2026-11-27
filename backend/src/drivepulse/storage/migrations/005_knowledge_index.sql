-- Reviewed document indexes share PostgreSQL with application evidence.
-- Existing evidence and chat tables are unchanged. No vector extension is needed.
CREATE TABLE knowledge_indexes (
    index_id text PRIMARY KEY CHECK (index_id ~ '^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$'),
    record jsonb NOT NULL CHECK (jsonb_typeof(record) = 'object'),
    sha256 text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    chunk_count integer NOT NULL CHECK (chunk_count BETWEEN 1 AND 256)
);

CREATE TABLE knowledge_chunks (
    index_id text NOT NULL REFERENCES knowledge_indexes(index_id),
    chunk_id text NOT NULL,
    record jsonb NOT NULL CHECK (jsonb_typeof(record) = 'object' AND record->>'chunk_id' = chunk_id),
    sha256 text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    embedding bytea NOT NULL CHECK (octet_length(embedding) BETWEEN 4 AND 4096 AND octet_length(embedding) % 4 = 0),
    embedding_sha256 text NOT NULL CHECK (embedding_sha256 ~ '^[0-9a-f]{64}$'),
    PRIMARY KEY (index_id, chunk_id)
);

-- Lexical indexes share reviewed passage storage without fabricated vectors.
-- Existing embeddings, evidence, chat records and migrations are preserved.
ALTER TABLE knowledge_chunks ALTER COLUMN embedding DROP NOT NULL;
ALTER TABLE knowledge_chunks ALTER COLUMN embedding_sha256 DROP NOT NULL;
ALTER TABLE knowledge_chunks ADD CONSTRAINT knowledge_embedding_pair_check
    CHECK ((embedding IS NULL AND embedding_sha256 IS NULL)
        OR (embedding IS NOT NULL AND embedding_sha256 IS NOT NULL));

ALTER TABLE chat_conversations ADD COLUMN title_state text
    CHECK (title_state IN ('provisional', 'generating', 'generated', 'fallback'));

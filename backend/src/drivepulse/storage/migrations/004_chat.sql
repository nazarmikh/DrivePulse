-- Additive chat state only. No existing evidence tables or migrations change.
CREATE TABLE chat_conversations (
 id uuid PRIMARY KEY, title text NOT NULL CHECK(length(title) BETWEEN 1 AND 200),
 created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE chat_messages (
 id uuid PRIMARY KEY, conversation_id uuid NOT NULL REFERENCES chat_conversations ON DELETE CASCADE,
 ordinal bigint NOT NULL, request_id uuid NOT NULL, text text NOT NULL CHECK(length(text)>0),
 context jsonb NOT NULL CHECK(jsonb_typeof(context)='array'),
 created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(conversation_id,ordinal), UNIQUE(conversation_id,request_id)
);
CREATE FUNCTION chat_message_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'chat user messages and context are immutable'; END $$;
CREATE TRIGGER chat_message_immutable BEFORE UPDATE ON chat_messages FOR EACH ROW EXECUTE FUNCTION chat_message_immutable();
CREATE TABLE chat_attempts (
 id uuid PRIMARY KEY, conversation_id uuid NOT NULL REFERENCES chat_conversations ON DELETE CASCADE,
 message_id uuid NOT NULL REFERENCES chat_messages ON DELETE CASCADE,
 parent_id uuid REFERENCES chat_attempts ON DELETE CASCADE,
 request_id uuid NOT NULL, attempt_number integer NOT NULL CHECK(attempt_number>0),
 status text NOT NULL CHECK(status IN ('queued','running','completed','incomplete','stopped','failed','interrupted')),
 text text NOT NULL DEFAULT '', sources jsonb NOT NULL DEFAULT '[]',
 usage jsonb NOT NULL DEFAULT '{"input_tokens":0,"output_tokens":0,"model_calls":0,"partial":true}',
 trace jsonb NOT NULL DEFAULT '[]', stop_reason text, error_code text,
 created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(message_id,attempt_number), UNIQUE(conversation_id,request_id)
);
CREATE UNIQUE INDEX chat_one_active ON chat_attempts(conversation_id) WHERE status IN ('queued','running');
CREATE TABLE chat_events (
 attempt_id uuid NOT NULL REFERENCES chat_attempts ON DELETE CASCADE,
 seq bigint NOT NULL, kind text NOT NULL, data jsonb NOT NULL,
 PRIMARY KEY(attempt_id,seq)
);

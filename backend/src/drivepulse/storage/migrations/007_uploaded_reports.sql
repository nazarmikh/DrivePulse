-- Independent evidence identities; no artificial research predictions or snapshots.
ALTER TABLE chat_conversations ADD COLUMN workspace text NOT NULL DEFAULT 'research'
 CHECK(workspace IN ('research','uploads'));
CREATE INDEX chat_workspace_updated ON chat_conversations(workspace,updated_at DESC);
CREATE TABLE uploaded_drives (
 id uuid PRIMARY KEY, model text NOT NULL, serial text, label text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(model,serial)
);
CREATE TABLE uploaded_reports (
 id uuid PRIMARY KEY, drive_id uuid NOT NULL REFERENCES uploaded_drives,
 sha256 text NOT NULL CHECK(length(sha256)=64), original bytea NOT NULL,
 parsed jsonb NOT NULL, metadata jsonb NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(drive_id,sha256,metadata)
);
CREATE INDEX uploaded_report_order ON uploaded_reports(created_at DESC,id);
CREATE TRIGGER uploaded_report_immutable BEFORE UPDATE ON uploaded_reports
 FOR EACH ROW EXECUTE FUNCTION chat_message_immutable();
CREATE TABLE uploaded_document_cache (
 id text PRIMARY KEY, model text NOT NULL, query text NOT NULL, record jsonb NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now()
);

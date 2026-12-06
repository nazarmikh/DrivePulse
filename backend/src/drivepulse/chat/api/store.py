"""Transactional chat state. User messages are immutable; event writes are atomic."""
from uuid import uuid4
from psycopg.types.json import Jsonb
from drivepulse.storage.database import connect

ACTIVE = ('queued', 'running')


class ChatError(Exception):
    def __init__(self, code, status=409, message=None):
        self.code, self.status = code, status
        self.message = message or code
        super().__init__(self.message)


def require(row):
    if row is None:
        raise ChatError('not_found', 404)
    return row


class ChatStore:
    def __init__(self, url, workspace='research'):
        if workspace not in ('research','uploads'): raise ValueError('Unknown workspace')
        self.url, self.workspace = url, workspace

    def create(self, title, *, auto_title=False):
        with connect(self.url) as c:
            return c.execute('''INSERT INTO chat_conversations(id,title,workspace,title_state)
                VALUES (%s,%s,%s,%s) RETURNING *''',
                (uuid4(), title, self.workspace, 'provisional' if auto_title else None)).fetchone()

    def list(self):
        with connect(self.url) as c:
            return c.execute('''SELECT c.*, (c.title_state = 'generating' OR
                (c.title_state = 'provisional' AND EXISTS (SELECT 1 FROM chat_attempts a
                    WHERE a.conversation_id=c.id AND a.status IN ('queued','running','completed'))))
                IS TRUE AS title_pending FROM chat_conversations c
                WHERE c.workspace=%s ORDER BY c.updated_at DESC,c.id''', (self.workspace,)).fetchall()

    def read(self, chat_id):
        with connect(self.url) as c:
            chat = require(c.execute('SELECT * FROM chat_conversations WHERE id=%s AND workspace=%s', (chat_id,self.workspace)).fetchone())
            chat['messages'] = c.execute('SELECT * FROM chat_messages WHERE conversation_id=%s ORDER BY ordinal', (chat_id,)).fetchall()
            for m in chat['messages']:
                m['attempts'] = c.execute('SELECT * FROM chat_attempts WHERE message_id=%s ORDER BY attempt_number', (m['id'],)).fetchall()
            return chat

    def attempt(self, attempt_id):
        with connect(self.url) as c:
            return require(c.execute('SELECT a.* FROM chat_attempts a JOIN chat_conversations c ON c.id=a.conversation_id WHERE a.id=%s AND c.workspace=%s', (attempt_id,self.workspace)).fetchone())

    def _event(self, c, attempt_id, kind, data):
        # Caller holds the attempt row lock, or is creating the row.
        seq = c.execute('SELECT coalesce(max(seq),0)+1 AS n FROM chat_events WHERE attempt_id=%s', (attempt_id,)).fetchone()['n']
        c.execute('INSERT INTO chat_events VALUES (%s,%s,%s,%s)', (attempt_id, seq, kind, Jsonb(data)))

    def _new_attempt(self, c, chat, message, request_id, parent=None):
        a = c.execute('''INSERT INTO chat_attempts(id,conversation_id,message_id,parent_id,request_id,attempt_number,status)
            VALUES (%s,%s,%s,%s,%s,%s,'queued') RETURNING *''',
            (uuid4(), chat, message, None if parent is None else parent['id'], request_id,
             1 if parent is None else parent['attempt_number'] + 1)).fetchone()
        self._event(c, a['id'], 'created', {'status': 'queued', 'attempt_id': str(a['id'])})
        c.execute('UPDATE chat_conversations SET updated_at=now() WHERE id=%s', (chat,))
        return a

    def submit(self, chat, request_id, text, context, preflight):
        with connect(self.url) as c:
            require(c.execute('SELECT id FROM chat_conversations WHERE id=%s AND workspace=%s FOR UPDATE', (chat,self.workspace)).fetchone())
            existing = c.execute('SELECT * FROM chat_messages WHERE conversation_id=%s AND request_id=%s', (chat, request_id)).fetchone()
            if existing:
                if existing['text'] != text or existing['context'] != context:
                    raise ChatError('idempotency_conflict')
                return c.execute('SELECT * FROM chat_attempts WHERE message_id=%s AND attempt_number=1', (existing['id'],)).fetchone()
            if c.execute('SELECT 1 FROM chat_attempts WHERE conversation_id=%s AND request_id=%s', (chat, request_id)).fetchone():
                raise ChatError('idempotency_conflict')
            self._inactive(c, chat)
            preflight(self.history(c, chat) + [user_turn(text, context)])
            ordinal = c.execute('SELECT coalesce(max(ordinal),0)+1 AS n FROM chat_messages WHERE conversation_id=%s', (chat,)).fetchone()['n']
            m = c.execute('INSERT INTO chat_messages VALUES (%s,%s,%s,%s,%s,%s,now()) RETURNING id',
                          (uuid4(), chat, ordinal, request_id, text, Jsonb(context))).fetchone()
            return self._new_attempt(c, chat, m['id'], request_id)

    def _inactive(self, c, chat):
        if c.execute("SELECT 1 FROM chat_attempts WHERE conversation_id=%s AND status IN ('queued','running')", (chat,)).fetchone():
            raise ChatError('active_generation')

    def retry(self, parent_id, request_id, preflight):
        parent = self.attempt(parent_id)
        with connect(self.url) as c:
            require(c.execute('SELECT id FROM chat_conversations WHERE id=%s AND workspace=%s FOR UPDATE', (parent['conversation_id'],self.workspace)).fetchone())
            existing = c.execute('SELECT * FROM chat_attempts WHERE conversation_id=%s AND request_id=%s', (parent['conversation_id'], request_id)).fetchone()
            if existing:
                if existing['parent_id'] != parent['id']:
                    raise ChatError('idempotency_conflict')
                return existing
            self._inactive(c, parent['conversation_id'])
            latest = c.execute('''SELECT a.id FROM chat_attempts a JOIN chat_messages m ON m.id=a.message_id
                WHERE a.conversation_id=%s ORDER BY m.ordinal DESC,a.attempt_number DESC LIMIT 1''', (parent['conversation_id'],)).fetchone()
            if latest['id'] != parent['id']:
                raise ChatError('retry_order')
            preflight(self.history(c, parent['conversation_id']) + [retry_turn(parent['message_id'])])
            return self._new_attempt(c, parent['conversation_id'], parent['message_id'], request_id, parent)

    def history(self, c, chat, exclude_attempt=None):
        history = []
        for m in c.execute('SELECT * FROM chat_messages WHERE conversation_id=%s ORDER BY ordinal', (chat,)).fetchall():
            history.append(user_turn(m['text'], m['context']))
            for a in c.execute('SELECT * FROM chat_attempts WHERE message_id=%s ORDER BY attempt_number', (m['id'],)).fetchall():
                if a['id'] == exclude_attempt:
                    continue
                # Complete message/attempt text and original references, never raw payloads.
                import json
                history.append({'role': 'assistant', 'content': json.dumps({
                    'text': a['text'], 'status': a['status'], 'incomplete': a['status'] != 'completed',
                    'attempt_id': str(a['id']), 'parent_id': str(a['parent_id']) if a['parent_id'] else None,
                    'sources': a['sources']}, ensure_ascii=False)})
        return history

    def request_history(self, a):
        with connect(self.url) as c:
            history = self.history(c, a['conversation_id'], a['id'])
        if a['parent_id']:
            history.append(retry_turn(a['message_id']))
        return history

    def event(self, attempt_id, kind, data, *, text=None, citation=None, status=None, **fields):
        with connect(self.url) as c:
            a = c.execute('SELECT * FROM chat_attempts WHERE id=%s FOR UPDATE', (attempt_id,)).fetchone()
            if a is None or a['status'] not in ACTIVE:
                return False
            if kind == 'started' and a['status'] != 'queued':
                return False
            if kind == 'terminal' and data.get('usage') is None:
                data = {**data, 'usage': a['usage']}
                fields['usage'] = a['usage']
            if kind == 'text_reset':
                c.execute("UPDATE chat_attempts SET text='' WHERE id=%s", (attempt_id,))
            if text is not None:
                c.execute('UPDATE chat_attempts SET text=text || %s WHERE id=%s', (text, attempt_id))
            if citation is not None and citation not in a['sources']:
                c.execute('UPDATE chat_attempts SET sources=sources || %s WHERE id=%s', (Jsonb([citation]), attempt_id))
            if status:
                c.execute('UPDATE chat_attempts SET status=%s WHERE id=%s', (status, attempt_id))
            for key, value in fields.items():
                if key not in {'usage','trace','stop_reason','error_code'}:
                    raise ValueError('Unsupported attempt field')
                from psycopg import sql
                c.execute(sql.SQL('UPDATE chat_attempts SET {}=%s WHERE id=%s').format(sql.Identifier(key)),
                          (Jsonb(value) if key in {'usage','trace'} else value, attempt_id))
            c.execute('UPDATE chat_attempts SET updated_at=now() WHERE id=%s', (attempt_id,))
            self._event(c, attempt_id, kind, data)
            return True

    def record_trace(self, attempt_id, trace):
        """Persist bounded rejection metadata before allowing a retry; no raw payloads."""
        with connect(self.url) as c:
            return c.execute("""UPDATE chat_attempts SET trace=%s
                WHERE id=%s AND status IN ('queued','running') RETURNING id""",
                (Jsonb(trace), attempt_id)).fetchone() is not None

    def terminal(self, attempt_id, status, reason, *, usage=None, trace=None, error=None):
        fields = {'stop_reason': reason, 'error_code': error}
        if usage is not None:
            fields['usage'] = usage
        if trace is not None:
            fields['trace'] = trace
        return self.event(attempt_id, 'terminal', {'status': status, 'stop_reason': reason,
            'error_code': error, 'incomplete': status != 'completed', 'usage': usage}, status=status, **fields)

    def claim_title(self, chat):
        with connect(self.url) as c:
            claimed = c.execute('''UPDATE chat_conversations SET title_state='generating'
                WHERE id=%s AND workspace=%s AND title_state='provisional' RETURNING id''',
                (chat, self.workspace)).fetchone()
            if claimed:
                return c.execute('''SELECT text,context FROM chat_messages
                    WHERE conversation_id=%s ORDER BY ordinal LIMIT 1''', (chat,)).fetchone()

    def finish_title(self, chat, title, *, generated):
        with connect(self.url) as c:
            # Both workspaces share a sidebar. Serialize display-title claims across them.
            c.execute('SELECT pg_advisory_xact_lock(hashtext(%s), hashtext(%s))',
                      ('drivepulse.chat', 'display_titles'))
            candidate = title
            number = 2
            while c.execute('''SELECT EXISTS (
                SELECT 1 FROM chat_conversations WHERE id<>%s AND lower(title)=lower(%s)
            ) AS taken''', (chat, candidate)).fetchone()['taken']:
                prefix = f'{number} · '
                candidate = prefix + title[:64-len(prefix)].rstrip()
                number += 1
            c.execute('''UPDATE chat_conversations SET title=%s,title_state=%s
                WHERE id=%s AND workspace=%s AND title_state='generating' ''',
                (candidate, 'generated' if generated else 'fallback', chat, self.workspace))

    def recover(self):
        with connect(self.url) as c:
            c.execute('''UPDATE chat_conversations SET title_state='fallback'
                WHERE workspace=%s AND (title_state='generating' OR
                    (title_state='provisional' AND EXISTS (SELECT 1 FROM chat_attempts a
                        WHERE a.conversation_id=chat_conversations.id AND a.status='completed')))''', (self.workspace,))
            ids = c.execute("SELECT a.id FROM chat_attempts a JOIN chat_conversations c ON c.id=a.conversation_id WHERE c.workspace=%s AND a.status IN ('queued','running')",(self.workspace,)).fetchall()
        for a in ids:
            self.terminal(a['id'], 'interrupted', 'backend_restart')

    def events(self, attempt_id, after):
        self.attempt(attempt_id)
        with connect(self.url) as c:
            return c.execute('SELECT seq,kind,data FROM chat_events WHERE attempt_id=%s AND seq>%s ORDER BY seq', (attempt_id, after)).fetchall()

    def delete(self, chat):
        with connect(self.url) as c:
            require(c.execute('DELETE FROM chat_conversations WHERE id=%s AND workspace=%s RETURNING id', (chat,self.workspace)).fetchone())


def user_turn(text, context):
    import json
    return {'role': 'user', 'content': json.dumps({'text': text, 'selected_context': context}, ensure_ascii=False)}


def retry_turn(message):
    return {'role': 'user', 'content': 'Explicit retry of original user message ' + str(message) + '; previous attempts remain labelled incomplete where applicable.'}

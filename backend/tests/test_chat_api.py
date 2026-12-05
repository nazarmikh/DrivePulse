"""Persistent local HTTP/agent lifecycle tests; scripted provider, real PostgreSQL."""
import asyncio
import copy
import json
import os
from uuid import uuid4, UUID
from contextlib import asynccontextmanager
from types import SimpleNamespace
import httpx
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
import pytest
from drivepulse.storage.database import migrate, connect
from drivepulse.storage.repository import PredictionRepository
from drivepulse.prediction.demo import DATASET_ROOT, DATASET_ID
from drivepulse.mcp.postgres import PostgresBackend
from drivepulse.chat.api.context import EvidenceContext
from drivepulse.chat.api.service import ChatService
from drivepulse.chat.api.http import create_app
from drivepulse.chat.api.budgets import Limits
from fakes import reply, text, tool_use


class FakeStream:
    def __init__(self, turns=None, *, block=False):
        self.turns = list(turns or [(['answer'], reply(text('answer')))])
        self.requests = []
        self.entered, self.release = asyncio.Event(), asyncio.Event()
        self.block, self.cancelled, self.closed = block, False, False

    async def generate(self, request, emit):
        self.requests.append(copy.deepcopy(request))
        chunks, response = self.turns.pop(0)
        try:
            for chunk in chunks:
                await emit(chunk)
            self.entered.set()
            if self.block:
                await self.release.wait()
            if isinstance(response, Exception):
                raise response
            return response
        except asyncio.CancelledError:
            self.cancelled = True
            raise

    async def close(self):
        self.closed = True


@pytest.fixture(scope='module')
def database():
    url = os.environ.get('DRIVEPULSE_TEST_DATABASE_URL')
    if not url:
        pytest.skip('Set DRIVEPULSE_TEST_DATABASE_URL for real isolated chat tests')
    schema = 'chat_' + uuid4().hex
    with psycopg.connect(url, autocommit=True) as c:
        c.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
    scoped = make_conninfo(url, options=f'-c search_path={schema}')
    try:
        migrate(scoped)
        imported = PredictionRepository(scoped).import_demo(DATASET_ROOT)
        backend = PostgresBackend(scoped, source_id=DATASET_ID, demo_date='2026-05-15', stream_id=imported['stream_id'])
        yield scoped, backend
    finally:
        with psycopg.connect(url, autocommit=True) as c:
            c.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))


@pytest.fixture(autouse=True)
def clean_chat(database):
    with connect(database[0]) as c:
        c.execute('TRUNCATE chat_conversations CASCADE')


def selected(database):
    with connect(database[0]) as c:
        records = c.execute("SELECT DISTINCT ON (d.record->>'threshold_crossing') p.record FROM predictions p JOIN alert_decisions d USING(prediction_id) ORDER BY d.record->>'threshold_crossing',p.prediction_id LIMIT 2").fetchall()
    return [{'dataset_id': DATASET_ID, 'drive_id': p['record']['drive_id'], 'date': '2026-05-15',
             'prediction_id': p['record']['prediction_id'], 'snapshot_id': p['record']['snapshot_id']} for p in records]


@asynccontextmanager
async def server(database, providers, limits=None, **options):
    pending = list(providers)
    service = ChatService(database[0], database[1], lambda: pending.pop(0), EvidenceContext(database[1]), limits=limits, **options)
    app = create_app(service)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://localhost') as client:
            yield client, service


async def create(client):
    result = await client.post('/conversations', json={})
    assert result.status_code == 201
    return result.json()['id']


async def submit(client, chat, question='General question', context=None, key=None):
    return await client.post(f'/conversations/{chat}/messages', json={'request_id': key or str(uuid4()),
        'text': question, 'context': context or []})


async def terminal(client, attempt):
    for _ in range(400):
        response = await client.get('/attempts/' + attempt)
        if response.json()['status'] not in ('queued','running'):
            return response.json()
        await asyncio.sleep(.02)
    pytest.fail('Attempt remained active')


async def test_general_streaming_persistence_and_restart(database):
    fake = FakeStream([(['hello ', 'world'], reply(text('hello world'), tokens=(20, 3)))])
    async with server(database, [fake]) as (client, service):
        chat = await create(client)
        a = (await submit(client, chat)).json()
        result = await terminal(client, a['id'])
        assert result['status'] == 'completed' and result['text'] == 'hello world'
        assert result['usage'] == {'input_tokens':20,'output_tokens':3,'model_calls':1,'partial':False}
        events = (await client.get(f"/attempts/{a['id']}/events")).text
        assert events.index('event: created') < events.index('event: started') < events.index('event: text_delta') < events.index('event: terminal')
        assert 'thinking' not in events
        assert fake.closed
    async with server(database, []) as (client, _):
        reopened = (await client.get('/conversations/' + chat)).json()
        assert reopened['messages'][0]['attempts'][0]['text'] == 'hello world'
        assert len((await client.get('/conversations')).json()) == 1
        assert (await client.delete('/conversations/' + chat)).status_code == 204
        assert (await client.get('/conversations/' + chat)).status_code == 404


async def test_validated_multi_context_immutable_and_invalid_references(database):
    fakes = [FakeStream(), FakeStream()]
    context = selected(database)
    async with server(database, fakes) as (client, _):
        chat = await create(client)
        a = await submit(client, chat, context=context)
        assert a.status_code == 202
        await terminal(client, a.json()['id'])
        a2 = await submit(client, chat, context=context[1:])
        await terminal(client, a2.json()['id'])
        messages = (await client.get('/conversations/' + chat)).json()['messages']
        assert len(messages[0]['context']) == 2 and len(messages[1]['context']) == 1
        assert messages[0]['context'][0]['model_sha256']
        with connect(database[0]) as c:
            with pytest.raises(psycopg.Error, match='immutable'):
                c.execute("UPDATE chat_messages SET context='[]' WHERE id=%s", (messages[0]['id'],))
        for field,value in [('date','2026-05-16'),('snapshot_id','wrong'),('prediction_id','wrong'),('dataset_id','wrong'),('drive_id','wrong')]:
            bad = copy.deepcopy(context); bad[0][field] = value
            assert (await submit(client, chat, context=bad)).status_code == 422
        bad = copy.deepcopy(context); bad[0]['evidence'] = 'untrusted'
        assert (await submit(client, chat, context=bad)).status_code == 422
        assert len(fakes[0].requests) == len(fakes[1].requests) == 1


async def test_concurrent_duplicate_stop_retry_and_lineage(database):
    fake = FakeStream([(['partial'], reply(text('partial')))], block=True)
    retry_fake = FakeStream()
    async with server(database, [fake, retry_fake]) as (client, _):
        chat = await create(client); key = str(uuid4())
        one,two = await asyncio.gather(submit(client,chat,key=key), submit(client,chat,key=key))
        assert one.status_code == two.status_code == 202 and one.json()['id'] == two.json()['id']
        a = one.json()['id']; await fake.entered.wait()
        assert (await submit(client,chat)).status_code == 409
        assert (await submit(client,chat,question='changed',key=key)).status_code == 409
        stopped = await client.post('/attempts/' + a + '/stop')
        assert stopped.json()['status'] == 'stopped' and stopped.json()['text'] == 'partial'
        assert stopped.json()['incomplete'] and stopped.json()['usage']['partial']
        assert (await client.post('/attempts/' + a + '/stop')).json()['status'] == 'stopped'
        key2 = str(uuid4())
        r = await client.post('/attempts/' + a + '/retry', json={'request_id':key2})
        assert r.status_code == 202
        same = await client.post('/attempts/' + a + '/retry', json={'request_id':key2})
        assert same.json()['id'] == r.json()['id']
        done = await terminal(client,r.json()['id'])
        assert done['parent_id'] == a and done['attempt_number'] == 2
        history = (await client.get('/conversations/' + chat)).json()['messages']
        assert len(history) == 1 and len(history[0]['attempts']) == 2
        assert fake.cancelled and fake.closed
        assert 'partial' in json.dumps(retry_fake.requests[0]['messages'])
        assert 'stopped' in json.dumps(retry_fake.requests[0]['messages'])


async def test_other_chats_independent_delete_cancels_and_finish_wins_stop(database):
    slow = FakeStream(block=True); fast = FakeStream()
    async with server(database, [slow, fast]) as (client, service):
        c1,c2 = await create(client),await create(client)
        a1 = (await submit(client,c1)).json()['id']; await slow.entered.wait()
        a2 = (await submit(client,c2)).json()['id']; await terminal(client,a2)
        assert (await client.post('/attempts/' + a2 + '/stop')).json()['status'] == 'completed'
        assert (await client.delete('/conversations/' + c1)).status_code == 204
        assert (await client.get('/attempts/' + a1)).status_code == 404
        assert slow.cancelled and slow.closed
        assert (await client.get('/conversations/' + c2)).status_code == 200


async def test_sse_detach_reattach_does_not_cancel_or_duplicate(database):
    fake = FakeStream([(['already retrieved'],reply(text('already retrieved')))], block=True)
    async with server(database,[fake]) as (client,service):
        a = (await submit(client,await create(client))).json()['id']; await fake.entered.wait()
        # Drive the actual StreamingResponse iterator with a disconnecting request.
        route = next(r for r in create_app(service).routes if r.path.endswith('/events'))
        class Request:
            path_params = {'id':a}; headers = {}; query_params = {}
            disconnected = False
            async def is_disconnected(self): return self.disconnected
        request = Request(); response = await route.endpoint(request)
        iterator = response.body_iterator
        first = await anext(iterator)
        assert 'event: created' in first
        request.disconnected = True
        await iterator.aclose()
        assert not fake.cancelled
        assert (await client.get('/attempts/' + a)).json()['text'] == 'already retrieved'
        fake.release.set(); await terminal(client,a)
        replay = await client.get('/attempts/' + a + '/events', headers={'Last-Event-ID':'1'})
        assert 'event: created' not in replay.text and 'event: terminal' in replay.text
        assert len(fake.requests) == 1
        assert (await client.get('/attempts/' + a + '/events?after=9999')).status_code == 422


async def test_restart_recovery_and_exclusive_coordinator(database):
    from drivepulse.chat.api.store import ChatStore
    store = ChatStore(database[0]); chat = store.create('recover')['id']
    a = store.submit(chat,uuid4(),'keep this question',[],lambda _:None)
    async with server(database,[]) as (client,_):
        row = (await client.get('/attempts/' + str(a['id']))).json()
        assert row['status'] == 'interrupted' and row['text'] == ''
        assert 'keep this question' in (await client.get('/conversations/' + str(chat))).text
        other = ChatService(database[0],database[1],lambda:FakeStream(),EvidenceContext(database[1]))
        with pytest.raises(RuntimeError,match='already running'):
            await other.start()
        await other.close()


async def test_history_rejected_before_call_and_remains_readable(database):
    fake = FakeStream([(['z'*8000],reply(text('z'*8000)))])
    limits = Limits(evidence=4000,output=2000,output_bytes=10000)
    async with server(database,[fake],limits) as (client,service):
        from drivepulse.chat.api.store import user_turn
        from drivepulse.chat.prompts import SYSTEM_PROMPT
        question = 'q'*8000
        # Fit the first request exactly, independently of prompt/tool-description edits.
        # The persisted answer must then make a follow-up exceed this same budget.
        initial_size = limits.check([user_turn(question, [])], service.tools, SYSTEM_PROMPT, preflight=True)
        service.limits = Limits(context=initial_size+limits.evidence+limits.output,
                               evidence=limits.evidence,output=limits.output,output_bytes=limits.output_bytes)
        chat = await create(client)
        a = await submit(client,chat,question=question)
        assert a.status_code == 202,a.text
        first = await terminal(client,a.json()['id'])
        assert first['status'] == 'completed' and len(first['text']) == 8000, first
        rejected = await submit(client,chat,question='next')
        assert rejected.status_code == 413 and rejected.json()['error']['code'] == 'context_limit'
        assert len(fake.requests) == 1
        assert 'z'*8000 in (await client.get('/conversations/' + chat)).text


@pytest.mark.parametrize('failure', ['tool','duration','output','provider','mid_context','tool_calls','empty'])
async def test_explicit_incomplete_failed_states_and_bounds(database, failure):
    limits = Limits(seconds=.1 if failure=='duration' else 5, tool_bytes=1 if failure=='tool' else 8192,
                    output_bytes=2 if failure=='output' else 32768, tool_calls=1)
    if failure in ('tool','mid_context'):
        fake = FakeStream([([],reply(tool_use('t1','get_model_performance')))])
    elif failure=='empty':
        fake = FakeStream([(['   '], reply(text('   ')))])
    elif failure=='tool_calls':
        fake = FakeStream([([],reply(tool_use('t1','get_model_performance'))),
                           ([],reply(tool_use('t2','get_model_performance'))),
                           ([],reply(tool_use('t3','get_model_performance')))])
    else:
        fake = FakeStream([(['abc'],RuntimeError('private secret') if failure=='provider' else reply(text('abc')))], block=failure=='duration')
    async with server(database,[fake],limits) as (client,service):
        if failure=='mid_context':
            original = service.limits.check
            def budget(messages,tools,system,preflight=False):
                from drivepulse.chat.api.budgets import BudgetExceeded
                if not preflight and any(m.get('role')=='assistant' for m in messages):
                    raise BudgetExceeded('context_limit')
                return original(messages,tools,system,preflight=preflight)
            object.__setattr__(service.limits,'check',budget)
        a = (await submit(client,await create(client))).json()['id']
        final = await terminal(client,a)
        assert final['incomplete'] and final['status'] == ('failed' if failure=='provider' else 'incomplete')
        assert 'private secret' not in json.dumps(final)
        if failure=='empty':
            assert final['stop_reason'] == 'empty_provider_answer'
        if failure=='tool_calls':
            assert final['stop_reason']=='max_tool_calls' and final['text'].strip()
            assert len(service.store.attempt(UUID(a))['trace']) == 1 and len(fake.requests) == 3


async def test_full_history_original_refs_and_no_old_raw_tool_payload(database):
    context = selected(database)
    first = FakeStream([([],reply(tool_use('t1','get_prediction',drive_id=context[0]['drive_id']))),
                        (['first answer'],reply(text('first answer')))])
    second = FakeStream()
    async with server(database,[first,second]) as (client,_):
        chat = await create(client)
        a = (await submit(client,chat,question='original wording',context=context[:1])).json()['id']
        row = await terminal(client,a)
        assert row['status']=='completed',row
        assert row['sources'][0]['prediction_id']==context[0]['prediction_id']
        a2 = (await submit(client,chat,question='follow up',context=context[1:])).json()['id']
        await terminal(client,a2)
        sent = json.dumps(second.requests[0]['messages'])
        assert 'original wording' in sent and 'first answer' in sent and 'follow up' in sent
        assert context[0]['prediction_id'] in sent and context[1]['prediction_id'] in sent
        assert 'tool_result' not in sent and 'operational_provenance' not in sent


async def test_origin_guards_and_migrations_preserve_evidence(database):
    with connect(database[0]) as c:
        before = c.execute('SELECT count(*) AS n FROM predictions').fetchone()['n']
    async with server(database,[]) as (client,_):
        assert (await client.post('/conversations',json={},headers={'Origin':'https://evil.example'})).status_code==403
        assert (await client.post('/conversations',json={},headers={'Origin':'http://localhost:3000'})).status_code==201
        assert (await client.get('/conversations',headers={'Host':'evil.example'})).status_code==400
    migrate(database[0])
    with connect(database[0]) as c:
        assert c.execute('SELECT count(*) AS n FROM predictions').fetchone()['n']==before==266
        assert c.execute('SELECT count(*) AS n FROM schema_migrations').fetchone()['n']==8


async def test_tcp_stream_disconnect_replay_and_stop_race(database):
    """Exercise real HTTP chunk delivery, rather than a buffering ASGI transport."""
    import socket
    import uvicorn
    fake = FakeStream([(['visible before completion'], reply(text('visible before completion')))], block=True)
    service = ChatService(database[0], database[1], lambda: fake, EvidenceContext(database[1]))
    sock = socket.socket()
    sock.bind(('127.0.0.1', 0))
    port = sock.getsockname()[1]
    runner = uvicorn.Server(uvicorn.Config(create_app(service), log_level='error', lifespan='on'))
    task = asyncio.create_task(runner.serve(sockets=[sock]))
    try:
        for _ in range(200):
            if runner.started: break
            await asyncio.sleep(.02)
        assert runner.started
        async with httpx.AsyncClient(base_url=f'http://127.0.0.1:{port}', timeout=10) as client:
            chat = await create(client)
            a = (await submit(client, chat)).json()['id']
            await asyncio.wait_for(fake.entered.wait(), 5)
            last = 0
            async with client.stream('GET', f'/attempts/{a}/events') as response:
                assert response.status_code == 200
                async for line in response.aiter_lines():
                    if line.startswith('id: '): last = int(line[4:])
                    if line.startswith('data: ') and 'visible before completion' in line:
                        break
            assert not fake.cancelled
            assert (await client.get(f'/attempts/{a}')).json()['status'] == 'running'
            # Release and Stop can race. Exactly one terminal event must win.
            fake.release.set()
            await client.post(f'/attempts/{a}/stop')
            final = await terminal(client, a)
            assert final['status'] in ('completed', 'stopped')
            replay = await client.get(f'/attempts/{a}/events', headers={'Last-Event-ID': str(last)})
            assert replay.text.count('event: terminal') == 1
            events = service.store.events(UUID(a), 0)
            assert events[-1]['kind'] == 'terminal'
            assert len(fake.requests) == 1
    finally:
        runner.should_exit = True
        await asyncio.wait_for(task, 10)
        sock.close()


async def test_different_concurrent_submissions_and_retry_order(database):
    fake = FakeStream(block=True)
    async with server(database, [fake, FakeStream()]) as (client, _):
        chat = await create(client)
        responses = await asyncio.gather(submit(client, chat, 'one'), submit(client, chat, 'two'))
        assert sorted(r.status_code for r in responses) == [202, 409]
        attempt = next(r.json()['id'] for r in responses if r.status_code == 202)
        await asyncio.wait_for(fake.entered.wait(), 5)
        await client.post(f'/attempts/{attempt}/stop')
        next_attempt = (await submit(client, chat, 'next question')).json()['id']
        await terminal(client, next_attempt)
        rejected = await client.post(f'/attempts/{attempt}/retry', json={'request_id': str(uuid4())})
        assert rejected.status_code == 409 and rejected.json()['error']['code'] == 'retry_order'


async def test_running_recovery_and_queued_stop_never_calls_provider(database):
    from drivepulse.chat.api.store import ChatStore
    store = ChatStore(database[0])
    chat = store.create('recovery')['id']
    old = store.submit(chat, uuid4(), 'preserved', [], lambda _: None)
    store.event(old['id'], 'started', {'status': 'running'}, status='running')
    store.event(old['id'], 'text_delta', {'text': 'partial'}, text='partial')
    async with server(database, []) as (client, service):
        old = (await client.get('/attempts/' + str(old['id']))).json()
        assert old['status'] == 'interrupted' and old['text'] == 'partial' and old['incomplete']
        # No await between durable insertion and Stop; dispatcher cannot claim it yet.
        queued = store.submit(chat, uuid4(), 'stop before claim', [], lambda _: None)
        store.terminal(queued['id'], 'stopped', 'explicit_stop')
        service.launch(queued)
        await asyncio.sleep(.1)
        assert store.attempt(queued['id'])['status'] == 'stopped'
        assert [e['kind'] for e in store.events(queued['id'], 0)] == ['created', 'terminal']


async def test_real_document_citations_resolve_and_survive_history(database, tmp_path):
    from pathlib import Path
    from drivepulse.knowledge.embedding import Embedder
    from drivepulse.knowledge.index import KnowledgeIndex, ingest
    from drivepulse.knowledge.backend import RetrievalBackend
    corpus = Path(__file__).resolve().parents[2] / 'knowledge'
    worker = Embedder(Path(os.environ.get('DRIVEPULSE_TEST_EMBEDDING_DIR', corpus / 'processed/model')))
    path = database[0]
    index_id = 'chat-citations'
    try:
        await asyncio.to_thread(ingest, corpus, path, worker, index_id=index_id)
        index = KnowledgeIndex(path, worker, index_id=index_id)
        fakes = [FakeStream([([], reply(tool_use('doc', 'search_knowledge', query='What do SHAP contributions explain?', top_k=2))),
                             (['Model output, not physical causes.'], reply(text('Model output, not physical causes.')))]), FakeStream()]
        pending = list(fakes)
        service = ChatService(database[0], RetrievalBackend(database[1], index), lambda: pending.pop(0), EvidenceContext(database[1], index))
        app = create_app(service)
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://localhost') as client:
                chat = await create(client)
                first = (await submit(client, chat)).json()['id']
                done = await terminal(client, first)
                assert done['status'] == 'completed', done
                assert done['sources']
                for source in done['sources']:
                    resolved = index.resolve(source['chunk_id'])
                    assert source['excerpt'] == resolved['text']
                    assert source['document_sha256'] == resolved['source']['document_sha256']
                    assert source['corpus_sha256'] == index.configuration['corpus_sha256']
                events = await client.get(f'/attempts/{first}/events')
                assert 'event: citation' in events.text and 'trace' not in events.text
                second = (await submit(client, chat, 'follow up')).json()['id']
                await terminal(client, second)
                sent = json.dumps(fakes[1].requests[0]['messages'])
                assert done['sources'][0]['chunk_id'] in sent
                assert 'tool_result' not in sent
    finally:
        worker.close()


async def test_provider_adapter_filters_reasoning_and_closes_on_cancel(monkeypatch,tmp_path):
    from drivepulse.chat.api.provider import AnthropicProvider
    import anthropic
    class Stream:
        exited = False
        async def __aenter__(self): return self
        async def __aexit__(self, *args): self.exited = True
        def __aiter__(self): return self.events()
        async def events(self):
            for kind, content in [('thinking_delta', 'private'), ('signature_delta', 'signature'), ('text_delta', 'public')]:
                yield SimpleNamespace(type='content_block_delta', delta=SimpleNamespace(type=kind, text=content))
        async def get_final_message(self): return reply(text('public'))
    stream = Stream()
    class SDK:
        closed = False
        def __init__(self, **kwargs): self.messages = SimpleNamespace(stream=lambda **kw: stream)
        async def close(self): self.closed = True
    monkeypatch.setattr(anthropic, 'AsyncAnthropic', SDK)
    from drivepulse.chat.api.spending import SpendingLedger
    provider = AnthropicProvider('fake',ledger=SpendingLedger(tmp_path/'provider-budget.sqlite3'))
    seen = []
    async def emit(text): seen.append(text)
    request = dict(model='claude-haiku-5-5',max_tokens=100,system='test',tools=[],messages=[])
    await provider.generate(request, emit)
    assert seen == ['public'] and stream.exited
    stream.exited = False
    async def cancel(text): raise asyncio.CancelledError
    with pytest.raises(asyncio.CancelledError): await provider.generate(request, cancel)
    await provider.close()
    assert stream.exited and provider.client.closed



@pytest.mark.parametrize('finish', ['complete', 'exhausted', 'truncated'])
async def test_cumulative_output_allowance_and_preserved_evidence(database, finish):
    context = selected(database)[:1]
    turns = [(['draft'], reply(text('draft'), tool_use('p', 'get_prediction', drive_id=context[0]['drive_id']), tokens=(10, 7)))]
    if finish == 'complete':
        turns += [([], reply(tool_use('p2', 'get_prediction', drive_id=context[0]['drive_id']), tokens=(20, 8))),
                  (['final'], reply(text('final'), tokens=(30, 5)))]
    else:
        last = reply(tool_use('unused', 'get_model_performance'), tokens=(20, 13)) if finish == 'exhausted' else reply(text('partial'), stop_reason='max_tokens', tokens=(20, 13))
        turns += [(['partial'], last)]
    fake = FakeStream(turns)
    async with server(database, [fake], Limits(output=20)) as (client, service):
        a = (await submit(client, await create(client), context=context)).json()['id']
        result = await terminal(client, a)
        assert [r['max_tokens'] for r in fake.requests] == ([20, 13, 5] if finish == 'complete' else [20, 13])
        assert result['usage'] == {'input_tokens':60 if finish=='complete' else 30,
            'output_tokens':20,'model_calls':3 if finish=='complete' else 2,'partial':False}
        assert result['status'] == ('completed' if finish=='complete' else 'incomplete')
        assert result['stop_reason'] == ('end_turn' if finish=='complete' else 'output_token_limit')
        assert result['text'] == ('final' if finish=='complete' else 'partial')
        assert result['sources'][0]['prediction_id'] == context[0]['prediction_id']
        calls = service.store.attempt(UUID(a))['trace']
        assert len(calls) == (2 if finish=='complete' else 1)  # no work after exhaustion


async def test_stop_preserves_known_usage_and_unknown_inflight_usage(database):
    fake = FakeStream([([], reply(tool_use('p', 'get_model_performance'), tokens=(10, 7))),
                       (['in flight'], reply(text('in flight'), tokens=(500, 500)))])
    second_entered = asyncio.Event()
    original = fake.generate
    async def generate(request, emit):
        if fake.requests:
            fake.block = True
            second_entered.set()
        return await original(request, emit)
    fake.generate = generate
    async with server(database, [fake], Limits(output=20)) as (client, _):
        a = (await submit(client, await create(client))).json()['id']
        await asyncio.wait_for(second_entered.wait(), 5)
        result = (await client.post(f'/attempts/{a}/stop')).json()
        assert result['status'] == 'stopped'
        assert result['usage'] == {'input_tokens':10,'output_tokens':7,'model_calls':1,'partial':True}
        assert [r['max_tokens'] for r in fake.requests] == [20, 13]


@pytest.mark.parametrize('effort', [None, 'low', 'high', 'xhigh', 'max'])
async def test_effort_reaches_provider(database, effort):
    fake = FakeStream()
    async with server(database, [fake], effort=effort) as (client, _):
        a = (await submit(client, await create(client))).json()['id']
        assert (await terminal(client,a))['status'] == 'completed'
        assert fake.requests[0]['output_config']['effort'] == (effort or 'low')


@pytest.mark.parametrize('effort', [None, 'low', 'invalid'])
def test_cli_propagates_and_validates_configured_effort(monkeypatch, effort):
    from drivepulse.chat.api import __main__ as cli
    import drivepulse.mcp.postgres
    import uvicorn
    from pydantic import ValidationError
    for key in ['DRIVEPULSE_DATABASE_URL','DRIVEPULSE_SOURCE_ID','DRIVEPULSE_DEMO_DATE','DRIVEPULSE_ALERT_STREAM_ID','ANTHROPIC_API_KEY']:
        monkeypatch.setenv(key, 'fake')
    monkeypatch.delenv('DRIVEPULSE_KNOWLEDGE_INDEX', raising=False)
    monkeypatch.delenv('DRIVEPULSE_KNOWLEDGE_INDEX_ID', raising=False)
    monkeypatch.delenv('LLM_EFFORT', raising=False)
    if effort is not None: monkeypatch.setenv('LLM_EFFORT', effort)
    monkeypatch.setattr(drivepulse.mcp.postgres, 'PostgresBackend', lambda *a, **kw: object())
    captured = []
    monkeypatch.setattr(cli, 'create_app', lambda service, **kw: captured.append(service) or object())
    monkeypatch.setattr(uvicorn, 'run', lambda *a, **kw: None)
    if effort == 'invalid':
        with pytest.raises(ValidationError, match='literal_error'): cli.main()
        assert not captured
    else:
        cli.main()
        assert captured[0].effort == (effort or 'low')


async def test_historical_drive_access_selection_immutability_and_retry(database):
    a, b = selected(database)
    def fetch_a(*, fail=False):
        return FakeStream([([], reply(tool_use('old', 'get_prediction', drive_id=a['drive_id']))),
                           (['followup'], RuntimeError('offline failure') if fail else reply(text('followup')))])
    first, second, third, failed, retry = FakeStream(), fetch_a(), fetch_a(), fetch_a(fail=True), fetch_a()
    async with server(database, [first, second, third, failed, retry], Limits(output=20)) as (client, _):
        chat = await create(client)
        expected = [[a], [b], [], []]
        ids = []
        for refs in expected:
            attempt = (await submit(client, chat, context=refs)).json()['id']
            ids.append(attempt)
            result = await terminal(client, attempt)
            if len(ids)>1:
                assert result['sources'][0]['prediction_id'] == a['prediction_id']
        assert result['status'] == 'failed'
        retried = await client.post(f'/attempts/{ids[-1]}/retry', json={'request_id':str(uuid4())})
        assert retried.status_code == 202
        result = await terminal(client,retried.json()['id'])
        assert result['status']=='completed' and result['parent_id']==ids[-1]
        assert retry.requests[0]['max_tokens'] == 20  # fresh budget for this attempt
        messages = (await client.get('/conversations/'+chat)).json()['messages']
        assert len(messages)==4 and len(messages[-1]['attempts'])==2
        keys = ('dataset_id','drive_id','date','prediction_id','snapshot_id')
        assert [[{k:c[k] for k in keys} for c in m['context']] for m in messages] == expected
        for provider in (second, third, failed, retry):
            call = provider.requests[1]['messages'][-1]['content'][0]
            assert not call['is_error']
            payload = json.loads(call['content'])
            assert payload['prediction_id']==a['prediction_id'] and payload['snapshot_id']==a['snapshot_id']


async def test_unrelated_cross_conversation_and_mismatched_context_rejected(database):
    a, b = selected(database)
    fake = FakeStream([([], reply(tool_use('other-chat', 'get_prediction', drive_id=b['drive_id']),
                                 tool_use('unknown', 'get_prediction', drive_id='not-in-chat'),
                                 tool_use('snapshot', 'get_prediction', drive_id=a['drive_id'], snapshot_id=b['snapshot_id']),
                                 tool_use('date', 'get_prediction', drive_id=a['drive_id'], date='2026-05-14'))),
                       (['Clarify context'], reply(text('Clarify context')))])
    async with server(database,[FakeStream(), FakeStream(), fake]) as (client,service):
        other = await create(client)
        await terminal(client,(await submit(client,other,context=[b])).json()['id'])
        chat = await create(client)
        await terminal(client,(await submit(client,chat,context=[a])).json()['id'])
        a2 = (await submit(client,chat)).json()['id']
        result = await terminal(client,a2)
        assert result['status']=='completed' and result['sources']==[]
        trace = service.store.attempt(UUID(a2))['trace']
        assert len(trace)==4 and all(c['is_error'] for c in trace)
        errors = fake.requests[1]['messages'][-1]['content']
        assert all(c['is_error'] and 'outside this conversation' in c['content'] for c in errors)


def test_historical_context_deduplication_and_ambiguity(database):
    from drivepulse.chat.api.context import Selection
    guard = EvidenceContext(database[1])
    a = guard.validate([Selection(**selected(database)[0])])[0]
    arguments = {'drive_id': a['drive_id']}
    assert guard.check_tool('get_prediction', arguments, [a, copy.deepcopy(a)]) == {
        **arguments, 'date':a['date'], 'snapshot_id':a['snapshot_id']}
    # Distinct stored reference shapes exercise resolution independently of evidence
    # retrieval. These synthetic IDs are never imported or served as HDD evidence.
    another_snapshot = {**a, 'snapshot_id':'other-test-snapshot', 'prediction_id':'other-test-prediction'}
    another_day = {**a, 'date':'2026-05-14', 'snapshot_id':'older-test-snapshot', 'prediction_id':'older-test-prediction'}
    allowed = [a, another_snapshot, another_day, copy.deepcopy(a)]
    before = copy.deepcopy(allowed)
    for args in (arguments, {**arguments,'date':a['date']}):
        with pytest.raises(ValueError,match='Ambiguous conversation context'):
            guard.check_tool('get_prediction', args, allowed)
    assert guard.check_tool('get_prediction',{**arguments,'snapshot_id':a['snapshot_id']},allowed)['date']==a['date']
    assert guard.check_tool('get_prediction',{**arguments,'date':another_day['date']},allowed)['snapshot_id']==another_day['snapshot_id']
    same_snapshot_other_model = {**a, 'prediction_id':'other-model-test-prediction', 'model_sha256':'other-model-test-checksum'}
    with pytest.raises(ValueError,match='Ambiguous conversation context'):
        guard.check_tool('get_prediction',{**arguments,'date':a['date'],'snapshot_id':a['snapshot_id']},[a,same_snapshot_other_model])
    assert allowed == before and arguments == {'drive_id':a['drive_id']}


async def test_repeated_historical_selections_do_not_create_ambiguity(database):
    a = selected(database)[:1]
    last = FakeStream([([],reply(tool_use('p','get_prediction',drive_id=a[0]['drive_id']))),
                       (['resolved'],reply(text('resolved')))])
    async with server(database,[FakeStream(),FakeStream(),last]) as (client,_):
        chat = await create(client)
        for refs in (a,a,[]):
            result = await terminal(client,(await submit(client,chat,context=refs)).json()['id'])
        assert result['status']=='completed' and result['sources'][0]['prediction_id']==a[0]['prediction_id']
        assert not last.requests[1]['messages'][-1]['content'][0]['is_error']


def restore_normalized(text):
    value=json.loads(text)
    if value.pop('normalized_measurements',None)=='unavailable where omitted':
        for series in value['series']:
            for point in series['points']:
                point.setdefault('normalized',None)
    return value


async def mcp_history(database, context, attributes, days=30):
    from mcp import Client
    from drivepulse.mcp.server import build_server
    async with Client(build_server(database[1])) as client:
        result = await client.call_tool('get_smart_history', {'drive_id': context['drive_id'],
            'date':context['date'], 'snapshot_id':context['snapshot_id'], 'attributes':attributes,'days':days})
    return '\n'.join(c.text for c in result.content if hasattr(c,'text')), bool(result.is_error)


@pytest.mark.parametrize('attributes', [[5,197,198], [5,9,194,197,198]])
async def test_actual_mcp_telemetry_compaction_and_default_chat_budget(database, attributes):
    from drivepulse.chat.api.tool_results import compact_json
    contexts=selected(database)
    measurements=[]
    for c in contexts:
        original,error=await mcp_history(database,c,attributes)
        assert not error
        whitespace_only=compact_json(original)
        assert json.loads(whitespace_only)==json.loads(original)
        compact=compact_json(original,'get_smart_history')
        assert restore_normalized(compact)==json.loads(original)
        assert len(json.loads(compact)['series'])==len(attributes)
        measurements.append({'attributes':len(attributes),'before':len(original.encode()),'compact_only':len(whitespace_only.encode()),'after':len(compact.encode())})
        assert len(original.encode())>8192 and len(compact.encode())<=8192,measurements
    print('ACTUAL_MCP_PAYLOAD_BYTES',json.dumps(measurements))
    # Two selected drives; no drive-count cap is added. Both ordinary requests fit
    # the configured per-result and cumulative evidence limits after compaction.
    fake=FakeStream([([],reply(*[tool_use('t'+str(i),'get_smart_history',drive_id=c['drive_id'],attributes=attributes,days=30)
                                 for i,c in enumerate(contexts)])), (['Compared'],reply(text('Compared')))])
    async with server(database,[fake]) as (client,service):
        a=(await submit(client,await create(client),context=contexts)).json()['id']
        done=await terminal(client,a)
        assert done['status']=='completed',done
        delivered=fake.requests[1]['messages'][-1]['content']
        for i,item in enumerate(delivered):
            assert not item['is_error']
            original,_=await mcp_history(database,contexts[i],attributes)
            assert restore_normalized(item['content'])==json.loads(original)
            assert done['sources'][i]['prediction_id']==contexts[i]['prediction_id']
            assert done['sources'][i]['snapshot_id']==contexts[i]['snapshot_id']
        assert sum(t['bytes'] for t in service.store.attempt(UUID(a))['trace'])<=Limits().evidence


async def test_compaction_preserves_exported_zeroes_missing_days_and_identity(database):
    from drivepulse.chat.api.tool_results import compact_json
    with connect(database[0]) as c:
        drive=c.execute("""SELECT drive_id FROM telemetry WHERE observation_scope='visible'
            GROUP BY drive_id HAVING count(*)<30 AND bool_or((record->>'smart_199_raw')::bigint=0)
            ORDER BY count(*),drive_id LIMIT 1""").fetchone()['drive_id']
    p=database[1].repository.prediction(drive,'2026-05-15',source_id=DATASET_ID,stream_id=database[1].stream_id)['prediction']
    ctx={'drive_id':drive,'date':'2026-05-15','snapshot_id':p['snapshot_id']}
    original,error=await mcp_history(database,ctx,[5,199,194])
    assert not error
    compacted=compact_json(original,'get_smart_history')
    value=json.loads(compacted)
    assert restore_normalized(compacted)==json.loads(original)
    assert value['prediction_id']==p['prediction_id'] and value['snapshot_id']==p['snapshot_id']
    points=[p for s in value['series'] for p in s['points']]
    assert any(p['raw']==0 for p in points)
    expected={r['record']['date'] for r in database[1].repository.telemetry(drive,source_id=DATASET_ID,through_date='2026-05-15',days=30)}
    assert len(expected)<30
    assert all({p['date'] for p in s['points']}==expected for s in value['series'])
    assert all('vendor encoding' in s['name'] for s in value['series'])
    # No recursive NULL stripping, rounding or large integer coercion.
    example={'raw':None,'normalized':None,'threshold_crossing':None,'suppressed_by_cooldown':None,
             'zero':0,'precise':0.12345678901234568,'counter':2**63-1}
    assert json.loads(compact_json(json.dumps(example,indent=2)))==example


async def test_oversize_is_recoverable_and_rejected_evidence_has_no_citations(database):
    c=selected(database)[0]
    large=[3,4,5,9,12,192,193,194,197,198]
    original,_=await mcp_history(database,c,large)
    from drivepulse.chat.api.tool_results import compact_json
    assert len(compact_json(original,'get_smart_history').encode())>Limits(tool_bytes=8192).tool_bytes
    fake=FakeStream([([],reply(tool_use('large','get_smart_history',drive_id=c['drive_id'],attributes=large,days=30))),
                     ([],reply(tool_use('small','get_smart_history',drive_id=c['drive_id'],attributes=[5,197,198],days=30))),
                     (['Reduced request succeeded'],reply(text('Reduced request succeeded')))])
    async with server(database,[fake],Limits(tool_bytes=8192)) as (client,service):
        a=(await submit(client,await create(client),context=[c])).json()['id']
        done=await terminal(client,a)
        assert done['status']=='completed',done
        rejected=fake.requests[1]['messages'][-1]['content'][0]
        assert rejected['is_error'] and len(rejected['content'].encode())<512
        assert json.loads(rejected['content'])['error']=='tool_result_too_large'
        assert 'fewer SMART attributes' in rejected['content']
        accepted=fake.requests[2]['messages'][-1]['content'][0]
        assert not accepted['is_error'] and len(accepted['content'].encode())<=8192
        assert len(done['sources'])==1
        events=service.store.events(UUID(a),0)
        assert sum(e['kind']=='citation' for e in events)==1
        trace=service.store.attempt(UUID(a))['trace']
        assert trace[0]['rejection']=='tool_result_too_large' and trace[0]['is_error']
        assert trace[0]['compact_bytes']>8192 and trace[0]['bytes']<512
        assert 'result' not in trace[0] and 'series' not in json.dumps(trace)


async def test_repeated_oversize_retries_stop_at_existing_tool_limit(database):
    c=selected(database)[0];large=[3,4,5,9,12,192,193,194,197,198]
    fake=FakeStream([([],reply(tool_use(str(i),'get_smart_history',drive_id=c['drive_id'],attributes=large,days=30))) for i in range(4)])
    async with server(database,[fake],Limits(tool_calls=2,tool_bytes=8192)) as (client,service):
        a=(await submit(client,await create(client),context=[c])).json()['id']
        done=await terminal(client,a)
        assert done['status']=='incomplete' and done['stop_reason']=='max_tool_calls' and done['text'].strip()
        assert done['sources']==[] and len(fake.requests)==4
        trace=service.store.attempt(UUID(a))['trace']
        assert len(trace)==2 and all(t['bytes']<512 and t['rejection']=='tool_result_too_large' for t in trace)


async def test_overall_evidence_exhaustion_is_not_an_individual_oversize_error(database):
    c=selected(database)[0]
    fake=FakeStream([([],reply(tool_use('history','get_smart_history',drive_id=c['drive_id'],attributes=[5,197,198],days=30)))])
    async with server(database,[fake],Limits(evidence=1000)) as (client,_):
        a=(await submit(client,await create(client),context=[c])).json()['id']
        done=await terminal(client,a)
        assert done['status']=='incomplete' and done['stop_reason']=='evidence_limit'
        assert done['sources']==[] and len(fake.requests)==1


async def test_non_json_mcp_errors_stay_readable_and_marked_as_errors(database):
    c=selected(database)[0]
    original,error=await mcp_history(database,c,[])
    assert error
    fake=FakeStream([([],reply(tool_use('bad','get_smart_history',drive_id=c['drive_id'],attributes=[],days=30))),
                     (['Invalid attributes'],reply(text('Invalid attributes')))])
    async with server(database,[fake]) as (client,_):
        a=(await submit(client,await create(client),context=[c])).json()['id']
        done=await terminal(client,a)
        result=fake.requests[1]['messages'][-1]['content'][0]
        assert result['is_error'] and result['content']==original
        assert done['status']=='completed' and done['sources']==[]


def test_oversize_guidance_is_tool_specific():
    from drivepulse.chat.api.tool_results import oversize_error
    for name,expected in [('search_knowledge','top_k'),('get_smart_history','available window'),('explain_prediction','top_n')]:
        value=json.loads(oversize_error(name))
        assert value['retryable'] and expected in value['message']
        assert len(oversize_error(name).encode())<512


def test_versioned_retrieval_setup_paths_and_immutable_invalid_indexes(database,tmp_path,monkeypatch):
    from pathlib import Path
    from psycopg.types.json import Jsonb
    from drivepulse.chat.api.__main__ import load_knowledge
    from drivepulse.knowledge.embedding import Embedder
    from drivepulse.knowledge.index import ingest,INDEX_VERSION
    from drivepulse.knowledge.corpus import digest
    model=Path(os.environ['DRIVEPULSE_TEST_EMBEDDING_DIR']).resolve()
    directory=tmp_path/'backend';directory.mkdir()
    worker=Embedder(model)
    try: ingest(Path(__file__).resolve().parents[2]/'knowledge',database[0],worker,index_id='setup-test')
    finally: worker.close()
    monkeypatch.chdir(directory)
    relative_model=os.path.relpath(model,directory)
    index=load_knowledge(database[0],'setup-test',relative_model)
    try:
        assert index.url==database[0] and index.configuration['index_version']==INDEX_VERSION
        assert index.resolve('toshiba-mg07-manual-r02:model-table')['source']['hardware']
        config = dict(index.configuration,index_version='v1')
    finally: index.embedder.close()
    with connect(database[0]) as conn:
        conn.execute("INSERT INTO knowledge_indexes VALUES ('old',%s,%s,41)",(Jsonb(config),digest(config)))
    with pytest.raises(SystemExit,match='Unsupported knowledge index version'):
        load_knowledge(database[0],'old',relative_model)
    with pytest.raises(SystemExit,match='Knowledge index not prepared'):
        load_knowledge(database[0],'not-created',relative_model)
    with connect(database[0]) as conn:
        assert conn.execute("SELECT record FROM knowledge_indexes WHERE index_id='old'").fetchone()['record']==config
        assert conn.execute("SELECT count(*) AS n FROM knowledge_indexes WHERE index_id='not-created'").fetchone()['n']==0


async def test_synthetic_typed_mcp_nulls_and_available_normalized_values_remain_explicit():
    """Protocol fixture only: do not invent NULLs in the fully populated raw export."""
    from mcp import Client
    from drivepulse.mcp.backends import SampleBackend
    from drivepulse.mcp.server import build_server
    from drivepulse.mcp.schemas import SmartHistory, SmartSeries, SmartPoint
    from drivepulse.chat.api.tool_results import compact_json
    class SyntheticBackend(SampleBackend):
        def smart_history(self,drive_id,attributes,days,date=None,snapshot_id=None):
            return SmartHistory(found=True,drive_id=drive_id,source='Synthetic protocol fixture, not observed HDD telemetry',
                source_kind='synthetic_unit_fixture',snapshot_id='synthetic-snapshot',prediction_id='synthetic-prediction',
                series=[SmartSeries(attribute_id=5,name='SMART 5 raw (vendor encoding)',points=[
                    SmartPoint(date='2026-05-01',raw=None),SmartPoint(date='2026-05-02',raw=0,normalized=100.0),
                    SmartPoint(date='2026-05-04',raw=0.12345678901234568),
                    SmartPoint(date='2026-05-05',raw=2**63-1)])])
    async with Client(build_server(SyntheticBackend())) as client:
        response=await client.call_tool('get_smart_history',{'drive_id':'SYNTHETIC-COMPACTION','attributes':[5],'days':5})
    original='\n'.join(c.text for c in response.content if hasattr(c,'text'))
    compact=compact_json(original,'get_smart_history')
    assert restore_normalized(compact)==json.loads(original)
    value=json.loads(compact)
    points=value['series'][0]['points']
    assert 'raw' in points[0] and points[0]['raw'] is None
    assert points[1]['raw']==0 and points[1]['normalized']==100.0
    assert points[2]['raw']==0.12345678901234568
    assert [p['date'] for p in points]==['2026-05-01','2026-05-02','2026-05-04','2026-05-05']
    assert points[3]['raw']==2**63-1 and type(points[3]['raw']) is int
    assert value['prediction_id']=='synthetic-prediction' and value['snapshot_id']=='synthetic-snapshot'


async def test_four_drive_requests_remain_available_with_a_bounded_window(database):
    with connect(database[0]) as c:
        rows=c.execute('SELECT record FROM predictions ORDER BY prediction_id LIMIT 4').fetchall()
    contexts=[{'dataset_id':DATASET_ID,'drive_id':r['record']['drive_id'],'date':'2026-05-15',
               'prediction_id':r['record']['prediction_id'],'snapshot_id':r['record']['snapshot_id']} for r in rows]
    fake=FakeStream([([],reply(*[tool_use(str(i),'get_smart_history',drive_id=c['drive_id'],attributes=[5,9,194,197,198],days=7)
                                 for i,c in enumerate(contexts)])), (['Four drives'],reply(text('Four drives')))])
    async with server(database,[fake]) as (client,_):
        a=(await submit(client,await create(client),context=contexts)).json()['id']
        done=await terminal(client,a)
        assert done['status']=='completed' and len(done['sources'])==4,done
        assert all(not result['is_error'] for result in fake.requests[1]['messages'][-1]['content'])


async def test_rejection_metadata_survives_explicit_stop(database):
    c=selected(database)[0];large=[3,4,5,9,12,192,193,194,197,198]
    fake=FakeStream([([],reply(tool_use('large','get_smart_history',drive_id=c['drive_id'],attributes=large,days=30))),
                     ([],reply(text('not completed')))])
    original=fake.generate
    async def generate(request,emit):
        if fake.requests:fake.block=True
        return await original(request,emit)
    fake.generate=generate
    async with server(database,[fake],Limits(tool_bytes=8192)) as (client,service):
        a=(await submit(client,await create(client),context=[c])).json()['id']
        for _ in range(200):
            if len(fake.requests)==2:break
            await asyncio.sleep(.02)
        assert len(fake.requests)==2
        await client.post(f'/attempts/{a}/stop')
        row=service.store.attempt(UUID(a))
        assert row['status']=='stopped' and row['sources']==[]
        assert row['trace'][0]['rejection']=='tool_result_too_large' and row['trace'][0]['bytes']<512


@pytest.fixture(scope='module')
def comparison_evidence(database, tmp_path_factory):
    """Prepare stored SHAP explicitly, never during a chat read; isolated test DB."""
    from pathlib import Path
    from drivepulse.prediction.explanations import prepare
    from drivepulse.knowledge.embedding import Embedder
    from drivepulse.knowledge.index import KnowledgeIndex, ingest
    from drivepulse.knowledge.backend import RetrievalBackend
    assert prepare(database[0])['verified_explanations'] == 266
    worker = Embedder(Path(os.environ['DRIVEPULSE_TEST_EMBEDDING_DIR']))
    try:
        path = database[0]
        ingest(Path(__file__).resolve().parents[2] / 'knowledge', path, worker, index_id='comparison')
        index = KnowledgeIndex(path, worker, index_id='comparison')
        yield RetrievalBackend(database[1], index), index
    finally:
        worker.close()


# Stable application IDs from the all-266-drive sizing run. No scratch-file dependency.
COMPARISON_DRIVES = {
    'high': ['471b8cad7b2e460038e0d1fb6b1385917914777bdca19aef7107daa95eefc976',
             'd0eeb0a07ca263a594d3e5d8fc7f408fc8223a402f1c105d4609f3e1537c25cc'],
    'gapped': ['db2d42aeded46d9668e1f571de6080ce410f483b6951cf2bd30d4da9ef754ed4',
               '2c6a04bdf287e12677e4f0c9e1f2f363704d569fe3c118aabe8798deb3266ac2'],
}


@pytest.mark.parametrize('pair', ['high', 'gapped'])
@pytest.mark.parametrize('top_n', [5, 15])
async def test_complete_comparison_through_http_mcp_and_stored_evidence(database, comparison_evidence, pair, top_n):
    from mcp import Client
    from drivepulse.chat.agent import _call_tool
    from drivepulse.chat.api.tool_results import compact_json
    from drivepulse.mcp.server import build_server
    from drivepulse.prediction.demo import RAW_NAMES
    backend, index = comparison_evidence
    attrs = [int(name.split('_')[1]) for name in RAW_NAMES]
    contexts, hardware = [], set()
    for drive in COMPARISON_DRIVES[pair]:
        p = backend._stored(drive)['prediction']
        contexts.append({'dataset_id': DATASET_ID, 'drive_id': drive, 'date': '2026-05-15',
                         'prediction_id': p['prediction_id'], 'snapshot_id': p['snapshot_id']})
        hardware.add(backend.drive_evidence(drive, '2026-05-15').drive_metadata['model'])
    first, second = [], []
    include_metadata = pair == 'high' and top_n == 15
    for i, c in enumerate(contexts):
        args = {k: c[k] for k in ('drive_id', 'date', 'snapshot_id')}
        if include_metadata:
            first.append(tool_use(f'm{i}', 'get_drive_evidence', **args))
        first.extend([tool_use(f'p{i}', 'get_prediction', **args),
                      tool_use(f's{i}', 'explain_prediction', **args, top_n=top_n)])
        second.extend([tool_use(f'h{i}a', 'get_smart_history', **args, attributes=attrs[:10], days=30),
                       tool_use(f'h{i}b', 'get_smart_history', **args, attributes=attrs[10:], days=30)])
    second.extend(tool_use(f'd{i}', 'search_knowledge', query='operating temperature workload SMART attributes',
                           top_k=3, drive_model=h) for i, h in enumerate(sorted(hardware)))
    prior_text = 'Previously discussed general context. ' * 400
    prior = FakeStream([([prior_text], reply(text(prior_text), tokens=(30, 2000)))])
    fake = FakeStream([([], reply(*first, tokens=(100, 120))),
                       ([], reply(*second, tokens=(200, 130))),
                       (['Comparison complete (scripted).'], reply(text('Comparison complete (scripted).'), tokens=(300, 400)))])
    providers = iter([prior, fake])
    service = ChatService(database[0], backend, lambda: next(providers), EvidenceContext(backend, index), effort='high')
    app = create_app(service)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://localhost') as client:
            chat = await create(client)
            old = (await submit(client, chat, 'A general question')).json()['id']
            assert (await terminal(client, old))['status'] == 'completed'
            a = (await submit(client, chat, 'Compare all measurements, predictions and explanations.', contexts)).json()['id']
            done = await terminal(client, a)
            assert done['status'] == 'completed', done
            assert [r['max_tokens'] for r in fake.requests] == [8000, 7880, 7750]
            assert all(r['output_config']['effort'] == 'high' for r in fake.requests)
            assert done['usage'] == {'input_tokens': 600, 'output_tokens': 650, 'model_calls': 3, 'partial': False}
            trace = service.store.attempt(UUID(a))['trace']
            assert len(trace) == 8 + len(hardware) + (2 if include_metadata else 0) <= Limits().tool_calls
            assert all(not t['is_error'] for t in trace)
            delivered = [item for r in fake.requests for message in r['messages'] if message['role'] == 'user'
                         and isinstance(message['content'], list) for item in message['content'] if item['type'] == 'tool_result']
            # Requests contain repeated earlier context; count each tool result exactly once.
            by_id = {item['tool_use_id']: item for item in delivered}
            assert len(by_id) == len(trace)
            sizes = [len(item['content'].encode('utf-8')) for item in by_id.values()]
            assert max(sizes) <= Limits().tool_bytes
            assert sum(sizes) == sum(t['bytes'] for t in trace) <= Limits().evidence
            estimates = [service.limits.check(r['messages'], r['tools'], r['system']) for r in fake.requests]
            assert max(estimates) <= Limits().context - Limits().output
            service.limits.check(fake.requests[0]['messages'], fake.requests[0]['tools'], fake.requests[0]['system'], preflight=True)
            from drivepulse.chat.api.budgets import serialized
            assert prior_text in json.dumps(fake.requests[-1]['messages'], default=serialized)
            assert [len(attrs[:10]), len(attrs[10:])] == [10, 6]  # the model finds these IDs in available_attribute_ids
            tool_args = {b.id: (b.name, b.input) for b in first + second}
            actual = {c['drive_id']: {} for c in contexts}
            async with Client(build_server(backend)) as mcp:
                for key, item in by_id.items():
                    name, arguments = tool_args[key]
                    raw = await _call_tool(mcp, name, arguments)
                    assert not raw.is_error and compact_json(raw.result, name) == item['content']
                    value = json.loads(item['content'])
                    if name == 'search_knowledge':
                        assert 1 <= len(value['results']) <= 3
                        assert all(arguments['drive_model'] in p['hardware'] for p in value['results'])
                        continue
                    c = next(c for c in contexts if c['drive_id'] == value['drive_id'])
                    assert value['prediction_id'] == c['prediction_id'] and value['snapshot_id'] == c['snapshot_id']
                    if name == 'explain_prediction':
                        assert value['returned_feature_count'] == top_n and value['feature_count'] == 79
                        assert value['output_scale'] == 'raw_log_odds'
                    if name == 'get_smart_history':
                        assert restore_normalized(item['content']) == json.loads(raw.result)
                        assert value['available_attribute_ids'] == sorted(attrs)
                        for series in value['series']:
                            attribute = series['attribute_id']
                            assert attribute not in actual[c['drive_id']]
                            assert 'vendor encoding' in series['name']
                            actual[c['drive_id']][attribute] = series['points']
            for c in contexts:
                rows = backend.repository.telemetry(c['drive_id'], source_id=DATASET_ID, through_date=c['date'], days=30)
                assert set(actual[c['drive_id']]) == set(attrs)
                assert len(rows) == (30 if pair == 'high' else (4 if c == contexts[0] else 5))
                for attr, points in actual[c['drive_id']].items():
                    assert [(p['date'], p['raw']) for p in points] == [(r['record']['date'], r['record'][f'smart_{attr}_raw']) for r in rows]
                    assert len({p['date'] for p in points}) == len(points)
                    assert all('2026-04-16' <= p['date'] <= '2026-05-15' and type(p['raw']) is int for p in points)
            assert any(p['raw'] == 0 for drive in actual.values() for points in drive.values() for p in points)
            for source in done['sources']:
                if source['kind'] == 'document':
                    resolved = index.resolve(source['chunk_id'])
                    assert source['excerpt'] == resolved['text']
                    assert source['document_sha256'] == resolved['source']['document_sha256']
                else:
                    c = next(c for c in contexts if c['drive_id'] == source['drive_id'])
                    assert source['prediction_id'] == c['prediction_id'] and source['snapshot_id'] == c['snapshot_id']
            messages = (await client.get('/conversations/' + chat)).json()['messages']
            assert messages[0]['context'] == [] and messages[0]['attempts'][0]['text'] == prior_text
            assert len(messages[1]['context']) == 2
            events = (await client.get(f'/attempts/{a}/events')).text
            assert 'event: citation' in events and 'event: terminal' in events
            print('COMPLETE_COMPARISON', json.dumps({'pair': pair, 'top_n': top_n, 'calls': len(trace),
                'metadata_calls': 2 if include_metadata else 0, 'largest_bytes': max(sizes), 'evidence_bytes': sum(sizes), 'context_estimate_with_history': max(estimates)}))


def test_budget_reserves_boundaries_and_configured_overrides():
    from drivepulse.chat.api.budgets import BudgetExceeded
    limits = Limits()
    assert vars(limits) == dict(context=128000, evidence=65536, output=8000, tool_calls=12,
                              tool_bytes=12288, output_bytes=32768, seconds=180)
    messages = [{'role': 'user', 'content': ''}]
    overhead = limits.check(messages, [], '', preflight=True)
    for preflight, ceiling in [(True, 54464), (False, 120000)]:
        messages[0]['content'] = 'x' * (ceiling - overhead)
        assert limits.check(messages, [], '', preflight=preflight) == ceiling
        messages[0]['content'] += 'x'
        with pytest.raises(BudgetExceeded, match='context_limit'):
            limits.check(messages, [], '', preflight=preflight)
    with pytest.raises(ValueError, match='reserves'):
        Limits(context=73536)
    with pytest.raises(ValueError, match='positive'):
        Limits(tool_calls=0)


async def test_default_history_overflow_rejected_before_provider_and_preserves_history(database):
    fakes = [FakeStream([(['h' * 20000], reply(text('h' * 20000)))]) for _ in range(4)]
    async with server(database, fakes) as (client, _):
        chat, accepted, rejected = await create(client), 0, None
        # Prompt/tool definitions consume context too. Fill the real default budget
        # instead of assuming that exactly three large answers must fit.
        for _ in fakes:
            a = await submit(client, chat)
            if a.status_code == 413:
                rejected = a
                break
            assert a.status_code == 202, a.text
            assert (await terminal(client, a.json()['id']))['status'] == 'completed'
            accepted += 1
        assert rejected is not None and rejected.json()['error']['code'] == 'context_limit'
        assert 1 <= accepted < len(fakes)
        assert sum(len(f.requests) for f in fakes) == accepted
        assert not fakes[accepted].requests  # Rejection happened before a provider call.
        messages = (await client.get('/conversations/' + chat)).json()['messages']
        assert len(messages) == accepted and all(m['attempts'][0]['text'] == 'h' * 20000 for m in messages)


@pytest.mark.parametrize('repeat', [False, True])
async def test_default_oversize_document_recovery_or_bounded_exhaustion(database, comparison_evidence, repeat):
    from drivepulse.knowledge.backend import RetrievalBackend
    from drivepulse.mcp.schemas import KnowledgeSearchResult, Passage
    base, index = comparison_evidence
    class SyntheticOversize(RetrievalBackend):
        def search_knowledge(self, query, top_k, drive_model=None):
            if query == 'synthetic oversize protocol fixture':
                return KnowledgeSearchResult(query=query, no_relevant_results=False, results=[
                    Passage(source_id='synthetic-not-application-evidence', title='Explicit synthetic size fixture',
                            passage='x' * (Limits().tool_bytes + 1), score=0)])
            return super().search_knowledge(query, top_k, drive_model)
    large = lambda i: ([], reply(tool_use(str(i), 'search_knowledge', query='synthetic oversize protocol fixture')))
    turns = [large(i) for i in range(14)] if repeat else [large(0),
        ([], reply(tool_use('small', 'search_knowledge', query='What do SHAP contributions explain?', top_k=1))),
        (['Smaller request succeeded (scripted).'], reply(text('Smaller request succeeded (scripted).')))]
    fake = FakeStream(turns)
    backend = SyntheticOversize(base.evidence_backend, index)
    service = ChatService(database[0], backend, lambda: fake, EvidenceContext(backend, index))
    app = create_app(service)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://localhost') as client:
            a = (await submit(client, await create(client))).json()['id']
            done = await terminal(client, a)
            trace = service.store.attempt(UUID(a))['trace']
            rejected = [t for t in trace if t.get('rejection')]
            assert len(rejected) == (12 if repeat else 1)
            assert all(t['compact_bytes'] > Limits().tool_bytes and t['bytes'] < 512 for t in rejected)
            assert sum(t['bytes'] for t in trace) <= Limits().evidence
            assert all('result' not in t for t in trace)
            assert 'synthetic-not-application-evidence' not in json.dumps(done['sources'])
            if repeat:
                assert done['status'] == 'incomplete' and done['stop_reason'] == 'max_tool_calls'
                assert done['text'].strip() and not done['sources'] and len(fake.requests) == 14
            else:
                assert done['status'] == 'completed' and done['sources'] and len(fake.requests) == 3
                assert all(s['kind'] == 'document' and index.resolve(s['chunk_id']) for s in done['sources'])


async def test_actual_midloop_context_exhaustion_preserves_partial_evidence(database):
    c = selected(database)[0]
    draft = 'Explicitly scripted context expansion. ' * 450
    fake = FakeStream([([draft], reply(text(draft), tool_use('p', 'get_prediction', drive_id=c['drive_id']), tokens=(30, 500)))])
    async with server(database, [fake], Limits(context=40000, evidence=6000, output=2000)) as (client, service):
        from drivepulse.chat.api.context import Selection
        from drivepulse.chat.api.store import user_turn
        from drivepulse.chat.prompts import SYSTEM_PROMPT
        validated=service.evidence.validate([Selection(**c)])
        overhead=service.limits.check([user_turn('General question',validated)],service.tools,SYSTEM_PROMPT,preflight=True)
        # Fill the actual request budget: new legitimate tools must not turn this
        # mid-loop exhaustion fixture into a pre-submission rejection.
        service.limits=Limits(context=overhead+6000+2000,evidence=6000,output=2000)
        a = (await submit(client, await create(client), context=[c])).json()['id']
        done = await terminal(client, a)
        assert done['status'] == 'incomplete' and done['stop_reason'] == 'context_limit'
        assert done['text'] == '' and done['sources'][0]['prediction_id'] == c['prediction_id']  # tool-turn narration is not a final answer
        assert len(fake.requests) == 1 and done['usage']['output_tokens'] == 500


async def test_aggregate_evidence_exhaustion_preserves_already_delivered_evidence(database):
    c = selected(database)[0]
    fake = FakeStream([(['draft'], reply(text('draft'), tool_use('p1', 'get_prediction', drive_id=c['drive_id']))),
                       ([], reply(tool_use('p2', 'get_prediction', drive_id=c['drive_id'])))])
    async with server(database, [fake], Limits(evidence=4000)) as (client, _):
        a = (await submit(client, await create(client), context=[c])).json()['id']
        done = await terminal(client, a)
        assert done['status'] == 'incomplete' and done['stop_reason'] == 'evidence_limit'
        assert done['text'] == '' and len(done['sources']) == 1  # retrieved evidence and usage remain intact
        assert done['sources'][0]['prediction_id'] == c['prediction_id'] and len(fake.requests) == 2


@pytest.mark.parametrize('invalid', [False, True])
def test_cli_budget_overrides_are_applied_and_validated(monkeypatch, invalid):
    from drivepulse.chat.api import __main__ as cli
    import drivepulse.mcp.postgres
    import uvicorn
    for key in ['DRIVEPULSE_DATABASE_URL', 'DRIVEPULSE_SOURCE_ID', 'DRIVEPULSE_DEMO_DATE', 'DRIVEPULSE_ALERT_STREAM_ID', 'ANTHROPIC_API_KEY']:
        monkeypatch.setenv(key, 'fake')
    monkeypatch.delenv('DRIVEPULSE_KNOWLEDGE_INDEX', raising=False)
    monkeypatch.delenv('DRIVEPULSE_KNOWLEDGE_INDEX_ID', raising=False)
    expected = dict(context=12000 if invalid else 64000, evidence=8192, output=4000, tool_calls=2,
                    tool_bytes=4096, output_bytes=8192, seconds=10.5)
    for key, value in expected.items():
        monkeypatch.setenv('DRIVEPULSE_CHAT_' + key.upper(), str(value))
    monkeypatch.setattr(drivepulse.mcp.postgres, 'PostgresBackend', lambda *a, **kw: object())
    captured = []
    monkeypatch.setattr(cli, 'create_app', lambda service, **kw: captured.append(service) or object())
    monkeypatch.setattr(uvicorn, 'run', lambda *a, **kw: None)
    if invalid:
        with pytest.raises(ValueError, match='reserves'): cli.main()
        assert captured == []
    else:
        cli.main()
        assert vars(captured[0].limits) == expected


async def test_tool_narration_is_removed_from_saved_answer_and_replay(database):
    provider = FakeStream([
        (["Now I'll check the measurements."], reply(text("Now I'll check the measurements."), tool_use('lookup', 'get_model_performance'))),
        (['**Conclusion:** evidence reviewed.'], reply(text('**Conclusion:** evidence reviewed.'))),
    ])
    async with server(database, [provider]) as (c, _):
        chat = await create(c)
        result = await terminal(c, (await submit(c, chat)).json()['id'])
        assert result['status'] == 'completed'
        assert result['text'] == '**Conclusion:** evidence reviewed.'
        events = (await c.get(f"/attempts/{result['id']}/events")).text
        assert 'event: text_reset' in events
        saved = (await c.get('/conversations/'+chat)).json()
        assert saved['messages'][0]['attempts'][0]['text'] == result['text']


async def test_empty_stream_delta_does_not_hide_final_nonstreamed_text(database):
    provider = FakeStream([([''], reply(text('Final answer.')))])
    async with server(database, [provider]) as (c, _):
        result = await terminal(c, (await submit(c, await create(c))).json()['id'])
        assert result['status'] == 'completed'
        assert result['text'] == 'Final answer.'

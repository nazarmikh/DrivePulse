"""Bounded title generation through real HTTP, PostgreSQL and fake providers."""
import asyncio
import json
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from drivepulse.chat.api.budgets import BudgetExceeded
from drivepulse.chat.api.context import EvidenceContext
from drivepulse.chat.api.http import create_app
from drivepulse.chat.api.service import ChatService
from drivepulse.chat.api.store import ChatStore
from drivepulse.chat.api.titles import ChatTitles, SYSTEM, TitleUnavailable, read_title, title_request
from drivepulse.mcp.backends import SampleBackend
from drivepulse.storage.database import connect
from drivepulse.uploads.factory import uploaded_service
from drivepulse.uploads.storage import ReportStore
from fakes import reply, text


class Provider:
    def __init__(self, title='Temperature after the move', gate=None, answer_error=None):
        self.title = title
        self.gate = gate
        self.answer_error = answer_error
        self.started = asyncio.Event()
        self.requests = []

    async def generate(self, request, emit):
        self.requests.append(request)
        if request['system'] == SYSTEM:
            self.started.set()
            if self.gate:
                await self.gate.wait()
            if isinstance(self.title, Exception):
                raise self.title
            return reply(text(json.dumps({'title': self.title})), tokens=(210, 8))
        if self.answer_error:
            raise self.answer_error
        await emit('Saved answer')
        return reply(text('Saved answer'))

    async def close(self):
        pass


async def submitted(client, prefix, chat, question, context=None):
    result = await client.post(f'{prefix}/conversations/{chat}/messages', json={
        'request_id': str(uuid4()), 'text': question, 'context': context or []})
    assert result.status_code == 202
    return result.json()['id']


async def wait_for_row(client, url, field, expected):
    async with asyncio.timeout(8):
        while True:
            row = (await client.get(url)).json()
            if row[field] == expected:
                return row
            await asyncio.sleep(.025)


def test_title_prompt_is_bounded_and_excludes_report_evidence():
    context = [{'model': 'Example model', 'label': 'customer-private.json', 'serial': 'private'}] * 10
    request = title_request('claude-haiku-5-5', '熱' * 8192, 'uploads', context)
    payload = json.loads(request['messages'][0]['content'])
    assert len(payload['question'].encode()) == 600
    assert payload['selected_count'] == 10 and payload['models'] == ['Example model']
    assert 'tools' not in request and request['max_tokens'] == 128
    assert request['thinking'] == {'type': 'disabled'}
    assert request['output_config']['format']['schema']['required'] == ['title']
    assert 'private' not in request['messages'][0]['content']
    assert len(request['messages']) == 1


@pytest.mark.parametrize(('output', 'stop', 'reason'), [
    ('Here is what the report covers.\nPlease upload the report first.', 'end_turn', 'invalid_json'),
    ('', 'end_turn', 'invalid_json'),
    ('{"title": null}', 'end_turn', 'invalid_shape'),
    ('{"title": "Review", "explanation": "Extra text"}', 'end_turn', 'invalid_shape'),
    (json.dumps({'title': 'a' * 65}), 'end_turn', 'invalid_title'),
    (json.dumps({'title': 'Review\nreport'}), 'end_turn', 'invalid_title'),
    ('{"title": "**Review report**"}', 'end_turn', 'invalid_title'),
    ('{"title": "Review report"}', 'max_tokens', 'incomplete_response'),
])
def test_title_rejects_unusable_provider_outputs(output, stop, reason):
    with pytest.raises(TitleUnavailable, match=reason):
        read_title(reply(text(output), stop_reason=stop))


def test_title_normalizes_plain_title_inside_structured_output():
    response = reply(SimpleNamespace(type='thinking'), text(' {"title": "  “Review   HDD report”  "} '))
    assert read_title(response) == 'Review HDD report'


async def test_title_is_detached_and_persisted_in_both_modes(knowledge_database):
    gate = asyncio.Event()
    provider = Provider(gate=gate)
    backend = SampleBackend()
    titles = ChatTitles()
    research = ChatService(knowledge_database, backend, lambda: provider, EvidenceContext(backend), titles=titles)
    uploads = uploaded_service(knowledge_database, lambda: provider, titles=titles)
    app = create_app(research, upload_service=uploads)
    fixture = {'json_format_version':[1, 0], 'smartctl':{}, 'device':{'protocol':'ATA'},
               'model_name':'Example HDD', 'rotation_rate':7200, 'ata_smart_attributes':{'table':[{'id':194}]}}
    report = ReportStore(knowledge_database).import_report(json.dumps(fixture).encode(), label='private-name.json')['report']
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://localhost') as client:
            for prefix in ('', '/uploads'):
                gate.clear()
                provider.started.clear()
                chat = (await client.post(prefix+'/conversations', json={'title':'Temporary', 'auto_title':True})).json()['id']
                url = prefix+'/conversations/'+chat
                context = [{'report_id':report['report_id']}] if prefix else []
                attempt = await submitted(client, prefix, chat, 'Did the temperture change?', context)
                stream = (await asyncio.wait_for(client.get(f'{prefix}/attempts/{attempt}/events'), timeout=4)).text
                assert 'event: terminal' in stream and 'Saved answer' in stream
                await asyncio.wait_for(provider.started.wait(), timeout=4)
                assert (await client.get(url)).json()['title'] == 'Temporary'
                pending = next(c for c in (await client.get(prefix+'/conversations')).json() if c['id']==chat)
                assert pending['title_pending'] is True
                gate.set()
                row = await wait_for_row(client, url, 'title_state', 'generated')
                expected_title = provider.title if not prefix else '2 · ' + provider.title
                assert row['title'] == expected_title
                assert row['messages'][0]['attempts'][0]['usage']['model_calls'] == 1
                followed = await submitted(client, prefix, chat, 'A different question')
                await wait_for_row(client, f'{prefix}/attempts/{followed}', 'status', 'completed')
    requests = [r for r in provider.requests if r['system'] == SYSTEM]
    assert len(requests) == 2
    for request in requests:
        assert 'Did the temperture change?' in str(request['messages'])
        assert 'A different question' not in str(request['messages'])
        assert 'private-name.json' not in str(request['messages'])


@pytest.mark.parametrize('bad_title', ['one\ntwo', BudgetExceeded('spending_limit'), RuntimeError('provider unavailable')])
async def test_failed_title_preserves_answer_and_is_never_retried(knowledge_database, bad_title, caplog):
    provider = Provider(title=bad_title)
    backend = SampleBackend()
    service = ChatService(knowledge_database, backend, lambda: provider, EvidenceContext(backend), titles=ChatTitles())
    app = create_app(service)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://localhost') as client:
            chat = (await client.post('/conversations', json={'title':'Fallback title', 'auto_title':True})).json()['id']
            id_ = await submitted(client, '', chat, 'Can you help me with this drive?')
            row = await wait_for_row(client, '/conversations/'+chat, 'title_state', 'fallback')
            assert row['title'].endswith('HDD research question')
            assert 'chat_title_fallback workspace=research reason=' in caplog.text
            assert 'Can you help me' not in caplog.text
            assert row['messages'][0]['attempts'][0]['text'] == 'Saved answer'
            second = (await client.post(f'/attempts/{id_}/retry', json={'request_id':str(uuid4())})).json()['id']
            await wait_for_row(client, '/attempts/'+second, 'status', 'completed')
    assert sum(r['system'] == SYSTEM for r in provider.requests) == 1


async def test_vague_upload_gets_report_title_when_provider_fails(knowledge_database):
    provider = Provider(title='')
    uploads = uploaded_service(knowledge_database, lambda: provider, titles=ChatTitles())
    app = create_app(uploads)
    fixture = {'json_format_version':[1, 0], 'smartctl':{}, 'device':{'protocol':'ATA'},
               'model_name':'Example HDD', 'rotation_rate':7200, 'ata_smart_attributes':{'table':[{'id':194}]}}
    report = ReportStore(knowledge_database).import_report(json.dumps(fixture).encode(), label='private-name.json')['report']
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://localhost') as client:
            chat = (await client.post('/conversations', json={'title':'What is this about?', 'auto_title':True})).json()['id']
            await submitted(client, '', chat, 'What is this about?', [{'report_id':report['report_id']}])
            row = await wait_for_row(client, '/conversations/'+chat, 'title_state', 'fallback')
            assert row['title'] == 'Example HDD report'
            repeat = (await client.post('/conversations', json={'title':'What is this about?', 'auto_title':True})).json()['id']
            await submitted(client, '', repeat, 'What is this about?', [{'report_id':report['report_id']}])
            row = await wait_for_row(client, '/conversations/'+repeat, 'title_state', 'fallback')
            assert row['title'] == '2 · Example HDD report'
            assert (await client.get('/conversations/'+chat)).json()['title'] == 'Example HDD report'
    assert sum(r['system'] == SYSTEM for r in provider.requests) == 2


async def test_scripted_and_old_chats_skip_titles_and_recovery_clears_claim(knowledge_database):
    provider = Provider()
    backend = SampleBackend()
    store = ChatStore(knowledge_database)
    legacy = store.create('Existing title')
    interrupted = store.create('Provisional', auto_title=True)
    with connect(knowledge_database) as conn:
        conn.execute("UPDATE chat_conversations SET title_state='generating' WHERE id=%s", (interrupted['id'],))
    service = ChatService(knowledge_database, backend, lambda: provider, EvidenceContext(backend),
                          titles=ChatTitles(), provider_mode='scripted')
    app = create_app(service)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://localhost') as client:
            chat = (await client.post('/conversations', json={'title':'Scripted', 'auto_title':True})).json()['id']
            id_ = await submitted(client, '', chat, 'Question')
            await wait_for_row(client, '/attempts/'+id_, 'status', 'completed')
            assert store.read(chat)['title_state'] is None
            assert store.read(legacy['id'])['title'] == 'Existing title'
            assert store.read(interrupted['id'])['title_state'] == 'fallback'
    assert len(provider.requests) == 1 and provider.requests[0]['system'] != SYSTEM


async def test_title_slot_prioritizes_answers_and_bounds_timeout(monkeypatch):
    from drivepulse.chat.api import titles as module
    monkeypatch.setattr(module, 'TITLE_TIMEOUT', .1)
    engine = ChatTitles()
    provider = Provider(gate=asyncio.Event())
    request = title_request('claude-haiku-5-5', 'Question', 'research', [])
    async with engine.answering():
        with pytest.raises(TitleUnavailable, match='busy'):
            await engine.generate(lambda: provider, request)
    assert provider.requests == []
    running = asyncio.create_task(engine.generate(lambda: provider, request))
    await provider.started.wait()
    async with asyncio.timeout(1):
        async with engine.answering():
            assert engine.foreground == 1
    with pytest.raises(asyncio.TimeoutError):
        await running
    assert len(provider.requests) == 1 and not engine.title_slot.locked()

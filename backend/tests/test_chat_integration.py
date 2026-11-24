"""Scripted HTTP integration uses stored evidence and never constructs a live SDK."""
import json
import pytest
from test_chat_api import database, clean_chat, server, create, submit, terminal
from drivepulse.chat.api.scripted import ScriptedProvider


@pytest.fixture(autouse=True)
def no_real_provider(monkeypatch):
    from drivepulse.chat.api.provider import AnthropicProvider
    def forbidden(*args, **kwargs):
        pytest.fail('Scripted integration constructed a real provider')
    monkeypatch.setattr(AnthropicProvider, '__init__', forbidden)
    monkeypatch.delenv('ANTHROPIC_API_KEY', raising=False)


async def test_bounded_catalog_and_saved_sources(database, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail('Catalog retrieved substantive evidence')
    with monkeypatch.context() as patch:
        patch.setattr(database[1], 'failure_prediction', forbidden)
        patch.setattr(database[1], 'smart_history', forbidden)
        async with server(database, [], provider_mode='scripted') as (c, _):
            rows=[]; cursor=None
            while True:
                page=(await c.get('/drives',params={'limit':31, **({'cursor':cursor} if cursor else {})})).json()
                assert len(page['items'])<=31
                rows.extend(page['items']);cursor=page['next_cursor']
                if not cursor: break
            assert len(rows)==266 and len({r['drive_id'] for r in rows})==266
            assert sum(r['threshold_crossing'] is True for r in rows)==246
            ordered = lambda r: (0 if r['threshold_crossing'] is True else 1 if r['threshold_crossing'] is False else 2, r['serial'], r['drive_id'])
            assert rows == sorted(rows, key=ordered)
            first=(await c.get('/drives?limit=7')).json()
            assert (await c.get('/drives',params={'cursor':first['next_cursor'],'flagged':'false'})).status_code==422
            assert (await c.get('/drives?cursor=old-drive-id')).status_code==422
            assert (await c.get('/drives?cursor=%%%')).status_code==422
            for flag, count in [('true',246),('false',20)]:
                filtered=[]; token=None
                while True:
                    page=(await c.get('/drives',params={'flagged':flag,'limit':9,**({'cursor':token} if token else {})})).json()
                    filtered.extend(page['items']);token=page['next_cursor']
                    if not token:break
                assert len(filtered)==count and len({r['drive_id'] for r in filtered})==count
                assert filtered==sorted(filtered,key=ordered)
            assert [r['threshold_crossing'] for r in rows[:3]]==[True]*3
            assert all(r['date']=='2026-05-15' and r['prediction_id'] and r['snapshot_id'] for r in rows)
            assert (await c.get('/conversations')).json()==[]
            assert (await c.get('/drives?limit=51')).status_code==422
            assert len((await c.get('/drives?flagged=false&limit=50')).json()['items'])==20
    async with server(database, [ScriptedProvider()], provider_mode='scripted') as (c, _):
        selected=[{k:rows[0][k] for k in ('dataset_id','drive_id','date','prediction_id','snapshot_id')}]
        chat=await create(c)
        result=await terminal(c,(await submit(c,chat,context=selected)).json()['id'])
        assert result['status']=='completed' and 'Scripted test response' in result['text']
        assert result['usage']['input_tokens'] is None and result['usage']['output_tokens'] is None
        assert result['usage']['usage_kind']=='scripted_unavailable'
        assert len(result['sources'])==1
        source=await c.get(f"/attempts/{result['id']}/sources/0")
        assert source.status_code==200
        value=json.loads(source.json()['body'])
        assert value['prediction_id']==selected[0]['prediction_id']
        assert value['snapshot_id']==selected[0]['snapshot_id']
        assert (await c.get(f"/attempts/{result['id']}/sources/1")).status_code==404


@pytest.mark.parametrize('scenario,expected',[('normal','completed'),('incomplete','incomplete'),('fail-once','failed')])
async def test_profiles_are_operator_selected_and_retry_lineage(database,scenario,expected):
    from uuid import uuid4
    async with server(database,[ScriptedProvider(scenario),ScriptedProvider(scenario)],provider_mode='scripted') as (c,_):
        chat=await create(c)
        bad=await c.post(f'/conversations/{chat}/messages',json={'text':'Hi','request_id':str(uuid4()),'scenario':'normal','tools':[]})
        assert bad.status_code==422
        a=await terminal(c,(await submit(c,chat)).json()['id'])
        assert a['status']==expected and 'Scripted test response' in a['text']
        if scenario=='fail-once':
            retry=await c.post(f"/attempts/{a['id']}/retry",json={'request_id':str(uuid4())})
            b=await terminal(c,retry.json()['id'])
            assert b['status']=='completed' and b['parent_id']==a['id']
            assert len((await c.get('/conversations/'+chat)).json()['messages'])==1


async def test_scripted_browser_guard_rejects_live_server_before_generation(database):
    async with server(database,[]) as (c,_):
        response=await c.post('/conversations',json={},headers={'X-DrivePulse-Mode':'scripted','Origin':'http://localhost:3000'})
        assert response.status_code==409
        assert response.headers['access-control-allow-origin']=='http://localhost:3000'
        assert (await c.get('/conversations')).json()==[]

def test_missing_status_sorts_after_flags_and_uses_serial_order(database):
    from uuid import uuid4
    from drivepulse.storage.database import connect
    from drivepulse.mcp.postgres import PostgresBackend
    from drivepulse.chat.api.catalog import drive_summaries
    stream='ordering-test-'+uuid4().hex
    with connect(database[0]) as c:
        c.execute("INSERT INTO alert_streams(stream_id,source_id,configuration,state) VALUES (%s,%s,'{}',NULL)",(stream,database[1].source_id))
        # Copy two saved decisions into a test-only stream, leaving the other
        # statuses absent. No historical evidence record is edited or inferred.
        c.execute("""INSERT INTO alert_decisions(decision_id,prediction_id,stream_id,record)
            SELECT %s||flag,prediction_id,%s,record FROM
            (SELECT DISTINCT ON (record->>'threshold_crossing') prediction_id,record,
             record->>'threshold_crossing' AS flag FROM alert_decisions WHERE stream_id=%s
             ORDER BY record->>'threshold_crossing',prediction_id) saved""",(stream,stream,database[1].stream_id))
    backend=PostgresBackend(database[0],source_id=database[1].source_id,demo_date='2026-05-15',stream_id=stream)
    rows=[];cursor=None
    while True:
        page=drive_summaries(backend,limit=13,cursor=cursor);rows.extend(page['items']);cursor=page['next_cursor']
        if not cursor:break
    assert len(rows)==266 and len({r['drive_id'] for r in rows})==266
    assert rows[0]['threshold_crossing'] is True and rows[1]['threshold_crossing'] is False
    assert all(r['threshold_crossing'] is None for r in rows[2:])
    assert rows[2:]==sorted(rows[2:],key=lambda r:(r['serial'],r['drive_id']))


async def test_typed_sources_inspect_telemetry_and_notes_not_prediction(database):
    from test_chat_api import FakeStream, selected
    from fakes import reply, text, tool_use
    from drivepulse.chat.agent import ToolCall
    from drivepulse.chat.api.context import EvidenceContext
    from drivepulse.chat.api.catalog import inspect_source
    from drivepulse.chat.api.store import ChatError
    context = selected(database)[:1]
    drive = context[0]['drive_id']
    provider = FakeStream([
        ([], reply(tool_use('h', 'get_smart_history', drive_id=drive, attributes=[197], days=14),
                   tool_use('n', 'get_drive_evidence', drive_id=drive))),
        (['Stored evidence.'], reply(text('Stored evidence.'))),
    ])
    async with server(database, [provider]) as (c, _):
        chat = await create(c)
        result = await terminal(c, (await submit(c, chat, context=context)).json()['id'])
        assert result['status'] == 'completed'
        assert [s['tool'] for s in result['sources']] == ['get_smart_history', 'get_drive_evidence']
        history = (await c.get(f"/attempts/{result['id']}/sources/0")).json()
        assert 'SMART history' in history['title']
        body = json.loads(history['body'])
        assert [s['attribute_id'] for s in body['series']] == [197]
        assert all('2026-05-02' <= p['date'] <= '2026-05-15' for p in body['series'][0]['points'])
        assert 'uncalibrated_score' not in body
        notes = (await c.get(f"/attempts/{result['id']}/sources/1")).json()
        assert 'observed notes' in notes['title']
        assert 'observable_notes' in json.loads(notes['body'])
        old = dict(result['sources'][0]); old.pop('parameters')
        with pytest.raises(ChatError, match='original result cannot be reconstructed'):
            inspect_source(EvidenceContext(database[1]), old)
        forged = dict(result['sources'][0], snapshot_id='wrong-snapshot')
        with pytest.raises(ChatError): inspect_source(EvidenceContext(database[1]), forged)


def test_explanation_citation_retains_default_and_explicit_top_n():
    from drivepulse.chat.agent import ToolCall
    from drivepulse.chat.api.context import EvidenceContext
    for args, expected in [({}, 5), ({'top_n': 12}, 12)]:
        citations = EvidenceContext(None).citations(ToolCall('explain_prediction', args,
            json.dumps(dict(found=True, drive_id='d', prediction_id='p', snapshot_id='s'))))
        assert citations[0]['parameters'] == {'top_n': expected}

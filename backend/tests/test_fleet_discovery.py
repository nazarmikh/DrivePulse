"""Deterministic population searches and trusted follow-ups, without paid providers."""
import copy
import json
from uuid import uuid4

import pytest
from mcp import Client

from drivepulse.chat.agent import ToolCall
from drivepulse.chat.api.budgets import Limits
from drivepulse.chat.api.context import EvidenceContext
from drivepulse.chat.api.tool_results import compact_json
from drivepulse.mcp.backends import SampleBackend
from drivepulse.mcp.fleet import FAMILIES, FleetQuery, digest, discover, encode_cursor
from drivepulse.mcp.server import build_server
from drivepulse.storage.database import connect
from fakes import reply, text, tool_use
from test_chat_api import database, clean_chat, FakeStream, server, create, submit, terminal


def result(database, **query):
    return database[1].find_drives(**query)


@pytest.mark.parametrize('query', [
    {'drive_model':'MG09'}, {'days':0}, {'days':31}, {'days':True}, {'limit':6}, {'limit':False},
    {'flagged':'healthy'}, {'history':'healthy'}, {'order':'confidence'}, {'order':'change_desc'},
    {'smart_changes':[{'attribute_id':197,'direction':'rising'}]},
    {'smart_changes':[{'attribute_id':True}]}, {'smart_changes':[{'attribute_id':197}]*2},
    {'smart_changes':[{'attribute_id':a} for a in [5,197,198]]},
    {'smart_changes':[{'attribute_id':197}], 'days':1}, {'arbitrary_sql':'SELECT 1'},
])
def test_invalid_filters_are_explicit(query):
    with pytest.raises(ValueError): FleetQuery(**query)


def test_population_counts_ordering_and_family_specific_high_and_low_scores(database):
    high=result(database)
    assert high.available and high.population_count==high.matching_count==266
    assert [g.population_count for g in high.groups]==[150,116]
    assert sum(g.flagged_count for g in high.groups)==246
    assert sum(g.unflagged_count for g in high.groups)==20
    assert sum(g.unknown_flag_count for g in high.groups)==0
    assert sum(g.incomplete_history_count for g in high.groups)==38
    assert high.window_start=='2026-04-16' and high.window_end=='2026-05-15'
    assert [len(g.items) for g in high.groups]==[5,5]
    low=result(database,order='score_asc')
    with connect(database[0]) as conn:
        rows=conn.execute('''SELECT m.record->>'model' AS model,p.record AS p,m.record->>'serial_number' AS serial
            FROM predictions p JOIN feature_snapshots f USING(snapshot_id)
            JOIN source_snapshots ss USING(snapshot_id) JOIN dataset_drive_metadata m ON m.source_id=ss.source_id AND m.drive_id=f.drive_id
            WHERE ss.source_id=%s''',(database[1].source_id,)).fetchall()
    for response,sign in [(high,-1),(low,1)]:
        for group in response.groups:
            expected=sorted([r for r in rows if r['model']==group.drive_model],key=lambda r:(sign*r['p']['uncalibrated_score'],r['serial'],r['p']['drive_id'],r['p']['prediction_id']))[:5]
            assert [i.prediction_id for i in group.items]==[r['p']['prediction_id'] for r in expected]
            assert all(i.threshold is not None and i.serial and i.snapshot_id for i in group.items)


def test_pagination_has_no_duplicates_and_covers_exact_population(database):
    cursor=None;seen=[];missing=0;observed=0
    while True:
        response=result(database,cursor=cursor)
        assert response.matching_count==266
        for group in response.groups:
            for item in group.items:
                seen.append(item.prediction_id);missing+=item.missing_days;observed+=item.observed_days
        cursor=response.next_cursor
        if not cursor:break
    assert len(seen)==len(set(seen))==266
    assert observed==7779 and missing==201 # 261 warm-up rows are excluded


def test_filters_combine_and_counts_describe_all_matches_not_the_page(database):
    r=result(database,drive_model=FAMILIES[0],flagged='unflagged',history='complete',limit=1)
    assert len(r.groups)==1 and r.population_count==150
    group=r.groups[0]
    assert group.matching_count>len(group.items)==1 and group.unflagged_count==group.matching_count
    assert group.flagged_count==group.unknown_flag_count==group.incomplete_history_count==0
    assert all(not i.threshold_crossing and i.history_complete for i in group.items)
    assert result(database,flagged='unknown').matching_count==0


def test_net_changes_match_independent_boundary_sql_and_preserve_zeroes(database):
    response=result(database,smart_changes=[{'attribute_id':197,'direction':'increased'}],order='change_desc')
    assert response.matching_count>0
    with connect(database[0]) as conn:
        counts=conn.execute('''SELECT count(*) AS n FROM telemetry a JOIN telemetry b USING(source_id,drive_id)
            WHERE a.source_id=%s AND a.observation_date='2026-04-16' AND b.observation_date='2026-05-15'
            AND (b.record->>'smart_197_raw')::numeric > (a.record->>'smart_197_raw')::numeric''',(database[1].source_id,)).fetchone()['n']
    assert response.matching_count==counts
    for group in response.groups:
        assert [i.changes[0].delta for i in group.items]==sorted([i.changes[0].delta for i in group.items],reverse=True)
        for item in group.items:
            change=item.changes[0]
            assert change.delta==change.after-change.before>0
            assert type(change.before) in (int,float)
    unchanged=result(database,smart_changes=[{'attribute_id':198,'direction':'unchanged'}])
    assert any(i.changes[0].before==i.changes[0].after==0 for g in unchanged.groups for i in g.items)


def test_two_smart_filters_use_and_and_largest_payload_fits_tool_budget(database):
    r=result(database,smart_changes=[{'attribute_id':197,'direction':'increased'},{'attribute_id':198,'direction':'unchanged'}])
    assert all(i.changes[0].delta>0 and i.changes[1].delta==0 for g in r.groups for i in g.items)
    for family in [None,*FAMILIES]:
        r=result(database,drive_model=family,smart_changes=[{'attribute_id':197},{'attribute_id':198}])
        payload=compact_json(json.dumps(r.model_dump()),'find_drives')
        assert len(payload.encode())<=Limits().tool_bytes


def test_unknown_attributes_and_bad_cursors_do_not_silently_change_search(database):
    with pytest.raises(ValueError,match='unavailable'):result(database,smart_changes=[{'attribute_id':250}])
    r=result(database)
    for query in [{'cursor':'invalid'}, {'cursor':r.next_cursor,'order':'score_asc'},
                  {'cursor':r.next_cursor,'flagged':'unflagged'}, {'cursor':r.next_cursor,'limit':1},
                  {'cursor':encode_cursor([1,'wrong',{f:True for f in FAMILIES}])}]:
        with pytest.raises(ValueError,match='cursor'):result(database,**query)


async def test_mcp_contract_and_sample_unavailability_are_explicit(database):
    for backend in [database[1],SampleBackend()]:
        async with Client(build_server(backend)) as client:
            answer=await client.call_tool('find_drives',{'order':'score_asc','limit':1})
            assert not answer.is_error
            assert answer.structured_content['available']==(backend is database[1])
            changes=await client.call_tool('find_drives',{'smart_changes':[{'attribute_id':197,'direction':'increased'}],'order':'change_desc','limit':1})
            assert not changes.is_error
            if backend is database[1]:
                assert changes.structured_content['matching_count']>0
            bad=await client.call_tool('find_drives',{'order':'confidence'})
            assert bad.is_error
            for arguments in [{'days':True},{'limit':True},{'smart_changes':[{'attribute_id':True}]}]:
                assert (await client.call_tool('find_drives',arguments)).is_error


def citation_for(database,query=None):
    query=query or {'limit':1}
    value=result(database,**query)
    context=EvidenceContext(database[1])
    call=ToolCall('find_drives',query,json.dumps(value.model_dump()))
    return context,context.citations(call)[0],value


def test_only_verified_returned_references_are_granted_and_sources_replay(database):
    from drivepulse.chat.api.catalog import inspect_source
    evidence,citation,value=citation_for(database)
    allowed=evidence.discovery_contexts(citation)
    assert len(allowed)==2
    chosen=allowed[0]
    pinned=evidence.check_tool('get_prediction',{'drive_id':chosen['drive_id']},allowed)
    assert pinned['snapshot_id']==chosen['snapshot_id'] and pinned['date']==chosen['date']
    page2=result(database,limit=1,cursor=value.next_cursor)
    with pytest.raises(ValueError,match='outside this conversation'):
        evidence.check_tool('get_prediction',{'drive_id':page2.groups[0].items[0].drive_id},allowed)
    source=inspect_source(evidence,citation)
    assert json.loads(source['body'])==value.model_dump()
    corrupt={**citation,'result_sha256':'0'*64}
    with pytest.raises(ValueError,match='changed'):evidence.discovery_contexts(corrupt)
    from drivepulse.chat.api.store import ChatError
    with pytest.raises(ChatError):inspect_source(evidence,corrupt)
    changed=value.model_dump();changed['matching_count']=999
    with pytest.raises(ValueError,match='Unresolved'):
        evidence.citations(ToolCall('find_drives',{'limit':1},json.dumps(changed)))


async def test_general_discovery_same_turn_followup_reopen_and_new_message_without_selection(database):
    chosen=result(database,limit=1).groups[0].items[0]
    first=FakeStream([([],reply(tool_use('find','find_drives',limit=1))),
        ([],reply(tool_use('inspect','get_prediction',drive_id=chosen.drive_id))),
        (['A matching drive was found.'],reply(text('A matching drive was found.')))])
    second=FakeStream([([],reply(tool_use('again','get_drive_evidence',drive_id=chosen.drive_id))),
        (['The same drive was inspected.'],reply(text('The same drive was inspected.')))])
    async with server(database,[first]) as (client,service):
        chat=await create(client);attempt=(await submit(client,chat,question='Find the highest scoring drives')).json()
        done=await terminal(client,attempt['id'])
        assert done['status']=='completed',done
        fleet=next(c for c in done['sources'] if c['kind']=='fleet_search')
        assert len(fleet['discoveries'])==2
        assert first.requests[2]['messages'][-1]['content'][0]['is_error'] is False
        source=(await client.get(f"/attempts/{done['id']}/sources/0")).json()
        assert source['title'].startswith('Fleet discovery') and json.loads(source['body'])['matching_count']==266
        assert 'event: citation' in (await client.get(f"/attempts/{done['id']}/events")).text
    async with server(database,[second]) as (client,service):
        attempt=(await submit(client,chat,question='Explain the first drive you found')).json()
        done=await terminal(client,attempt['id'])
        assert done['status']=='completed' and done['sources'][0]['drive_id']==chosen.drive_id
        reopened=(await client.get('/conversations/'+chat)).json()
        assert all(m['context']==[] for m in reopened['messages'])
        assert chosen.serial in json.dumps(second.requests[0]['messages'])


async def test_rejected_results_and_other_conversations_grant_no_drive_access(database):
    chosen=result(database,limit=1).groups[0].items[0]
    oversized=FakeStream([([],reply(tool_use('find','find_drives',limit=1))),
        ([],reply(tool_use('guess','get_prediction',drive_id=chosen.drive_id))),
        (['Not available.'],reply(text('Not available.')))])
    async with server(database,[oversized],Limits(tool_bytes=1500)) as (client,_):
        attempt=(await submit(client,await create(client))).json()
        done=await terminal(client,attempt['id'])
        assert done['status']=='completed' and done['sources']==[]
        assert oversized.requests[2]['messages'][-1]['content'][0]['is_error']
    find=FakeStream([([],reply(tool_use('find','find_drives',limit=1))),(['Found'],reply(text('Found')))])
    guess=FakeStream([([],reply(tool_use('guess','get_prediction',drive_id=chosen.drive_id))),(['Not available'],reply(text('Not available')))])
    async with server(database,[find,guess]) as (client,_):
        attempt=(await submit(client,await create(client))).json();await terminal(client,attempt['id'])
        other=(await submit(client,await create(client))).json();done=await terminal(client,other['id'])
        assert done['sources']==[] and guess.requests[1]['messages'][-1]['content'][0]['is_error']


def test_zeros_null_boundaries_middle_gaps_and_unknown_flags_are_not_conflated(monkeypatch):
    from contextlib import contextmanager
    from datetime import date
    from types import SimpleNamespace
    import drivepulse.mcp.fleet as module
    p={'drive_id':'edge-drive','prediction_id':'edge-prediction','snapshot_id':'edge-snapshot',
       'uncalibrated_score':0.9}
    row={'prediction':p,'snapshot':{'snapshot_id':'edge-snapshot'},
         'metadata':{'model':FAMILIES[0],'serial_number':'EDGE'},'decision':None}
    observations=[{'drive_id':'edge-drive','observation_date':date(2026,5,d),
                   'record':{'smart_197_raw':v}} for d,v in [(13,0),(15,2)]]
    statements=[]
    class Connection:
        def execute(self,statement,args=None):
            statements.append((statement,args))
            if statement.startswith('SET TRANSACTION'):return None
            return SimpleNamespace(fetchall=lambda: [row] if 'FROM predictions' in statement else observations)
    @contextmanager
    def connection(url):yield Connection()
    monkeypatch.setattr(module,'connect',connection)
    backend=SimpleNamespace(dataset={'visible_start':date(2026,4,16),'visible_end':date(2026,5,15)},
        repository=SimpleNamespace(url='unused'),source_id='scoped-source',stream_id='scoped-stream',demo_date='2026-05-15')
    criteria={'days':3,'smart_changes':[{'attribute_id':197,'direction':'increased'}], 'history':'incomplete','flagged':'unknown'}
    r=discover(backend,criteria);item=r.groups[0].items[0]
    assert r.matching_count==1 and item.threshold_crossing is None and item.missing_days==1
    assert item.changes[0].before==0 and item.changes[0].delta==2 and item.changes[0].missing_values==1
    assert discover(backend,{**criteria,'history':'complete'}).matching_count==0
    assert discover(backend,{**criteria,'flagged':'unflagged'}).matching_count==0
    observations[0]['record']['smart_197_raw']=None
    r=discover(backend,criteria)
    assert r.matching_count==0 and r.groups[0].unavailable_change_count==1
    observations[0]['record']['smart_197_raw']=0
    observations.insert(1,{'drive_id':'edge-drive','observation_date':date(2026,5,14),'record':{'smart_197_raw':100}})
    r=discover(backend,{**criteria,'history':'complete'})
    assert r.matching_count==1 and r.groups[0].items[0].changes[0].delta==2 # net increase, not monotonic
    observations[1]['record']['smart_197_raw']=None
    assert discover(backend,{**criteria,'history':'complete'}).matching_count==0
    assert discover(backend,criteria).groups[0].items[0].changes[0].missing_values==1
    observations[0]['record']['smart_197_raw']=5
    decreased={**criteria,'smart_changes':[{'attribute_id':197,'direction':'decreased'}]}
    assert discover(backend,decreased).groups[0].items[0].changes[0].delta==-3
    assert any("observation_scope='visible'" in statement and args[0]=='scoped-source' for statement,args in statements)
    assert any('REPEATABLE READ, READ ONLY' in statement for statement,_ in statements)


def test_source_stream_and_page_reference_tampering_is_rejected(database):
    evidence,citation,value=citation_for(database)
    wrong={**citation,'source_id':'other-source'}
    with pytest.raises(ValueError,match='source/stream'):evidence.discovery_contexts(wrong)
    wrong=copy.deepcopy(citation);wrong['discoveries'][0]['snapshot_id']='guessed-snapshot'
    with pytest.raises(ValueError,match='references'):evidence.discovery_contexts(wrong)


def test_other_source_telemetry_cannot_change_results_and_writes_are_not_required(database):
    from psycopg.types.json import Jsonb
    baseline=result(database,smart_changes=[{'attribute_id':197}]).model_dump()
    drive=baseline['groups'][0]['items'][0]['drive_id']
    with connect(database[0]) as conn:
        conn.execute("INSERT INTO sources VALUES ('foreign-fleet','fixture','{}')")
        conn.execute("INSERT INTO telemetry(telemetry_id,source_id,drive_id,observation_date,record) VALUES (%s,'foreign-fleet',%s,'2026-05-15',%s)",
            ('foreign-observation',drive,Jsonb({'date':'2026-05-15','smart_197_raw':99999999})))
    assert result(database,smart_changes=[{'attribute_id':197}]).model_dump()==baseline


async def test_overall_evidence_rejection_grants_nothing_and_stop_retry_retains_accepted_discovery(database):
    chosen=result(database,limit=1).groups[0].items[0]
    exhaust=FakeStream([([],reply(tool_use('find','find_drives',limit=1)))])
    guess=FakeStream([([],reply(tool_use('guess','get_prediction',drive_id=chosen.drive_id))),
                     (['No context'],reply(text('No context')))])
    async with server(database,[exhaust,guess],Limits(evidence=1)) as (client,service):
        chat=await create(client);a=(await submit(client,chat)).json();done=await terminal(client,a['id'])
        assert done['status']=='incomplete' and done['stop_reason']=='evidence_limit' and done['sources']==[]
        a=(await submit(client,chat)).json();done=await terminal(client,a['id'])
        assert done['sources']==[] and service.store.attempt(a['id'])['trace'][0]['is_error']
    block=FakeStream([([],reply(tool_use('find','find_drives',limit=1))),
                     (['partial'],reply(text('partial')))])
    # Block only the final response, after accepted search citations are persisted.
    original=block.generate
    async def generate(request,emit):
        response=await original(request,emit)
        if response.stop_reason=='end_turn':
            block.entered.set();await block.release.wait()
        return response
    block.generate=generate
    retry=FakeStream([([],reply(tool_use('follow','get_prediction',drive_id=chosen.drive_id))),
                     (['Retried'],reply(text('Retried')))])
    async with server(database,[block,retry]) as (client,_):
        chat=await create(client);a=(await submit(client,chat)).json()
        import asyncio
        for _ in range(400):
            current=(await client.get('/attempts/'+a['id'])).json()
            if current['text']=='partial':break
            await asyncio.sleep(.02)
        assert any(c['kind']=='fleet_search' for c in current['sources'])
        assert (await client.post('/attempts/'+a['id']+'/stop')).status_code==200
        new=(await client.post('/attempts/'+a['id']+'/retry',json={'request_id':str(uuid4())})).json()
        done=await terminal(client,new['id'])
        assert done['status']=='completed' and done['sources'][0]['drive_id']==chosen.drive_id

"""User-report contracts and isolated real PostgreSQL integration, no paid calls."""
import copy
import json
from uuid import uuid4
from contextlib import asynccontextmanager
import pytest
import httpx
from mcp import Client
from drivepulse.uploads.parser import parse_report,MAX_BYTES
from drivepulse.uploads.storage import ReportStore
from drivepulse.uploads.evidence import UploadEvidence,ReportSelection,build_upload_server
from drivepulse.uploads.documents import Documentation,allowed_url,fetch_public,MANUAL
from drivepulse.uploads.factory import uploaded_service
from drivepulse.uploads.scripted import UploadedScriptedProvider
from drivepulse.chat.api.http import create_app
from drivepulse.chat.api.store import ChatStore,ChatError
from drivepulse.storage.database import connect


def report(**changes):
    data={'json_format_version':[1,0],'smartctl':{'version':[7,5],'exit_status':0},
        'device':{'protocol':'ATA'},'model_name':'TEST-HDD-100','serial_number':'EXAMPLE-001',
        'firmware_version':'F1','rotation_rate':7200,'local_time':{'time_t':1764583200},
        'smart_status':{'passed':True},'ata_smart_attributes':{'table':[
            {'id':197,'name':'Current_Pending_Sector','value':100,'worst':100,'thresh':0,'raw':{'value':0,'string':'0'}},
            {'id':9,'name':'Power_On_Hours','raw':{'value':9007199254740993,'string':'9007199254740993'}}]}}
    data.update(changes)
    return json.dumps(data).encode()


def test_original_fields_and_precision():
    p=parse_report(report())
    assert p['attributes'][0]['raw']['value']==0
    assert p['attributes'][1]['raw']['value']==9007199254740993
    assert p['observed_at'].endswith('+00:00')
    assert 'No supported error or self-test logs available' in p['warnings']


def test_redacted_external_example():
    from pathlib import Path
    raw=(Path(__file__).resolve().parents[2]/'frontend/public/examples/smartctl-hdd.json').read_bytes()
    p=parse_report(raw)
    assert p['model']=='WDC WD20EFRX-68EUZN0' and len(p['attributes'])==17
    assert p['serial'] is None and p['reported_identity']['serial_number']=='REDACTED'
    assert p['observed_at'].startswith('2009-02-13')


@pytest.mark.parametrize('raw',[b'{}',b'[]',b'null',b'{"a":1,"a":2}',b'{"a":NaN}',b'not-json',
    report(rotation_rate=0),report(device={'protocol':'NVMe'}),report(json_format_version=1),
    report(ata_smart_attributes={'table':[]}),report(ata_smart_attributes={'table':[{'id':True}]}),
    b' '* (MAX_BYTES+1)],ids=[f'case-{i}' for i in range(12)])
def test_reject_unsupported(raw):
    with pytest.raises(ValueError): parse_report(raw)


def test_partial_is_not_filled_or_relabelled():
    p=parse_report(report(local_time=None,model_name=None,rotation_rate=None,smart_status=None,
        ata_smart_attributes={'table':[{'id':197,'raw':{'value':None,'string':'unknown'}}]}))
    assert p['observed_at'] is None and p['model'] is None and p['media_confirm_required']
    assert p['attributes'][0]['raw']['value'] is None


def test_optional_empty_identity_and_invalid_status():
    assert parse_report(report(model_family='',firmware_version=''))['firmware'] is None
    with pytest.raises(ValueError,match='SMART status'): parse_report(report(smart_status={'passed':'true'}))
    with pytest.raises(ValueError,match='collection status'): parse_report(report(smartctl={'exit_status':'0'}))


@pytest.mark.parametrize('url',['http://seagate.com/a','https://seagate.com.evil.example/a',
    'https://seagate.com@127.0.0.1/a','https://raw.githubusercontent.com/other/repo/a',
    'https://seagate.com:444/a','https://localhost/a'])
def test_official_allowlist(url): assert not allowed_url(url)


def test_public_fetch_rejects_private_dns(monkeypatch):
    monkeypatch.setattr('socket.getaddrinfo',lambda *a,**k:[(2,1,6,'',('127.0.0.1',443))])
    with pytest.raises(ValueError,match='nonpublic'): fetch_public('https://www.seagate.com/manual')


def test_repeat_import_identity_and_missing_time(knowledge_database):
    store=ReportStore(knowledge_database)
    a=store.import_report(report())
    b=store.import_report(report())
    assert a['inserted'] and not b['inserted'] and a['report']['report_id']==b['report']['report_id']
    missing=store.import_report(report(local_time=None,serial_number='MISSING'))['report']
    assert missing['observed_at'] is None and missing['observation_time_source']=='unknown'
    assert store.read(a['report']['report_id'],True)['attributes'][1]['raw']['value']==9007199254740993
    with pytest.raises(ValueError): store.import_report(report(),model='OTHER')
    with pytest.raises(ValueError): store.import_report(report(),observed_at='2026-01-01T00:00:00Z')
    with pytest.raises(ValueError): store.import_report(report(serial_number='OTHER'),drive_id=a['report']['drive_id'])


def test_confirmation_and_explicit_association(knowledge_database):
    store=ReportStore(knowledge_database)
    raw=report(serial_number=None,model_name=None,rotation_rate=None,local_time=None)
    with pytest.raises(ValueError): store.import_report(raw,model='CUSTOM')
    a=store.import_report(raw,model='CUSTOM',label='My HDD',confirm_hdd=True,observed_at='2026-12-01T10:00:00+01:00')['report']
    assert a['observation_time_source']=='user' and a['observed_at']=='2026-12-01T09:00:00+00:00'
    raw2=report(serial_number=None,model_name=None,rotation_rate=None,local_time=None,smart_status={'passed':False})
    b=store.import_report(raw2,model='CUSTOM',confirm_hdd=True,drive_id=a['drive_id'])['report']
    assert a['drive_id']==b['drive_id']
    with pytest.raises(ValueError): store.import_report(raw,model='CUSTOM',confirm_hdd=True,observed_at='2026-01-01')


def test_redacted_serials_do_not_implicitly_merge_drives(knowledge_database):
    store=ReportStore(knowledge_database)
    a=store.import_report(report(serial_number='REDACTED',model_name='REDACTED-TEST'))['report']
    b=store.import_report(report(serial_number='REDACTED',model_name='REDACTED-TEST',local_time={'time_t':1764583201}))['report']
    assert a['drive_id']!=b['drive_id']
    c=store.import_report(report(serial_number='REDACTED',model_name='REDACTED-TEST',local_time={'time_t':1764583202}),drive_id=a['drive_id'])['report']
    assert c['drive_id']==a['drive_id']


def test_original_report_is_immutable_and_failed_update_rolls_back(knowledge_database):
    import psycopg
    store=ReportStore(knowledge_database)
    r=store.import_report(report(serial_number='IMMUTABLE'))['report']
    with pytest.raises(psycopg.Error):
        with connect(knowledge_database) as c:
            c.execute("UPDATE uploaded_reports SET original='changed' WHERE id=%s",(r['report_id'],))
    assert store.read(r['report_id'])['sha256']==r['sha256']


def test_comparison_and_deletion(knowledge_database):
    store=ReportStore(knowledge_database); docs=Documentation(store)
    a=store.import_report(report(serial_number='COMPARE'))['report']
    data=json.loads(report(serial_number='COMPARE')); data['local_time']['time_t']+=86400
    data['ata_smart_attributes']['table'][0]['raw']['value']=2
    b=store.import_report(json.dumps(data).encode())['report']
    e=UploadEvidence(store,docs); comparison=e.compare([a['report_id'],b['report_id']],[197])
    assert comparison['elapsed_seconds']==86400 and comparison['changes'][0]['raw_difference']==2
    assert comparison['encoding_compatibility_established'] is False
    with pytest.raises(ValueError): e.compare([b['report_id'],a['report_id']],[197])
    context=e.validate([ReportSelection(report_id=a['report_id'])])
    with pytest.raises(ValueError): e.check_tool('get_prediction',{},context)
    with pytest.raises(ValueError): e.check_tool('read_uploaded_report',{'report_id':b['report_id']},context)
    store.delete(a['report_id'])
    with pytest.raises(ChatError): e.restore(context)


def test_automatic_lookup_cache_and_source_integrity(knowledge_database):
    store=ReportStore(knowledge_database); calls=[]
    def fetch(url,**kwargs):
        calls.append(url)
        if kwargs.get('search'): return b'<rss><channel><item><title>Official manual</title><link>https://www.seagate.com/manual</link></item><item><link>https://evil.example/</link></item></channel></rss>','application/xml',url
        return b'<p>TEST-HDD-100: raw attribute encoding is manufacturer-defined.</p>','text/html',url
    d=Documentation(store,fetch=fetch)
    r=store.import_report(report(serial_number='DOCS'))['report']
    a=d.lookup(r,'test raw encoding')
    assert a['results'][0]['source_kind']=='public_official' and len(calls)==2
    assert d.lookup(r,'test raw encoding')['cached'] and len(calls)==2
    assert a['results'][0]['content_sha256']


def test_lookup_failure_and_general_fallback(knowledge_database):
    def fetch(url,**kwargs):
        if kwargs.get('search'): raise OSError('unavailable')
        assert url==MANUAL
        return b'Raw values are vendor-specific.','text/plain',url
    store=ReportStore(knowledge_database)
    out=Documentation(store,fetch=fetch).lookup({'model':'UNKNOWN','firmware':None},'raw')
    assert 'general' in out['results'][0]['applicability'] and out['limitations']


def test_internal_predictor_documents_never_describe_uploaded_hardware(knowledge_database):
    from types import SimpleNamespace
    card=SimpleNamespace(source_id='drivepulse-model-card-v1',hardware=['MG07ACA14TA'],title='Research predictor')
    knowledge=SimpleNamespace(search=lambda *args:SimpleNamespace(results=[card]))
    def fetch(url,**kwargs):
        if kwargs.get('search'): return b'<rss><channel/></rss>','application/xml',url
        return b'Raw value encodings are vendor specific.','text/plain',url
    out=Documentation(ReportStore(knowledge_database),knowledge,fetch).lookup({'model':'TOSHIBA MG07ACA14TA'},'uploaded drive prediction')
    assert not out['hardware_specific_support']
    assert all(d['title']!='Research predictor' for d in out['results'])


def test_workspace_scope_and_migrations(knowledge_database):
    research=ChatStore(knowledge_database); uploads=ChatStore(knowledge_database,'uploads')
    a=research.create('Research'); b=uploads.create('Uploaded')
    assert all(c['workspace']=='research' for c in research.list())
    assert all(c['workspace']=='uploads' for c in uploads.list())
    for store,ident in ((research,b['id']),(uploads,a['id'])):
        with pytest.raises(ChatError): store.read(ident)
        with pytest.raises(ChatError): store.delete(ident)


@pytest.mark.asyncio
async def test_uploaded_mcp_only_exposes_report_tools(knowledge_database):
    store=ReportStore(knowledge_database);e=UploadEvidence(store,Documentation(store))
    async with Client(build_upload_server(e)) as client:
        assert {t.name for t in (await client.list_tools()).tools}=={'read_uploaded_report','compare_uploaded_reports','search_report_documentation'}


@pytest.mark.asyncio
async def test_upload_http_stream_reopen_retry_and_scope(knowledge_database):
    service=uploaded_service(knowledge_database,lambda:UploadedScriptedProvider(),provider_mode='scripted')
    app=create_app(service)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://localhost') as c:
            p=await c.post('/reports/preview',content=report(serial_number='HTTP'),headers={'content-type':'application/json'})
            assert p.status_code==200 and p.json()['attribute_count']==2
            r=await c.post('/reports?confirmed=true',content=report(serial_number='HTTP'),headers={'content-type':'application/json'})
            assert r.status_code==201
            rid=r.json()['report']['report_id']
            chat=(await c.post('/conversations',json={'title':'Imported HDD'})).json()
            a=await c.post('/conversations/'+chat['id']+'/messages',json={'request_id':str(uuid4()),'text':'Explain the report','context':[{'report_id':rid}]})
            assert a.status_code==202,a.text
            ident=a.json()['id']
            events=await c.get('/attempts/'+ident+'/events')
            assert 'text_delta' in events.text and 'uploaded_report' in events.text
            saved=(await c.get('/conversations/'+chat['id'])).json()
            attempt=saved['messages'][0]['attempts'][0]
            assert attempt['status']=='completed' and attempt['usage']['input_tokens'] is None
            assert (await c.get('/attempts/'+ident+'/sources/0')).status_code==200
            # Prior report context authorizes follow-up without attaching again.
            b=await c.post('/conversations/'+chat['id']+'/messages',json={'request_id':str(uuid4()),'text':'What else?','context':[]})
            assert b.status_code==202
            await c.get('/attempts/'+b.json()['id']+'/events')
            other=ChatStore(knowledge_database).create('Wrong window')
            assert (await c.get('/conversations/'+str(other['id']))).status_code==404
            assert (await c.post('/conversations/'+str(other['id'])+'/messages',json={'request_id':str(uuid4()),'text':'x','context':[]})).status_code==404
            wrong=await c.post('/conversations/'+chat['id']+'/messages',json={'request_id':str(uuid4()),'text':'x','context':[{'dataset_id':'demo','drive_id':'research'}]})
            assert wrong.status_code==422
            assert (await c.post('/attempts/'+b.json()['id']+'/retry',json={'request_id':str(uuid4())})).status_code==202
            await c.get('/attempts/'+(await c.get('/conversations/'+chat['id'])).json()['messages'][-1]['attempts'][-1]['id']+'/events')


def test_observation_labels_do_not_bleed_and_old_contexts_still_restore(knowledge_database):
    store=ReportStore(knowledge_database)
    earlier=store.import_report(report(serial_number='LABEL-SCOPE'),label='Earlier reading')['report']
    later=store.import_report(report(serial_number='LABEL-SCOPE',local_time={'time_t':1764669600}),label='Later reading')['report']
    assert earlier['drive_id']==later['drive_id']
    assert store.read(earlier['report_id'])['label']=='Earlier reading'
    assert store.read(later['report_id'])['label']=='Later reading'
    assert store.read(later['report_id'])['drive_label']=='Earlier reading'
    assert store.read(later['report_id'],True)['user_supplied_metadata']['label']=='Later reading'
    evidence=UploadEvidence(store,Documentation(store))
    current=evidence.validate([ReportSelection(report_id=later['report_id'])])
    assert current[0]['label']=='Later reading'
    legacy=[{**current[0],'label':'Earlier reading'}]
    assert evidence.restore(legacy)==legacy
    assert evidence.restore(current)==current
    for field in ('sha256','drive_id','model','observed_at'):
        with pytest.raises(ChatError): evidence.restore([{**legacy[0],field:'incorrect'}])


def test_comparison_reports_exact_elapsed_measurements_and_field_changes(knowledge_database):
    store=ReportStore(knowledge_database)
    data=json.loads(report(serial_number='DELTAS'))
    data.update(temperature={'current':34},power_on_time={'hours':47657},user_capacity={'bytes':9007199254740993})
    first=store.import_report(json.dumps(data).encode(),label='Before')['report']
    data['local_time']['time_t']+=14*86400
    data['temperature']['current']=40;data['power_on_time']['hours']=47993;data['user_capacity']['bytes']+=1
    data['ata_smart_attributes']['table'][0]['raw']={'value':3,'string':'3'}
    second=store.import_report(json.dumps(data).encode(),label='After')['report']
    evidence=UploadEvidence(store,Documentation(store))
    result=evidence.compare([first['report_id'],second['report_id']],[197])
    assert result['elapsed_days']==14 and result['elapsed_seconds']==1209600
    deltas={row['field']:row for row in result['measurement_changes']}
    assert deltas['temperature.current']['difference']==6
    assert deltas['power_on_time.hours']['difference']==336
    assert deltas['user_capacity.bytes']['difference']==1
    assert deltas['power_cycle_count']['before'] is None and deltas['power_cycle_count']['difference'] is None
    assert result['changes'][0]['raw_difference']==3
    assert result['changes'][0]['changed_fields']==['raw']
    assert not result['encoding_compatibility_established']

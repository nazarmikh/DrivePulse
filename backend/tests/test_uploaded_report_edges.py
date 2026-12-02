"""Frozen upload boundary cases; no provider is contacted by these tests."""
import hashlib
import json
from pathlib import Path
import httpx
import pytest
from drivepulse.uploads.parser import parse_report, MAX_BYTES
from drivepulse.uploads.factory import uploaded_service
from drivepulse.uploads.storage import ReportStore
from drivepulse.uploads.evidence import UploadEvidence, ReportSelection
from drivepulse.uploads.documents import Documentation
from drivepulse.chat.api.http import create_app
from drivepulse.chat.api.store import ChatError

FIXTURES=Path(__file__).resolve().parents[2]/'evaluation/uploaded-reports/v1'
INVALID=json.loads((FIXTURES/'invalid.json').read_text(encoding='utf-8'))

def invalid_bytes(case):
    if case.get('oversized'): return b' '*(MAX_BYTES+1)
    if 'text' in case: return case['text'].encode()
    return json.dumps(case['report']).encode()


def test_frozen_fixture_integrity():
    manifest=json.loads((FIXTURES/'manifest.json').read_text(encoding='utf-8'))
    for name,digest in manifest['files'].items():
        assert hashlib.sha256((FIXTURES/name).read_bytes()).hexdigest()==digest,name


@pytest.mark.parametrize('case',INVALID,ids=lambda c:c['id'])
def test_invalid_reports_are_rejected(case):
    with pytest.raises(ValueError): parse_report(invalid_bytes(case))


@pytest.mark.parametrize('name',sorted(p.stem for p in FIXTURES.glob('*.json') if p.stem not in {'manifest','invalid','questions'}))
def test_sparse_and_nonempty_reports_remain_accepted(name):
    parsed=parse_report((FIXTURES/(name+'.json')).read_bytes())
    if name=='sparse':
        assert parsed['reported_health'] is None
        assert parsed['attributes']==[{'id':197,'raw':None},{'id':194}]
        assert parsed['observed_at'] is None
    if name=='zero_failed':
        assert parsed['reported_health']['passed'] is False
        assert all(row['raw']['value']==0 for row in parsed['attributes'])
    if name=='logs_only': assert parsed['attributes']==[]


@pytest.mark.asyncio
async def test_invalid_uploads_never_start_provider_or_store_reports(knowledge_database):
    calls=[]
    def forbidden():
        calls.append(True)
        raise AssertionError('Invalid uploads must not construct a provider')
    service=uploaded_service(knowledge_database,forbidden,provider_mode='scripted')
    app=create_app(service)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app,raise_app_exceptions=False),base_url='http://localhost') as client:
            for case in INVALID:
                for path in ('/reports/preview','/reports?confirmed=true'):
                    response=await client.post(path,content=invalid_bytes(case),headers={'content-type':'application/json'})
                    assert response.status_code==(413 if case.get('oversized') else 422),(case['id'],path,response.text)
            assert (await client.get('/reports')).json()['items']==[]
    assert calls==[]


def test_all_attributes_and_log_omissions_are_explicit(knowledge_database):
    store=ReportStore(knowledge_database)
    report=store.import_report((FIXTURES/'large.json').read_bytes())['report']
    evidence=UploadEvidence(store,Documentation(store))
    first=evidence.read(report['report_id'])
    assert len(first['attributes'])==20 and len(first['available_attribute_ids'])==45
    assert 'limitation' in first['logs'] and 'available_sections' in first['logs']
    found=[]
    for start in range(0,45,20):
        found.extend(evidence.read(report['report_id'],first['available_attribute_ids'][start:start+20])['attributes'])
    assert len(found)==45
    assert [(a['id'],a['raw']['value']) for a in found if a['raw']['value']]==[(41,7)]


def test_comparison_exact_integer_firmware_and_missing_time(knowledge_database):
    store=ReportStore(knowledge_database)
    reports={name:store.import_report((FIXTURES/(name+'.json')).read_bytes(),label=name)['report']
             for name in ('before','after','third','firmware_change','mixed')}
    evidence=UploadEvidence(store,Documentation(store))
    result=evidence.compare([reports[k]['report_id'] for k in ('before','after')],[197,9])
    assert result['elapsed_days']==14
    assert {row['id']:row['raw_difference'] for row in result['changes']}=={9:1,197:2}
    changes={r['field']:r['difference'] for r in result['measurement_changes']}
    assert changes['temperature.current']==6 and changes['power_on_time.hours']==336
    firmware=evidence.compare([reports[k]['report_id'] for k in ('before','firmware_change')],[197])
    assert not firmware['same_model_and_firmware'] and firmware['changes'][0]['raw_difference'] is None
    mixed=evidence.compare([reports[k]['report_id'] for k in ('after','mixed')],[197])
    assert mixed['elapsed_days'] is None and mixed['changes'][0]['raw_difference'] is None
    decrease=evidence.compare([reports[k]['report_id'] for k in ('after','third')],[197])
    assert decrease['elapsed_days']==7 and decrease['changes'][0]['raw_difference']==-2


def test_selection_bound_repeat_import_and_deleted_source(knowledge_database):
    store=ReportStore(knowledge_database)
    records=[store.import_report((FIXTURES/('ten_'+str(i)+'.json')).read_bytes())['report'] for i in range(10)]
    evidence=UploadEvidence(store,Documentation(store))
    selections=[ReportSelection(report_id=r['report_id']) for r in records]
    context=evidence.validate(selections)
    assert len(context)==10
    extra=store.import_report((FIXTURES/'unicode.json').read_bytes())['report']
    with pytest.raises(ChatError):evidence.validate(selections+[ReportSelection(report_id=extra['report_id'])])
    with pytest.raises(ChatError):evidence.validate([selections[0],selections[0]])
    assert not store.import_report((FIXTURES/'ten_0.json').read_bytes())['inserted']
    store.delete(records[0]['report_id'])
    with pytest.raises(ChatError):evidence.restore(context)


@pytest.mark.parametrize('raw',[
    b'\xff', b'{"bad\\u0000key":0}', b'{"bad\\udfff":0}',
    ('['*26+'0'+']'*26).encode(),
    b'{"x":'+b'1'*5000+b'}', b'{"x":1e100}',
])
def test_invalid_unicode_depth_and_integer_bounds(raw):
    with pytest.raises(ValueError):parse_report(raw)


def test_finite_input_cannot_produce_nonfinite_comparison(knowledge_database):
    store=ReportStore(knowledge_database)
    before=json.loads((FIXTURES/'before.json').read_text(encoding='utf-8'))
    before['serial_number']='OVERFLOW'
    before['temperature']['current']=2**1100
    first=store.import_report(json.dumps(before).encode())['report']
    before['temperature']['current']=1.5
    before['local_time']['time_t']+=86400
    second=store.import_report(json.dumps(before).encode())['report']
    result=UploadEvidence(store,Documentation(store)).compare([first['report_id'],second['report_id']],[197])
    row=result['measurement_changes'][0]
    assert row['difference'] is None and 'finite' in row['difference_limitation']
    json.dumps(result,allow_nan=False)



def test_live_evaluation_requires_explicit_opt_in(tmp_path):
    import os
    import subprocess
    import sys
    output=tmp_path/'must-not-exist.json'
    env=os.environ.copy()
    env.pop('ANTHROPIC_API_KEY',None)
    result=subprocess.run([sys.executable,str(FIXTURES.parents[2]/'backend/scripts/evaluate_uploaded_reports.py'),
        '--cases','sparse','--output',str(output),'--env-file',str(tmp_path/'missing.env')],env=env,capture_output=True,text=True)
    assert result.returncode!=0 and 'Explicit --live required' in result.stderr
    assert not output.exists()



def test_manual_excerpt_preserves_override_context():
    from drivepulse.uploads.documents import excerpt
    manual=b""".TH SMARTCTL 8
.TP
.B \\-v ID,FORMAT, \\-\\-vendorattribute=ID,FORMAT
Sets a vendor-specific raw value print format and optional attribute name.
.Sp
Other formatting arguments.
.Sp
.I 197,increasing
same as 197,raw48,Total_Pending_Sectors.
Also means attribute 197 is not reset when sectors are reallocated.
.Sp
Unrelated next option.
"""
    value=excerpt(manual,'text/plain','197 pending sectors not reset reallocated')
    assert 'vendorattribute' in value and '197,increasing' in value
    assert 'Option/section heading from manual:' in value and 'print format' in value
    assert len(value)<=1400

"""One-off uploaded-report evaluation. Paid only with --live; never startup/CI."""
import argparse,asyncio,hashlib,json,os,sys,time
from decimal import Decimal
from pathlib import Path
from uuid import uuid4
import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict,make_conninfo

R=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(R/'backend/src'))
from drivepulse.chat.api.provider import AnthropicProvider
from drivepulse.chat.api.spending import project_ledger
from drivepulse.chat.api.budgets import BudgetExceeded,serialized
from drivepulse.storage.database import migrate
from drivepulse.uploads.factory import uploaded_service
from drivepulse.uploads.storage import ReportStore
from drivepulse.uploads.evidence import ReportSelection,SYSTEM
from drivepulse.knowledge.configuration import load_index,close_index

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--live',action='store_true',help='Explicitly authorize paid API requests')
p.add_argument('--cases',required=True,help='Comma-separated IDs in the frozen questions.json')
p.add_argument('--output',type=Path,required=True,help='New result file; existing files are preserved')
p.add_argument('--env-file',type=Path,default=R/'backend/.env')
p.add_argument('--max-usd',type=Decimal,default=Decimal('0.05'),help='Additional per-run cap, at most US$0.15; shared US$2 cap still applies')
p.add_argument('--followup',help='Optional single-case follow-up sent without attaching reports again')
a=p.parse_args()
if not a.live: raise SystemExit('Explicit --live required. No paid calls made.')
if not a.max_usd.is_finite() or not Decimal('0')<a.max_usd<=Decimal('0.15'):raise SystemExit('Additional cap must be positive and at most US$0.15')
if a.output.exists():raise SystemExit('Choose a new output file; historical results are not overwritten')
if a.followup and ',' in a.cases:raise SystemExit('Follow-up requires one initial case')
from dotenv import dotenv_values
cfg=dotenv_values(a.env_file);key=cfg.get('ANTHROPIC_API_KEY')
if not key:raise SystemExit('Private key unavailable; no calls made')
D=R/'evaluation/uploaded-reports/v1';ledger=project_ledger();initial=ledger.status()
if initial['blocked'] or initial['unresolved_reserve_usd']:raise SystemExit('Shared allowance active/unresolved. Left unchanged.')
for name,expected in json.loads((D/'manifest.json').read_text(encoding='utf-8'))['files'].items():
 if hashlib.sha256((D/name).read_bytes()).hexdigest()!=expected:raise SystemExit('Frozen evaluation fixture checksum mismatch')
origin=initial;CAP=a.max_usd
selected=a.cases.split(',')
if len(set(selected))!=len(selected):raise SystemExit('Choose each evaluation case once')
if a.followup and len(a.followup)>16000:raise SystemExit('Follow-up question exceeds supported length')
specs={x['id']:x for x in json.loads((D/'questions.json').read_text(encoding='utf-8'))}
if set(selected)-specs.keys():raise SystemExit('Unknown evaluation question')
records=[];capture=[];service=None;knowledge=None
class Guarded:
 def __init__(self):self.inner=AnthropicProvider(key,ledger=ledger)
 async def generate(self,request,on_text):
  state=ledger.status();used=Decimal(str(state['charged_estimate_usd']))-Decimal(str(origin['charged_estimate_usd']))
  raw=json.dumps(request,ensure_ascii=False,default=serialized).encode()
  upper=(Decimal(len(raw)+16384)*Decimal('0.5')+Decimal(request['max_tokens'])*Decimal('2.5'))/Decimal(1000000)
  if used+upper>CAP:raise BudgetExceeded('one_off_evaluation_cap')
  for message in request['messages']:
   for block in message['content'] if isinstance(message.get('content'),list) else []:
    if isinstance(block,dict) and block.get('type')=='tool_result' and block not in capture:capture.append(json.loads(json.dumps(block,default=serialized)))
  return await self.inner.generate(request,on_text)
 async def close(self):await self.inner.close()

url=os.environ.get('DRIVEPULSE_UPLOAD_EVAL_DATABASE_URL','')
if not url:raise SystemExit('Set DRIVEPULSE_UPLOAD_EVAL_DATABASE_URL to a disposable database named upload_eval_*')
params=conninfo_to_dict(url)
if params.get('host') not in ('127.0.0.1','localhost','::1') or not params.get('dbname','').startswith('upload_eval_'):
 raise SystemExit('Evaluation requires a disposable loopback database named upload_eval_*')
if url==cfg.get('DRIVEPULSE_DATABASE_URL'):raise SystemExit('Evaluation database must differ from the application database')
base_url=make_conninfo(**params)
schema='eval68_'+uuid4().hex
with psycopg.connect(base_url,autocommit=True) as c:c.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
url=make_conninfo(**{**params,'options':'-c search_path='+schema})

def save():
 state=ledger.status();out={'model':'claude-haiku-5-5','effort':cfg.get('LLM_EFFORT','low'),'prompt_sha256':hashlib.sha256(SYSTEM.encode()).hexdigest(),'additional_cap_usd':str(CAP),'fixture_manifest_sha256':hashlib.sha256((D/'manifest.json').read_bytes()).hexdigest(),'batch_cost_usd':round(state['charged_estimate_usd']-initial['charged_estimate_usd'],6),'scope_cost_usd':round(state['charged_estimate_usd']-origin['charged_estimate_usd'],6),'remaining_usd':state['remaining_usd'],'cases':records}
 a.output.parent.mkdir(parents=True,exist_ok=True)
 Path(a.output).write_text(json.dumps(out,indent=2,ensure_ascii=False,default=serialized),encoding='utf-8')

async def main():
 global service,knowledge
 migrate(url);knowledge=load_index(cfg['DRIVEPULSE_DATABASE_URL'],cfg.get('DRIVEPULSE_KNOWLEDGE_INDEX_ID','reviewed-bm25-v1'))
 service=uploaded_service(url,Guarded,knowledge=knowledge,model='claude-haiku-5-5',effort=cfg.get('LLM_EFFORT','low'),provider_mode='anthropic');await service.start();store=ReportStore(url)
 for ident in selected:
  spec=specs[ident];reports=[]
  for name in spec['reports']:reports.append(store.import_report((D/(name+'.json')).read_bytes(),label=name)['report'])
  chat=await asyncio.to_thread(service.store.create,'Issue 68 '+ident)
  before=ledger.status()['charged_estimate_usd'];start=time.monotonic();capture.clear()
  attempt=await service.submit(chat['id'],uuid4(),spec['question'],[ReportSelection(report_id=r['report_id']) for r in reports])
  for _ in range(430):
   current=await asyncio.to_thread(service.store.attempt,attempt['id'])
   if current['status'] not in ('queued','running'):break
   await asyncio.sleep(.5)
  else:raise RuntimeError('No automatic paid retry after timeout')
  sources=[]
  for citation in current['sources']:
   inspected=await asyncio.to_thread(service.evidence.inspect,citation)
   sources.append({'kind':citation['kind'],'title':citation['title'],'url':citation.get('url'),'inspectable':bool(inspected.get('body'))})
  records.append({'case':ident,'question':spec['question'],'selected_reports':spec['reports'],'expected':spec['must'],'status':current['status'],'answer':current['text'],'tools':current['trace'],'tool_results':list(capture),'sources':sources,'usage':current['usage'],'stop_reason':current.get('stop_reason'),'seconds':round(time.monotonic()-start,2),'cost_usd':round(ledger.status()['charged_estimate_usd']-before,6)})
  save();print(json.dumps({k:records[-1][k] for k in ('case','status','seconds','cost_usd')}),flush=True)
  if current['status']!='completed':raise RuntimeError('Incomplete evaluation; stop and inspect before additional paid questions')
  if a.followup:
   capture.clear();before=ledger.status()['charged_estimate_usd'];start=time.monotonic()
   pending=await service.submit(chat['id'],uuid4(),a.followup,[])
   for _ in range(430):
    final=await asyncio.to_thread(service.store.attempt,pending['id'])
    if final['status'] not in ('queued','running'):break
    await asyncio.sleep(.5)
   else:raise RuntimeError('Follow-up wait exceeded application duration')
   records.append({'case':ident+'_followup','question':a.followup,'selected_reports':[],
    'status':final['status'],'answer':final['text'],'tools':final['trace'],
    'tool_results':list(capture),'sources':final['sources'],'usage':final['usage'],
    'stop_reason':final.get('stop_reason'),'seconds':round(time.monotonic()-start,2),
    'cost_usd':round(ledger.status()['charged_estimate_usd']-before,6)})
   save()
   if final['status']!='completed':raise RuntimeError('Incomplete follow-up retained; no automatic retry')

async def managed():
 try:await main()
 finally:
  if service:await service.close()
try:asyncio.run(managed())
finally:
 if knowledge:close_index(knowledge)
 save()
 with psycopg.connect(base_url,autocommit=True) as c:c.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))
 print('Only isolated evaluation schema removed; shared allowance retained',flush=True)

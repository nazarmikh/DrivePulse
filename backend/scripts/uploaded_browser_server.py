"""Disposable upload browser harness; no demo import, web or paid provider calls."""
import os
import socket
import sys
from pathlib import Path
from uuid import uuid4
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
url=os.environ.get('DRIVEPULSE_TEST_DATABASE_URL')
if not url: raise SystemExit('A disposable PostgreSQL database is required')
for key in list(os.environ):
    if key.endswith('API_KEY'): os.environ.pop(key)
original=socket.socket.connect
def local(sock,address):
    if isinstance(address,tuple) and address[0] not in ('127.0.0.1','localhost','::1'):
        raise AssertionError('No outbound connections in upload browser tests')
    return original(sock,address)
socket.socket.connect=local

from drivepulse.storage.database import migrate
from drivepulse.storage.repository import PredictionRepository
from drivepulse.chat.api.store import ChatStore
from drivepulse.chat.api.service import ChatService
from drivepulse.chat.api.http import create_app
from drivepulse.chat.api.context import EvidenceContext
from drivepulse.chat.api.scripted import ScriptedProvider
from drivepulse.chat.api.provider import AnthropicProvider
from drivepulse.mcp.backends import SampleBackend
from drivepulse.uploads.factory import uploaded_service
from drivepulse.uploads.scripted import UploadedScriptedProvider
def forbidden(*a,**k): raise AssertionError('Paid providers are forbidden')
AnthropicProvider.__init__=forbidden
schema='uploaded_browser_'+uuid4().hex
with psycopg.connect(url,autocommit=True) as c:
    c.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
url=make_conninfo(url,options=f'-c search_path={schema}')
migrate(url)
# Research transport uses an explicitly empty catalog; full real-demo regression
# remains in chat.spec.ts and backend tests rather than reimporting 266 drives here.
backend=SampleBackend()
backend.repository=PredictionRepository(url); backend.source_id='empty-browser-catalog'
backend.demo_date='2026-05-15';backend.stream_id='empty';backend.dataset=None
scenario=sys.argv[1] if len(sys.argv)>1 else 'normal'
research=ChatService(url,backend,lambda:ScriptedProvider(scenario),EvidenceContext(backend),provider_mode='scripted')
uploaded=uploaded_service(url,lambda:UploadedScriptedProvider(scenario),provider_mode='scripted')
ChatStore(url).create('Research-only chat')
origins=('http://127.0.0.1:'+os.environ.get('DRIVEPULSE_HTTP_TEST_FRONTEND_PORT','3190'),)
app=create_app(research,upload_service=uploaded,origins=origins)
if __name__=='__main__':
    import uvicorn
    uvicorn.run(app,host='127.0.0.1',port=int(os.environ.get('DRIVEPULSE_HTTP_TEST_API_PORT','8188')))
